"""
Database Backup Security & Atomic Restoration Verification Tests.
Tests SQLite Online Backup API snapshots, SHA-256 & HMAC tamper detection,
destructive-overwrite safeguards, simulated data loss recovery, and
post-restore relational & cryptographic consistency.
"""

from datetime import date, datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import uuid

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.database.base import Base
import app.models  # noqa: F401
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.auth import User
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.emr import Consultation, Diagnosis, Prescription, PrescriptionItem
from app.models.patient import Patient
from app.models.queue import Token, TokenSequence
from app.services.audit import log_audit_event
from scripts.backup_restore import (
    create_sqlite_backup,
    restore_sqlite_backup,
    verify_backup_bundle,
    verify_sqlite_integrity,
)


def _seed_synthetic_clinic_db(db_path: Path) -> dict[str, str]:
    """Populate a realistic WAL-mode SQLite DB using synthetic fixtures only."""
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_wal(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        clinic_id = str(uuid.uuid4())
        clinic = Clinic(
            id=clinic_id,
            name="Backup Recovery Verification Clinic",
            registration_number=f"REG-BKP-{uuid.uuid4().hex[:6]}",
            address="12 Test Nagar, Bhubaneswar",
            phone="+916740009999",
            email="backup-qa@clinicflow.org",
            opening_time="08:00",
            closing_time="20:00",
            is_active=True,
        )
        db.add(clinic)
        db.flush()

        doc_user_id = str(uuid.uuid4())
        doc_user = User(
            id=doc_user_id,
            clinic_id=clinic_id,
            phone="+919900001122",
            hashed_password=hash_password("DocBackup@2026"),
            full_name="Dr. Synthetic Recovery",
            role="DOCTOR",
            is_active=True,
        )
        db.add(doc_user)
        db.flush()

        doctor_id = str(uuid.uuid4())
        doctor = Doctor(
            id=doctor_id,
            clinic_id=clinic_id,
            user_id=doc_user_id,
            qualification="MD General Medicine",
            medical_reg_no=f"MCI-BKP-{uuid.uuid4().hex[:5]}",
            room_number="OPD-1",
            daily_token_limit=40,
            is_active=True,
        )
        db.add(doctor)
        db.flush()

        pat_id = str(uuid.uuid4())
        patient = Patient(
            id=pat_id,
            clinic_id=clinic_id,
            uhid=f"CF-BKP-{uuid.uuid4().hex[:6].upper()}",
            full_name="Synthetic Backup Patient",
            gender="FEMALE",
            age_years=38,
            phone="+919900003344",
            status="ACTIVE",
        )
        db.add(patient)
        db.flush()

        today = date(2026, 12, 2)
        apt_id = str(uuid.uuid4())
        apt = Appointment(
            id=apt_id,
            clinic_id=clinic_id,
            doctor_id=doctor_id,
            patient_id=pat_id,
            appointment_date=today,
            slot_start_time="10:00:00",
            slot_end_time="10:15:00",
            source="ONLINE",
            status="COMPLETED",
        )
        db.add(apt)
        db.flush()

        seq = TokenSequence(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            doctor_id=doctor_id,
            sequence_date=today,
            last_assigned_token=1,
            is_active=True,
        )
        db.add(seq)
        db.flush()

        token_id = str(uuid.uuid4())
        token = Token(
            id=token_id,
            token_sequence_id=seq.id,
            clinic_id=clinic_id,
            doctor_id=doctor_id,
            patient_id=pat_id,
            appointment_id=apt_id,
            token_number=1,
            display_token="OPD-1-001",
            source="ONLINE",
            is_arrived=True,
            status="COMPLETED",
        )
        db.add(token)
        db.flush()

        consult_id = str(uuid.uuid4())
        consult = Consultation(
            id=consult_id,
            clinic_id=clinic_id,
            doctor_id=doctor_id,
            patient_id=pat_id,
            token_id=token_id,
            appointment_id=apt_id,
            chief_complaint="Synthetic fever follow-up",
            clinical_notes="Normal vitals",
            treatment_plan="Hydration and rest",
            is_finalized=True,
            finalized_at=datetime.now(timezone.utc),
        )
        db.add(consult)
        db.flush()

        diag = Diagnosis(
            id=str(uuid.uuid4()),
            clinic_id=clinic_id,
            consultation_id=consult_id,
            patient_id=pat_id,
            icd10_code="R50.9",
            diagnosis_name="Viral pyrexia",
            is_provisional=False,
        )
        db.add(diag)
        db.flush()

        rx_id = str(uuid.uuid4())
        rx_num = f"RX-BKP-{uuid.uuid4().hex[:6].upper()}"
        hmac_sig = hmac.new(b"qa-test-key", f"{rx_num}:{consult_id}".encode("utf-8"), hashlib.sha256).hexdigest()
        rx = Prescription(
            id=rx_id,
            clinic_id=clinic_id,
            consultation_id=consult_id,
            doctor_id=doctor_id,
            patient_id=pat_id,
            rx_number=rx_num,
            digital_signature_hash=hmac_sig,
            qr_verification_code=f"rx={rx_num}&sig={hmac_sig[:16]}",
            is_finalized=True,
        )
        db.add(rx)
        db.flush()

        db.add(
            PrescriptionItem(
                id=str(uuid.uuid4()),
                prescription_id=rx_id,
                drug_name="Paracetamol",
                form="TABLET",
                strength="500 mg",
                dose="1 Tablet",
                frequency="1-0-1",
                timing="AFTER_MEAL",
                duration_days=3,
                instructions="After food",
            )
        )
        log_audit_event(
            db=db,
            clinic_id=clinic_id,
            user_id=doc_user_id,
            user_role="DOCTOR",
            action="CONSULTATION_FINALIZED",
            resource_type="consultation",
            resource_id=consult_id,
            details={"diagnosis": "Viral pyrexia"},
        )
        db.commit()
        return {
            "clinic_id": clinic_id,
            "rx_number": rx_num,
            "digital_signature_hash": hmac_sig,
            "chief_complaint": "Synthetic fever follow-up",
        }
    finally:
        db.close()
        engine.dispose()


def test_backup_tamper_detection_and_atomic_recovery(tmp_path: Path) -> None:
    """Verify signed backup creation, tamper rejection, and full corruption recovery."""
    live_db = tmp_path / "clinicflow_live.db"
    backup_dir = tmp_path / "backups"
    hmac_key = "test-backup-signing-key-2026"

    seeded = _seed_synthetic_clinic_db(live_db)

    # 1. Create consistent WAL-quiesced backup + manifest + HMAC
    manifest = create_sqlite_backup(
        source_db=live_db,
        backup_dir=backup_dir,
        label="qa_clinic",
        hmac_key=hmac_key,
    )
    backup_file = Path(manifest.backup_path)
    manifest_file = backup_dir / f"{manifest.backup_filename}.manifest.json"
    assert backup_file.exists()
    assert manifest_file.exists()
    assert manifest.hmac_sha256 is not None
    assert manifest.table_counts["prescriptions"] == 1
    assert manifest.table_counts["consultations"] == 1
    assert manifest.table_counts["audit_logs"] == 1

    # 2. Verify valid bundle passes integrity & HMAC check
    verified = verify_backup_bundle(backup_file, hmac_key=hmac_key)
    assert verified["integrity"]["integrity_check"] == "ok"
    assert verified["integrity"]["foreign_key_violations"] == 0

    # 3. Verify wrong HMAC key or manifest tampering is blocked
    with pytest.raises(ValueError, match="HMAC"):
        verify_backup_bundle(backup_file, hmac_key="wrong-key")

    tampered_copy = tmp_path / "tampered.db"
    tampered_copy.write_bytes(backup_file.read_bytes() + b"\x00CORRUPT")
    tampered_manifest = tmp_path / "tampered.db.manifest.json"
    tampered_manifest.write_text(manifest_file.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        verify_backup_bundle(tampered_copy, hmac_key=hmac_key)

    # 4. Simulate catastrophic data corruption / accidental table wipe on live DB
    live_db.write_bytes(b"CORRUPTED_STORAGE_SECTORS_000000")
    with pytest.raises(sqlite3.DatabaseError):
        verify_sqlite_integrity(live_db)

    # 5. Overwrite protection refuses restore unless confirm_overwrite=True
    with pytest.raises(RuntimeError, match="confirm_overwrite"):
        restore_sqlite_backup(backup_file, live_db, confirm_overwrite=False, hmac_key=hmac_key)

    # 6. Restore with explicit confirmation & verify consistency + preserved Rx data
    report = restore_sqlite_backup(
        backup_file=backup_file,
        target_db=live_db,
        confirm_overwrite=True,
        hmac_key=hmac_key,
    )
    assert report.integrity_check == "ok"
    assert report.foreign_key_violations == 0
    assert report.pre_restore_snapshot is not None
    assert Path(report.pre_restore_snapshot).exists()
    assert report.table_counts == manifest.table_counts

    # Confirm actual domain & prescription signature records match pre-disaster state
    restored_conn = sqlite3.connect(str(live_db))
    try:
        row = restored_conn.execute(
            "SELECT rx_number, digital_signature_hash FROM prescriptions"
        ).fetchone()
        assert row is not None
        assert row[0] == seeded["rx_number"]
        assert row[1] == seeded["digital_signature_hash"]

        consult_row = restored_conn.execute(
            "SELECT chief_complaint, is_finalized FROM consultations"
        ).fetchone()
        assert consult_row == (seeded["chief_complaint"], 1)
    finally:
        restored_conn.close()


def test_backup_restore_cli_roundtrip(tmp_path: Path) -> None:
    """Exercise the backup/verify/restore CLI entrypoint end-to-end."""
    src_db = tmp_path / "cli_source.db"
    restored_db = tmp_path / "cli_restored.db"
    backup_dir = tmp_path / "cli_backups"
    _seed_synthetic_clinic_db(src_db)

    script_path = Path(__file__).resolve().parents[1] / "scripts" / "backup_restore.py"

    out_backup = subprocess.check_output(
        [
            sys.executable,
            str(script_path),
            "backup",
            "--source",
            str(src_db),
            "--output-dir",
            str(backup_dir),
            "--label",
            "cli_qa",
        ],
        text=True,
    )
    manifest = json.loads(out_backup)
    bkp_path = manifest["backup_path"]

    out_verify = subprocess.check_output(
        [sys.executable, str(script_path), "verify", "--backup", bkp_path],
        text=True,
    )
    assert json.loads(out_verify)["integrity"]["integrity_check"] == "ok"

    out_restore = subprocess.check_output(
        [
            sys.executable,
            str(script_path),
            "restore",
            "--backup",
            bkp_path,
            "--target",
            str(restored_db),
        ],
        text=True,
    )
    report = json.loads(out_restore)
    assert report["integrity_check"] == "ok"
    assert report["table_counts"]["patients"] == 1
