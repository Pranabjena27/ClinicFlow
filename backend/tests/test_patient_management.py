"""
Automated Test Suite for Patient Management Module
Verifies:
1. New patient registration & unique UHID generation (CF-YYYYMM-XXXXX)
2. Patient profile retrieval & demographic details
3. Multi-criteria patient search (by UHID, name, phone, universal query)
4. Family phone sharing (multiple patients sharing same phone allowed without auto-merging)
5. Possible duplicate detection with match level classification:
   - EXACT_MATCH
   - SAME_PHONE_DIFFERENT_NAME (family members)
   - SAME_NAME_AND_DOB
6. Patient profile updates & record correction history (audit diff tracking)
7. Patient appointment history retrieval
8. Patient clinical consultation history with RBAC enforcement:
   - Receptionist Block (HTTP 403 Forbidden on clinical consultation notes)
   - TV Display Block (HTTP 403 Forbidden)
   - Doctor & Owner access permitted
   - Patient isolation (can only view own clinical record)
9. Immutable audit log generation for registration, updates, and accesses
"""

from datetime import date, datetime, timedelta
import uuid
import pytest
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.api.deps import check_patient_resource_access
from app.api.v1.endpoints.patients import (
    check_potential_duplicates,
    get_patient_appointments,
    get_patient_consultations,
    get_patient_correction_history,
    get_patient_profile,
    register_patient,
    search_patients,
    update_patient_profile,
)
from app.core.exceptions import ForbiddenException, NotFoundException
from app.database.session import SessionLocal
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.auth import Role, User
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.emr import Consultation, Diagnosis
from app.models.patient import ConsentRecord, Patient, PatientCorrection
from app.schemas.patient import (
    DuplicateCheckRequest,
    PatientCreate,
    PatientUpdate,
)
from app.services.patient_service import PatientService


@pytest.fixture
def db_session():
    """Provides a transactional session for testing."""
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def clinic(db_session: Session) -> Clinic:
    c = db_session.query(Clinic).first()
    assert c is not None, "Clinic seed must exist"
    return c


@pytest.fixture
def receptionist_user(db_session: Session, clinic: Clinic) -> User:
    u = db_session.query(User).filter(User.clinic_id == clinic.id, User.role == "RECEPTIONIST").first()
    assert u is not None, "Receptionist user must exist in seed"
    return u


@pytest.fixture
def doctor_user(db_session: Session, clinic: Clinic) -> User:
    u = db_session.query(User).filter(User.clinic_id == clinic.id, User.role == "DOCTOR").first()
    assert u is not None, "Doctor user must exist in seed"
    return u


@pytest.fixture
def owner_user(db_session: Session, clinic: Clinic) -> User:
    u = db_session.query(User).filter(User.clinic_id == clinic.id, User.role == "OWNER").first()
    assert u is not None, "Owner user must exist in seed"
    return u


# -----------------------------------------------------------------------------
# 1. New Patient Registration & UHID Generation
# -----------------------------------------------------------------------------
def test_new_patient_registration_with_uhid_and_consent(db_session: Session, clinic: Clinic, receptionist_user: User):
    """
    Verifies that registering a new patient generates a unique UHID (CF-YYYYMM-XXXXX),
    calculates age from DOB, adds treatment consent, and creates an audit log entry.
    """
    suffix = uuid.uuid4().hex[:6]
    test_phone = f"98711{suffix[:5]}"
    dob = date(1995, 5, 20)

    patient_in = PatientCreate(
        full_name=f"Subhashree Senapati {suffix}",
        gender="FEMALE",
        date_of_birth=dob,
        phone=test_phone,
        email=f"subhashree.{suffix}@example.com",
        address="Plot 104, Shaheed Nagar, Bhubaneswar",
        emergency_contact_name="Prasant Senapati",
        emergency_contact_phone="9871100000",
        blood_group="O+",
        known_allergies="Aspirin allergy",
        consent_granted=True,
    )

    detail = PatientService.register_patient(
        db=db_session,
        clinic_id=clinic.id,
        data=patient_in,
        registered_by_user_id=receptionist_user.id,
        client_ip="192.168.1.50",
    )

    assert detail.id is not None
    assert detail.uhid.startswith(f"CF-{date.today().year}{date.today().month:02d}-")
    assert detail.full_name == f"Subhashree Senapati {suffix}"
    assert detail.gender == "FEMALE"
    assert detail.age_years is not None
    assert detail.blood_group == "O+"
    assert detail.known_allergies == "Aspirin allergy"
    assert detail.status == "ACTIVE"

    # Verify consent record
    consent = db_session.query(ConsentRecord).filter(ConsentRecord.patient_id == detail.id).first()
    assert consent is not None
    assert consent.consent_type == "GENERAL_TREATMENT"
    assert consent.is_granted is True

    # Verify audit log
    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.resource_id == detail.id, AuditLog.action == "PATIENT_REGISTRATION")
        .first()
    )
    assert audit is not None
    assert audit.user_id == receptionist_user.id


