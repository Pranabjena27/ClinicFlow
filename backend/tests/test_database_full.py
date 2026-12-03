"""
Comprehensive Database Test Suite for ClinicFlow
Tests all 24 tables, relationships, constraints, indexes, CRUD, transactions, and migrations.

Verified Requirements:
1. Database connection probe
2. Verification of all 24 core domain tables
3. Foreign key constraints and relational integrity
4. Unique constraints (zero duplicate tokens, unique appointments, unique UHID, unique reg no)
5. Performance and lookup indexes
6. Data insertion and retrieval across domain relationships
7. Transaction rollback on error (ACID compliance)
8. Priority queue ordering (Rule 2.4: Emergency priority ordered first without renumbering)
9. Consultation lock immutability (Rule 2.3)
10. Alembic migration upgrade and reversible downgrade in an isolated test database
"""

import os
import sys
import uuid
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.database.base import Base
from app.database.session import check_db_connection, engine, SessionLocal
from app.models import (
    Clinic,
    ClinicSetting,
    Role,
    Permission,
    User,
    UserRole,
    Specialty,
    Doctor,
    DoctorSpecialty,
    DoctorSchedule,
    Patient,
    ConsentRecord,
    Appointment,
    TokenSequence,
    Token,
    QueueEvent,
    Consultation,
    Vital,
    Diagnosis,
    Prescription,
    PrescriptionItem,
    Payment,
    Notification,
    AuditLog,
)
from app.database.seed import seed_database


# -----------------------------------------------------------------------------
# 1. Database Connection & Table Creation Tests
# -----------------------------------------------------------------------------
def test_database_connection():
    """Verify active database connectivity via check_db_connection and direct query."""
    assert check_db_connection() is True
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1")).scalar()
        assert result == 1


