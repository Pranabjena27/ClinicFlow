"""
ClinicFlow Database Backup, Integrity Verification & Atomic Restoration Utility.

Supports consistent point-in-time backups for SQLite (using SQLite's Online Backup
API to flush WAL state cleanly) with SHA-256 checksums, optional HMAC-SHA256
authenticity verification, staging atomic restore, and post-restore integrity
and foreign-key checks.

Production PostgreSQL deployments must follow the documented `pg_dump` /
`pg_restore --single-transaction` encrypted-storage procedure in docs/SECURITY.md.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")
CORE_VERIFICATION_TABLES: tuple[str, ...] = (
    "clinics",
    "users",
    "doctors",
    "patients",
    "appointments",
    "tokens",
    "consultations",
    "prescriptions",
    "audit_logs",
)


@dataclass(frozen=True)
class BackupManifest:
    """Metadata and cryptographic verification record for a backup snapshot."""

    backup_filename: str
    backup_path: str
    created_at_utc: str
    created_at_ist: str
    size_bytes: int
    sha256: str
    hmac_sha256: Optional[str]
    table_counts: Dict[str, int]


@dataclass(frozen=True)
class RestoreReport:
    """Verification report produced after an atomic database restoration."""

    restored_from: str
    target_db: str
    pre_restore_snapshot: Optional[str]
    restored_at_utc: str
    integrity_check: str
    foreign_key_violations: int
    table_counts: Dict[str, int]


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file using fixed-size chunked reads."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _compute_manifest_hmac(payload: Dict[str, Any], hmac_key: str) -> str:
    """Compute HMAC-SHA256 signature over deterministic canonical manifest fields."""
    canonical = json.dumps(
        {
            "backup_filename": payload["backup_filename"],
            "created_at_utc": payload["created_at_utc"],
            "size_bytes": payload["size_bytes"],
            "sha256": payload["sha256"],
            "table_counts": payload["table_counts"],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hmac.new(hmac_key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def _harden_file_permissions(path: Path) -> None:
    """Restrict file mode to owner read/write where OS POSIX permissions apply."""
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _read_table_counts(conn: sqlite3.Connection) -> Dict[str, int]:
    """Collect exact row counts for all existing core ClinicFlow tables."""
    cursor = conn.cursor()
    existing_rows = cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    existing_tables = {str(row[0]) for row in existing_rows}

    counts: Dict[str, int] = {}
    for table_name in CORE_VERIFICATION_TABLES:
        if table_name in existing_tables:
            row = cursor.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
            counts[table_name] = int(row[0]) if row else 0
    return counts


def verify_sqlite_integrity(db_path: Path) -> Dict[str, Any]:
    """
    Verify physical SQLite page integrity and foreign-key referential integrity.
    Raises RuntimeError if corruption or foreign-key violations exist.
    """
    if not db_path.exists():
        raise FileNotFoundError(f"Database file does not exist: {db_path}")

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        integrity_row = conn.execute("PRAGMA integrity_check;").fetchone()
        integrity_status = str(integrity_row[0]) if integrity_row else "unknown"
        if integrity_status.lower() != "ok":
            raise RuntimeError(f"SQLite PRAGMA integrity_check failed: {integrity_status}")

        fk_violations: List[Any] = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_violations:
            raise RuntimeError(
                f"SQLite PRAGMA foreign_key_check detected {len(fk_violations)} violation(s)"
            )

        counts = _read_table_counts(conn)
        return {
            "integrity_check": integrity_status,
            "foreign_key_violations": 0,
            "table_counts": counts,
        }
    finally:
        conn.close()


def create_sqlite_backup(
    source_db: Path,
    backup_dir: Path,
    label: str = "clinicflow",
    hmac_key: Optional[str] = None,
) -> BackupManifest:
    """
    Create a consistent point-in-time SQLite backup using sqlite3.Connection.backup(),
    verify its internal consistency, and emit SHA-256 + JSON verification manifest.
    """
    source_db = source_db.resolve()
    backup_dir = backup_dir.resolve()
    if not source_db.exists():
        raise FileNotFoundError(f"Source database not found: {source_db}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(IST)
    stamp = now_ist.strftime("%Y%m%d_%H%M%S_%f")
    safe_label = "".join(c for c in label if c.isalnum() or c in ("-", "_")) or "clinicflow"
    backup_filename = f"{safe_label}_{stamp}.db"
    backup_path = backup_dir / backup_filename

    src_conn = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True, timeout=15.0)
    dst_conn = sqlite3.connect(str(backup_path), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    _harden_file_permissions(backup_path)
    check_summary = verify_sqlite_integrity(backup_path)
    digest = compute_sha256(backup_path)
    size_bytes = backup_path.stat().st_size

    manifest_payload: Dict[str, Any] = {
        "backup_filename": backup_filename,
        "backup_path": str(backup_path),
        "created_at_utc": now_utc.isoformat(),
        "created_at_ist": now_ist.isoformat(),
        "size_bytes": size_bytes,
        "sha256": digest,
        "hmac_sha256": None,
        "table_counts": check_summary["table_counts"],
    }
    if hmac_key:
        manifest_payload["hmac_sha256"] = _compute_manifest_hmac(manifest_payload, hmac_key)

    manifest_path = backup_dir / f"{backup_filename}.manifest.json"
    sha_sidecar_path = backup_dir / f"{backup_filename}.sha256"

    manifest_path.write_text(json.dumps(manifest_payload, indent=2), encoding="utf-8")
    sha_sidecar_path.write_text(f"{digest}  {backup_filename}\n", encoding="utf-8")
    _harden_file_permissions(manifest_path)
    _harden_file_permissions(sha_sidecar_path)

    return BackupManifest(**manifest_payload)


def verify_backup_bundle(
    backup_file: Path,
    manifest_path: Optional[Path] = None,
    hmac_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Validate backup file existence, SHA-256 digest, optional HMAC signature,
    and SQLite page + foreign-key integrity before restoration.
    """
    backup_file = backup_file.resolve()
    if not backup_file.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_file}")

    resolved_manifest = (
        manifest_path.resolve()
        if manifest_path is not None
        else backup_file.parent / f"{backup_file.name}.manifest.json"
    )
    if not resolved_manifest.exists():
        raise FileNotFoundError(f"Backup verification manifest not found: {resolved_manifest}")

    manifest_data: Dict[str, Any] = json.loads(resolved_manifest.read_text(encoding="utf-8"))
    actual_sha = compute_sha256(backup_file)
    expected_sha = str(manifest_data.get("sha256", ""))
    if not expected_sha or not hmac.compare_digest(actual_sha, expected_sha):
        raise ValueError(
            f"Backup checksum verification failed for {backup_file.name}: "
            "file has been modified or corrupted"
        )

    expected_hmac = manifest_data.get("hmac_sha256")
    if hmac_key is not None or expected_hmac is not None:
        if not hmac_key:
            raise ValueError("Manifest contains an HMAC signature, but no HMAC key was supplied")
        if not expected_hmac:
            raise ValueError("HMAC verification key supplied, but manifest lacks hmac_sha256")
        computed_hmac = _compute_manifest_hmac(manifest_data, hmac_key)
        if not hmac.compare_digest(computed_hmac, str(expected_hmac)):
            raise ValueError("Backup manifest HMAC signature mismatch (possible tampering)")

    integrity = verify_sqlite_integrity(backup_file)
    return {
        "manifest": manifest_data,
        "integrity": integrity,
    }