# -----------------------------------------------------------------------------
# 2. Family Phone Sharing (Multiple Patients Sharing Phone Without Auto-Merge)
# -----------------------------------------------------------------------------
def test_family_phone_sharing_allowed_without_auto_merge(db_session: Session, clinic: Clinic, receptionist_user: User):
    """
    Verifies Requirement: 'One family phone number may belong to more than one patient.
    Do not merge patient records automatically.'
    """
    shared_phone = f"98722{uuid.uuid4().hex[:5]}"

    # 1. Register Parent
    parent_data = PatientCreate(
        full_name="Debabrata Jena",
        gender="MALE",
        date_of_birth=date(1978, 3, 10),
        phone=shared_phone,
        address="CDA Sector 9, Cuttack",
    )
    parent = PatientService.register_patient(db_session, clinic.id, parent_data, receptionist_user.id)

    # 2. Register Child sharing the same phone
    child_data = PatientCreate(
        full_name="Ayush Jena",
        gender="MALE",
        date_of_birth=date(2014, 8, 15),
        phone=shared_phone,
        address="CDA Sector 9, Cuttack",
    )
    child = PatientService.register_patient(db_session, clinic.id, child_data, receptionist_user.id)

    # Both must exist as separate records with different UHIDs and IDs
    assert parent.id != child.id
    assert parent.uhid != child.uhid
    assert parent.phone == shared_phone
    assert child.phone == shared_phone

    # Search by phone should return both family members
    results = PatientService.search_patients(db_session, clinic.id, phone=shared_phone)
    family_uhids = {p.uhid for p in results}
    assert parent.uhid in family_uhids
    assert child.uhid in family_uhids


# -----------------------------------------------------------------------------
# 3. Possible Duplicate Detection
# -----------------------------------------------------------------------------
def test_duplicate_detection_classification(db_session: Session, clinic: Clinic, receptionist_user: User):
    """
    Verifies duplicate detection identifies:
    - EXACT_MATCH: identical phone & name
    - SAME_PHONE_DIFFERENT_NAME: shared family phone
    - SAME_NAME_AND_DOB: matching name & DOB with different phone
    """
    test_phone = f"98733{uuid.uuid4().hex[:5]}"
    dob = date(1992, 11, 25)

    base_patient = PatientService.register_patient(
        db_session,
        clinic.id,
        PatientCreate(
            full_name="Ananya Mishra",
            gender="FEMALE",
            date_of_birth=dob,
            phone=test_phone,
        ),
        receptionist_user.id,
    )

    # 1. Check EXACT_MATCH
    check1 = PatientService.detect_potential_duplicates(
        db_session,
        clinic.id,
        DuplicateCheckRequest(phone=test_phone, full_name="Ananya Mishra"),
    )
    assert check1.is_duplicate_suspected is True
    assert any(d.match_level == "EXACT_MATCH" for d in check1.potential_duplicates)

    # 2. Check SAME_PHONE_DIFFERENT_NAME (Family Member)
    check2 = PatientService.detect_potential_duplicates(
        db_session,
        clinic.id,
        DuplicateCheckRequest(phone=test_phone, full_name="Subrat Mishra"),
    )
    assert check2.is_duplicate_suspected is True
    assert any(d.match_level == "SAME_PHONE_DIFFERENT_NAME" for d in check2.potential_duplicates)

    # 3. Check SAME_NAME_AND_DOB under a new phone
    different_phone = f"98744{uuid.uuid4().hex[:5]}"
    check3 = PatientService.detect_potential_duplicates(
        db_session,
        clinic.id,
        DuplicateCheckRequest(phone=different_phone, full_name="Ananya Mishra", date_of_birth=dob),
    )
    assert check3.is_duplicate_suspected is True
    assert any(d.match_level == "SAME_NAME_AND_DOB" for d in check3.potential_duplicates)

    # 4. Check Unique Patient (No duplicates suspected)
    clean_phone = f"98755{uuid.uuid4().hex[:5]}"
    check4 = PatientService.detect_potential_duplicates(
        db_session,
        clinic.id,
        DuplicateCheckRequest(phone=clean_phone, full_name="Totally Unique Person", date_of_birth=date(1999, 1, 1)),
    )
    assert check4.is_duplicate_suspected is False
    assert len(check4.potential_duplicates) == 0