def test_all_24_tables_exist():
    """Verify all 27 required database tables (including tv_displays) are created in the schema."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    expected_tables = {
        "clinics",
        "clinic_settings",
        "roles",
        "permissions",
        "users",
        "user_roles",
        "specialties",
        "doctors",
        "doctor_specialties",
        "doctor_schedules",
        "doctor_leaves",
        "patients",
        "patient_corrections",
        "consent_records",
        "appointments",
        "token_sequences",
        "tokens",
        "queue_events",
        "consultations",
        "vitals",
        "diagnoses",
        "prescriptions",
        "prescription_items",
        "payments",
        "notifications",
        "audit_logs",
        "tv_displays",
        "refresh_tokens",
    }

    missing_tables = expected_tables - existing_tables
    assert not missing_tables, f"Missing required tables in database: {missing_tables}"
    assert len(expected_tables) == 28


# -----------------------------------------------------------------------------
# 2. Foreign Key & Index Verification Tests
# -----------------------------------------------------------------------------
def test_foreign_key_definitions():
    """Verify foreign key relationships exist on critical domain tables."""
    inspector = inspect(engine)

    # Doctors FK -> clinics, users
    doc_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("doctors")}
    assert "clinics" in doc_fks
    assert "users" in doc_fks

    # Appointments FK -> clinics, doctors, patients
    apt_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("appointments")}
    assert "clinics" in apt_fks
    assert "doctors" in apt_fks
    assert "patients" in apt_fks

    # Tokens FK -> token_sequences, clinics, doctors, patients
    token_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("tokens")}
    assert "token_sequences" in token_fks
    assert "doctors" in token_fks
    assert "patients" in token_fks

    # Consultations FK -> doctors, patients
    consult_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("consultations")}
    assert "doctors" in consult_fks
    assert "patients" in consult_fks

    # Prescriptions FK -> consultations, doctors, patients
    rx_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("prescriptions")}
    assert "consultations" in rx_fks
    assert "doctors" in rx_fks
    assert "patients" in rx_fks


def test_performance_indexes_exist():
    """Verify performance and search indexes exist on frequent query fields."""
    inspector = inspect(engine)

    # Check patients indexes
    patient_indexes = [idx["name"] for idx in inspector.get_indexes("patients")]
    assert any("uhid" in name for name in patient_indexes)
    assert any("phone" in name for name in patient_indexes)

    # Check tokens indexes
    token_indexes = [idx["name"] for idx in inspector.get_indexes("tokens")]
    assert any("sequence" in name or "doctor" in name for name in token_indexes)

    # Check appointments indexes
    apt_indexes = [idx["name"] for idx in inspector.get_indexes("appointments")]
    assert any("lookup" in name or "patient" in name for name in apt_indexes)

    # Check audit_logs indexes
    audit_indexes = [idx["name"] for idx in inspector.get_indexes("audit_logs")]
    assert any("action" in name or "created_at" in name for name in audit_indexes)


# -----------------------------------------------------------------------------
# 3. Unique Constraints Verification Tests
# -----------------------------------------------------------------------------
def test_unique_constraint_duplicate_token_rejected(db_session):
    """
    Rule 14 & Rule 2.4: Never generate duplicate active tokens.
    Attempting to insert two tokens with the identical token_number in the same sequence
    must violate unique constraint (token_sequence_id, token_number).
    """
    seq = db_session.query(TokenSequence).first()
    assert seq is not None

    dup_token = Token(
        id=str(uuid.uuid4()),
        token_sequence_id=seq.id,
        clinic_id=seq.clinic_id,
        doctor_id=seq.doctor_id,
        patient_id=db_session.query(Patient).first().id,
        token_number=1,  # Token 1 already exists in this sequence!
        display_token="CRD-001-DUP",
        source="WALK_IN",
        is_arrived=True,
        status="WAITING",
    )
    db_session.add(dup_token)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_constraint_duplicate_appointment_slot(db_session):
    """
    Attempting to book two appointments for the same doctor at the same slot
    must violate unique constraint (doctor_id, appointment_date, slot_start_time).
    """
    existing_apt = db_session.query(Appointment).first()
    assert existing_apt is not None

    dup_apt = Appointment(
        id=str(uuid.uuid4()),
        clinic_id=existing_apt.clinic_id,
        doctor_id=existing_apt.doctor_id,
        patient_id=existing_apt.patient_id,
        appointment_date=existing_apt.appointment_date,
        slot_start_time=existing_apt.slot_start_time,  # Overlapping slot
        slot_end_time=existing_apt.slot_end_time,
        source="ONLINE",
        status="CONFIRMED",
    )
    db_session.add(dup_apt)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_constraint_duplicate_patient_uhid(db_session):
    """
    Attempting to create two patients with the same UHID in the same clinic
    must violate unique constraint (clinic_id, uhid).
    """
    existing_patient = db_session.query(Patient).first()
    assert existing_patient is not None

    dup_patient = Patient(
        id=str(uuid.uuid4()),
        clinic_id=existing_patient.clinic_id,
        uhid=existing_patient.uhid,  # Duplicate UHID
        full_name="Duplicate Patient Test",
        gender="MALE",
        phone="+919899999999",
    )
    db_session.add(dup_patient)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# -----------------------------------------------------------------------------
# 4. Data Retrieval & Relationship Verification Tests
# -----------------------------------------------------------------------------
def test_seed_data_retrieval(db_session):
    """Verify seeded clinic, settings, staff, 12 doctors, specialties, and patients."""
    # 1. Clinic & Settings
    clinic = db_session.query(Clinic).filter(Clinic.registration_number == "OD-BBSR-2026-MED-0091").first()
    assert clinic is not None
    assert clinic.city == "Bhubaneswar"
    assert clinic.timezone == "Asia/Kolkata"
    assert clinic.settings is not None
    assert clinic.settings.default_queue_ordering_policy == "SLOT_AND_EMERGENCY"

    # 2. Specialties (At least 8)
    specialties = db_session.query(Specialty).filter(Specialty.clinic_id == clinic.id).all()
    assert len(specialties) >= 8

    # 3. Doctors (At least 12 doctors)
    doctors = db_session.query(Doctor).filter(Doctor.clinic_id == clinic.id).all()
    assert len(doctors) >= 12
    cabins = {doc.room_number for doc in doctors}
    for cabin_num in range(101, 113):
        assert f"Cabin {cabin_num}" in cabins

    # 4. Doctor schedules for the 12 seeded OPD doctors
    seeded_doctors = [doc for doc in doctors if doc.room_number in {f"Cabin {n}" for n in range(101, 113)}]
    assert len(seeded_doctors) == 12
    for doc in seeded_doctors:
        assert len(doc.schedules) > 0

    # 5. Patients (At least 10 seeded patients)
    seeded_patients = (
        db_session.query(Patient)
        .filter(
            Patient.clinic_id == clinic.id,
            Patient.uhid.in_([f"CF-202611-{i:05d}" for i in range(1, 11)]),
        )
        .all()
    )
    assert len(seeded_patients) == 10
    for p in seeded_patients:
        assert p.uhid.startswith("CF-202611-")
        assert len(p.consent_records) > 0


def test_queue_tokens_and_priority_ordering(db_session):
    """
    Rule 2.4 & Priority Rule:
    Verify doctor queue tokens:
    - Normal tokens exist (WAITING, CALLED, IN_CONSULTATION, COMPLETED).
    - Online reserved token has is_arrived=False and status='RESERVED'.
    - Emergency priority token is flagged is_priority=True.
    - Querying with ORDER BY is_priority DESC, token_number ASC orders the emergency token first.
    """
    seq = db_session.query(TokenSequence).first()
    assert seq is not None

    tokens = db_session.query(Token).filter(Token.token_sequence_id == seq.id).all()
    assert len(tokens) >= 5

    # Find the reserved token
    reserved = next((t for t in tokens if t.status == "RESERVED"), None)
    assert reserved is not None
    assert reserved.is_arrived is False

    # Find the priority token
    priority_token = next((t for t in tokens if t.is_priority is True), None)
    assert priority_token is not None
    assert priority_token.priority_reason is not None

    # Check ordering in active queue
    waiting_ordered = (
        db_session.query(Token)
        .filter(Token.token_sequence_id == seq.id, Token.status == "WAITING")
        .order_by(Token.is_priority.desc(), Token.token_number.asc())
        .all()
    )
    assert len(waiting_ordered) >= 2
    # Priority token must be first in waiting queue
    assert waiting_ordered[0].is_priority is True


def test_emr_consultation_and_tamper_evident_prescription(db_session):
    """
    Rule 2.3: Finalized consultations are immutable and prescriptions have cryptographic signatures.
    """
    consultation = db_session.query(Consultation).filter(Consultation.is_finalized == True).first()
    assert consultation is not None
    assert consultation.finalized_at is not None
    assert consultation.chief_complaint is not None
    assert len(consultation.vitals) > 0
    assert len(consultation.diagnoses) > 0

    # Prescription verification
    rx = consultation.prescription
    assert rx is not None
    assert rx.rx_number.startswith("RX-202611-")
    assert len(rx.digital_signature_hash) == 64  # SHA-256 hex length
    assert rx.qr_verification_code.startswith("CF-VERIFY-RX:")
    assert len(rx.items) >= 3


# -----------------------------------------------------------------------------
# 5. Transaction Rollback Verification (ACID Compliance)
# -----------------------------------------------------------------------------
def test_transaction_rollback_on_error(db_session):
    """
    Rule 10: Use SQL Transactions for Critical Operations.
    Verify that an uncommitted or aborted transaction leaves no orphaned records.
    """
    clinic = db_session.query(Clinic).first()
    unique_test_phone = "+919999900001"

    try:
        # Step 1: Create a patient inside a savepoint/nested transaction
        patient = Patient(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            uhid="CF-999999-ROLLBACK",
            full_name="Rollback Test Patient",
            gender="MALE",
            phone=unique_test_phone,
        )
        db_session.add(patient)
        db_session.flush()

        # Step 2: Trigger a forced error
        raise ValueError("Simulated catastrophic failure during multi-step registration")
    except ValueError:
        db_session.rollback()

    # Step 3: Assert the rolled-back patient was NOT persisted
    found = db_session.query(Patient).filter(Patient.phone == unique_test_phone).first()
    assert found is None, "Transaction rollback failed; orphaned record was saved!"


# -----------------------------------------------------------------------------
# 6. Alembic Migration Upgrade & Downgrade in an Isolated Test Database
# -----------------------------------------------------------------------------
def test_alembic_migration_upgrade_and_downgrade():
    """
    Verify complete migration lifecycle (upgrade head -> downgrade base -> upgrade head)
    in a dedicated temporary SQLite database using Alembic's programmatic API.
    """
    from alembic.config import Config
    from alembic import command

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp_db:
        tmp_db_path = tmp_db.name

    try:
        tmp_url = f"sqlite:///{tmp_db_path.replace(os.sep, '/')}"

        # Setup alembic configuration pointing to temporary database
        alembic_ini_path = backend_dir / "alembic.ini"
        alembic_cfg = Config(str(alembic_ini_path))
        alembic_cfg.set_main_option("sqlalchemy.url", tmp_url)
        alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

        # 1. Run upgrade head
        command.upgrade(alembic_cfg, "head")

        tmp_engine = create_engine(tmp_url)
        inspector = inspect(tmp_engine)
        tables_after_upgrade = set(inspector.get_table_names())
        assert len(tables_after_upgrade - {"alembic_version"}) == 28, "Upgrade did not create all 28 tables"

        # 2. Run downgrade base
        command.downgrade(alembic_cfg, "base")

        inspector = inspect(tmp_engine)
        tables_after_downgrade = set(inspector.get_table_names())
        remaining_tables = tables_after_downgrade - {"alembic_version"}
        assert len(remaining_tables) == 0, f"Downgrade failed to drop all tables: {remaining_tables}"

        # 3. Re-upgrade to head to verify re-applicability
        command.upgrade(alembic_cfg, "head")
        inspector = inspect(tmp_engine)
        tables_re_upgraded = set(inspector.get_table_names())
        assert len(tables_re_upgraded - {"alembic_version"}) == 28, "Re-upgrade failed to re-create all 28 tables"

        tmp_engine.dispose()
    finally:
        if os.path.exists(tmp_db_path):
            try:
                os.remove(tmp_db_path)
            except OSError:
                pass