def _cleanup_sqlite_wal_sidecars(db_path: Path) -> None:
    """Remove lingering -wal and -shm files prior to atomic replacement."""
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db_path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()


def restore_sqlite_backup(
    backup_file: Path,
    target_db: Path,
    confirm_overwrite: bool = False,
    hmac_key: Optional[str] = None,
) -> RestoreReport:
    """
    Cryptographically verify a backup bundle, capture a safety snapshot of any
    existing target DB, restore atomically via staging file replacement, and run
    post-restore SQLite integrity and foreign-key checks.
    """
    backup_file = backup_file.resolve()
    target_db = target_db.resolve()

    verify_backup_bundle(backup_file, hmac_key=hmac_key)

    pre_snapshot_path: Optional[Path] = None
    if target_db.exists():
        if not confirm_overwrite:
            raise RuntimeError(
                f"Target database {target_db} already exists. Pass confirm_overwrite=True "
                "(--confirm-overwrite) after human authorization."
            )
        stamp = datetime.now(IST).strftime("%Y%m%d_%H%M%S_%f")
        pre_snapshot_path = target_db.parent / f"{target_db.name}.pre_restore_{stamp}.bak"
        try:
            src_existing = sqlite3.connect(str(target_db), timeout=10.0)
            dst_pre = sqlite3.connect(str(pre_snapshot_path), timeout=10.0)
            try:
                src_existing.backup(dst_pre)
                dst_pre.commit()
            finally:
                dst_pre.close()
                src_existing.close()
        except sqlite3.DatabaseError:
            # If the existing DB is corrupted and unreadable, keep raw byte copy before overwrite
            pre_snapshot_path.write_bytes(target_db.read_bytes())
        _harden_file_permissions(pre_snapshot_path)

    target_db.parent.mkdir(parents=True, exist_ok=True)
    staging_db = target_db.parent / f".{target_db.name}.restore_tmp"
    if staging_db.exists():
        staging_db.unlink()

    src_conn = sqlite3.connect(f"file:{backup_file}?mode=ro", uri=True, timeout=15.0)
    dst_conn = sqlite3.connect(str(staging_db), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    _cleanup_sqlite_wal_sidecars(target_db)
    os.replace(staging_db, target_db)
    _harden_file_permissions(target_db)

    post_check = verify_sqlite_integrity(target_db)
    return RestoreReport(
        restored_from=str(backup_file),
        target_db=str(target_db),
        pre_restore_snapshot=str(pre_snapshot_path) if pre_snapshot_path else None,
        restored_at_utc=datetime.now(timezone.utc).isoformat(),
        integrity_check=post_check["integrity_check"],
        foreign_key_violations=post_check["foreign_key_violations"],
        table_counts=post_check["table_counts"],
    )


def main() -> None:
    """CLI entry point for verified backup, verification, and restore workflows."""
    parser = argparse.ArgumentParser(description="ClinicFlow Database Backup & Restore CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_backup = sub.add_parser("backup", help="Create a verified database backup snapshot")
    p_backup.add_argument("--source", required=True, help="Path to source SQLite database file")
    p_backup.add_argument("--output-dir", required=True, help="Directory to store backup & manifest")
    p_backup.add_argument("--label", default="clinicflow", help="Filename prefix label")

    p_verify = sub.add_parser("verify", help="Verify backup SHA-256, HMAC, and SQLite integrity")
    p_verify.add_argument("--backup", required=True, help="Path to backup .db file")

    p_restore = sub.add_parser("restore", help="Restore verified backup to target database path")
    p_restore.add_argument("--backup", required=True, help="Path to verified backup .db file")
    p_restore.add_argument("--target", required=True, help="Path to destination SQLite database")
    p_restore.add_argument(
        "--confirm-overwrite",
        action="store_true",
        help="Required explicit confirmation to replace an existing target database",
    )

    args = parser.parse_args()
    hmac_key = os.environ.get("BACKUP_HMAC_KEY") or None

    if args.command == "backup":
        manifest = create_sqlite_backup(
            source_db=Path(args.source),
            backup_dir=Path(args.output_dir),
            label=args.label,
            hmac_key=hmac_key,
        )
        print(json.dumps(asdict(manifest), indent=2))
    elif args.command == "verify":
        result = verify_backup_bundle(backup_file=Path(args.backup), hmac_key=hmac_key)
        print(json.dumps(result, indent=2))
    elif args.command == "restore":
        report = restore_sqlite_backup(
            backup_file=Path(args.backup),
            target_db=Path(args.target),
            confirm_overwrite=bool(args.confirm_overwrite),
            hmac_key=hmac_key,
        )
        print(json.dumps(asdict(report), indent=2))


if __name__ == "__main__":
    main()