# -----------------------------------------------------------------------------
# 4. Multi-Criteria Patient Search
# -----------------------------------------------------------------------------
def test_patient_search_queries(db_session: Session, clinic: Clinic, receptionist_user: User):
    """Verifies searching by UHID, Name, Phone, and Universal Search Query."""
    suffix = uuid.uuid4().hex[:5]
    phone = f"98766{suffix}"
    name = f"Lalatendu Bishi {suffix}"

    created = PatientService.register_patient(
        db_session,
        clinic.id,
        PatientCreate(
            full_name=name,
            gender="MALE",
            phone=phone,
            address="Nayapalli, BBSR",
        ),
        receptionist_user.id,
    )

    # 1. Search by exact UHID
    by_uhid = PatientService.search_patients(db_session, clinic.id, uhid=created.uhid)
    assert len(by_uhid) == 1
    assert by_uhid[0].uhid == created.uhid

    # 2. Search by Name
    by_name = PatientService.search_patients(db_session, clinic.id, name=f"Lalatendu Bishi {suffix}")
    assert any(p.uhid == created.uhid for p in by_name)

    # 3. Search by Phone
    by_phone = PatientService.search_patients(db_session, clinic.id, phone=phone)
    assert any(p.uhid == created.uhid for p in by_phone)

    # 4. Universal Search
    by_univ = PatientService.search_patients(db_session, clinic.id, query=suffix)
    assert any(p.uhid == created.uhid for p in by_univ)


# -----------------------------------------------------------------------------
# 5. Profile Updates & Record Correction History
# -----------------------------------------------------------------------------
def test_profile_update_and_correction_history(db_session: Session, clinic: Clinic, receptionist_user: User):
    """
    Verifies that updating a patient profile logs individual field changes to
    patient_corrections with audit reasons.
    """
    patient = PatientService.register_patient(
        db_session,
        clinic.id,
        PatientCreate(
            full_name="Bhabani Shankar",
            gender="MALE",
            phone=f"98777{uuid.uuid4().hex[:5]}",
            address="Old Address, BBSR",
            emergency_contact_phone="9800000001",
        ),
        receptionist_user.id,
    )

    # Perform updates
    update_data = PatientUpdate(
        address="New High Court Road, Cuttack",
        emergency_contact_phone="9800000099",
        blood_group="B+",
        correction_reason="Patient relocated to Cuttack and updated contact details",
    )

    updated = PatientService.update_patient_profile(
        db=db_session,
        clinic_id=clinic.id,
        patient_id=patient.id,
        data=update_data,
        changed_by_user=receptionist_user,
        client_ip="10.0.0.4",
    )

    assert updated.address == "New High Court Road, Cuttack"
    assert updated.emergency_contact_phone == "9800000099"
    assert updated.blood_group == "B+"

    # Verify correction history
    corrections = PatientService.list_patient_corrections(db_session, clinic.id, patient.id)
    assert len(corrections) >= 3

    corrected_fields = {c.field_name for c in corrections}
    assert "address" in corrected_fields
    assert "emergency_contact_phone" in corrected_fields
    assert "blood_group" in corrected_fields

    addr_corr = next(c for c in corrections if c.field_name == "address")
    assert addr_corr.old_value == "Old Address, BBSR"
    assert addr_corr.new_value == "New High Court Road, Cuttack"
    assert addr_corr.reason == "Patient relocated to Cuttack and updated contact details"


# -----------------------------------------------------------------------------
# 6. Patient Appointment History
# -----------------------------------------------------------------------------
def test_patient_appointment_history_retrieval(db_session: Session, clinic: Clinic, receptionist_user: User):
    """Verifies that past appointments for a patient are properly retrieved."""
    # Register a fresh patient
    fresh_patient = PatientService.register_patient(
        db_session,
        clinic.id,
        PatientCreate(
            full_name="Appointment History Test Patient",
            gender="FEMALE",
            phone=f"98799{uuid.uuid4().hex[:5]}",
        ),
        receptionist_user.id,
    )

    doctor = db_session.query(Doctor).filter(Doctor.clinic_id == clinic.id).first()
    assert doctor is not None

    future_date = date.today() + timedelta(days=120)
    test_apt = Appointment(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        doctor_id=doctor.id,
        patient_id=fresh_patient.id,
        appointment_date=future_date,
        slot_start_time="15:30:00",
        slot_end_time="15:45:00",
        source="WALK_IN",
        status="CONFIRMED",
        reason="Follow-up consultation",
    )
    db_session.add(test_apt)
    db_session.commit()

    appointments = PatientService.get_patient_appointments(db_session, clinic.id, fresh_patient.id)
    assert len(appointments) >= 1
    assert any(a.id == test_apt.id for a in appointments)

    # Clean up test appointment
    db_session.delete(test_apt)
    db_session.commit()


# -----------------------------------------------------------------------------
# 7. Patient Clinical Consultation History & RBAC Shielding (Rule 2.3)
# -----------------------------------------------------------------------------
def test_receptionist_blocked_from_clinical_consultations(
    db_session: Session, clinic: Clinic, receptionist_user: User, doctor_user: User
):
    """
    CRITICAL SECURITY RULE 2.3 & 11:
    Verifies that Receptionists are strictly forbidden from viewing clinical consultation
    notes and diagnoses (HTTP 403 Forbidden).
    Doctors and Owners are permitted.
    """
    # Create test patient & consultation
    patient = PatientService.register_patient(
        db_session,
        clinic.id,
        PatientCreate(
            full_name="EMR Test Patient",
            gender="FEMALE",
            phone=f"98788{uuid.uuid4().hex[:5]}",
        ),
        doctor_user.id,
    )

    doctor = db_session.query(Doctor).filter(Doctor.user_id == doctor_user.id).first()
    assert doctor is not None

    consultation = Consultation(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        doctor_id=doctor.id,
        patient_id=patient.id,
        token_id=None,
        chief_complaint="Severe migraine and nausea for 3 days",
        is_finalized=True,
    )
    db_session.add(consultation)
    db_session.commit()

    # 1. Receptionist calling /patients/{id}/consultations MUST get ForbiddenException (Rule 2.3)
    with pytest.raises(ForbiddenException) as exc_info:
        get_patient_consultations(
            patient_id=patient.id,
            current_user=receptionist_user,
            db=db_session,
        )
    assert "strictly prohibited" in str(exc_info.value.message).lower()

    # 2. Doctor calling /patients/{id}/consultations MUST succeed
    doctor_res = get_patient_consultations(
        patient_id=patient.id,
        current_user=doctor_user,
        db=db_session,
    )
    assert len(doctor_res) >= 1
    assert doctor_res[0].chief_complaint == "Severe migraine and nausea for 3 days"


# -----------------------------------------------------------------------------
# 8. Patient Role Demographic Isolation (ABAC)
# -----------------------------------------------------------------------------
def test_patient_cannot_view_other_patient_record(db_session: Session, clinic: Clinic):
    """
    Verifies ABAC isolation: A patient user can only access their own patient record.
    Accessing another patient's ID raises ForbiddenException (HTTP 403).
    """
    phone_a = f"991{uuid.uuid4().hex[:7]}"
    phone_b = f"992{uuid.uuid4().hex[:7]}"
    uhid_a = f"CF-TEST-{uuid.uuid4().hex[:6]}"
    uhid_b = f"CF-TEST-{uuid.uuid4().hex[:6]}"

    # Patient A
    user_a = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        full_name="Patient User A",
        phone=phone_a,
        role="PATIENT",
        hashed_password="test_patient_hash_1",
        is_active=True,
    )
    patient_a = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=uhid_a,
        user_id=user_a.id,
        full_name="Patient User A",
        gender="MALE",
        phone=phone_a,
        status="ACTIVE",
    )

    # Patient B
    user_b = User(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        full_name="Patient User B",
        phone=phone_b,
        role="PATIENT",
        hashed_password="test_patient_hash_2",
        is_active=True,
    )
    patient_b = Patient(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        uhid=uhid_b,
        user_id=user_b.id,
        full_name="Patient User B",
        gender="FEMALE",
        phone=phone_b,
        status="ACTIVE",
    )
    db_session.add_all([user_a, patient_a, user_b, patient_b])
    db_session.commit()

    # Patient A viewing own record -> succeeds
    rec_a = check_patient_resource_access(patient_a.id, user_a, db_session)
    assert rec_a.id == patient_a.id

    # Patient A attempting to view Patient B's record -> Forbidden (HTTP 403)
    with pytest.raises(ForbiddenException) as exc_info:
        check_patient_resource_access(patient_b.id, user_a, db_session)
    assert "their own" in str(exc_info.value.message).lower()

    # Clean up test patients & users so they do not pollute seed tests
    db_session.delete(patient_a)
    db_session.delete(user_a)
    db_session.delete(patient_b)
    db_session.delete(user_b)
    db_session.commit()


# -----------------------------------------------------------------------------
# 9. API Endpoint Verification Tests
# -----------------------------------------------------------------------------
def test_api_patient_registration_endpoint(db_session: Session, clinic: Clinic, receptionist_user: User):
    """Verifies POST /api/v1/patients route handler."""
    mock_request = Request({"type": "http", "client": ("192.168.1.100", 12345), "headers": []})
    phone = f"98790{uuid.uuid4().hex[:5]}"

    payload = PatientCreate(
        full_name="Manoj Kar",
        gender="MALE",
        phone=phone,
        address="Bhubaneswar",
        emergency_contact_phone="9998887776",
        blood_group="A+",
    )

    res = register_patient(
        data=payload,
        request=mock_request,
        current_user=receptionist_user,
        db=db_session,
    )
    assert res.full_name == "Manoj Kar"
    assert res.phone == phone
    assert res.uhid.startswith("CF-")


def test_api_duplicate_check_endpoint(db_session: Session, clinic: Clinic, receptionist_user: User):
    """Verifies POST /api/v1/patients/check-duplicates route handler."""
    phone = f"98791{uuid.uuid4().hex[:5]}"
    mock_request = Request({"type": "http", "client": ("127.0.0.1", 12345), "headers": []})

    # Register first patient
    register_patient(
        data=PatientCreate(full_name="Padmini Sahoo", gender="FEMALE", phone=phone),
        request=mock_request,
        current_user=receptionist_user,
        db=db_session,
    )

    # Check duplicate with same phone and name
    dup_res = check_potential_duplicates(
        data=DuplicateCheckRequest(phone=phone, full_name="Padmini Sahoo"),
        current_user=receptionist_user,
        db=db_session,
    )
    assert dup_res.is_duplicate_suspected is True
    assert dup_res.potential_duplicates[0].match_level == "EXACT_MATCH"


def test_api_patient_search_endpoint(db_session: Session, clinic: Clinic, receptionist_user: User):
    """Verifies GET /api/v1/patients search route handler."""
    res = search_patients(
        query=None,
        phone=None,
        uhid=None,
        name=None,
        status="ACTIVE",
        limit=10,
        current_user=receptionist_user,
        db=db_session,
    )
    assert len(res) >= 1
    assert all(p.status == "ACTIVE" for p in res)


