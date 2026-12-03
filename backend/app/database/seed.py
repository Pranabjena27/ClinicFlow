"""
Synthetic Development Seed Data for ClinicFlow.
Generates realistic testing fixtures for a multi-specialty medical clinic:
- 1 Clinic ("Kalinga Multi-Specialty Health Centre", Bhubaneswar, Odisha)
- Clinic Settings & Queue Ordering Policies
- 6 RBAC Roles & 12 Granular Permissions
- 8 Medical Specialties (Cardiology, Pediatrics, Orthopedics, General Medicine, etc.)
- 12 Doctors with Cabin assignments (101-112), qualifications, fees, and schedules
- Clinic staff (Owner, Receptionists, Nurses, TV display accounts)
- 10 Synthetic Patients with valid UHID format and digital consent records
- Sample Appointments, Token Sequences, and real-time Queue Tokens
- Sample Consultation notes, Vitals, Diagnoses, Prescriptions with cryptographic verification
- Sample Payment receipts and Audit log entries

NEVER uses real-world patient records. Strictly synthetic data.
"""

import sys
import uuid
import hashlib
import hmac
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from sqlalchemy.orm import Session

# Ensure backend root is in sys.path
backend_dir = Path(__file__).resolve().parent.parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.core.config import settings
from app.core.security import hash_password
from app.database.session import SessionLocal, engine
from app.models import (
    Base,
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


def seed_database(db: Session) -> None:
    """Populates the database with realistic synthetic test fixtures."""
    if settings.ENVIRONMENT.lower().strip() in ("staging", "production"):
        raise RuntimeError(
            f"Synthetic seed_database() is prohibited when ENVIRONMENT='{settings.ENVIRONMENT}'."
        )

    now_utc = datetime.now(timezone.utc)
    today = now_utc.date()

    # Check if clinic already exists to avoid duplicate seed runs
    existing_clinic = db.query(Clinic).filter(Clinic.registration_number == "OD-BBSR-2026-MED-0091").first()
    if existing_clinic:
        print("[SEED] Clinic 'Kalinga Multi-Specialty Health Centre' already seeded. Skipping.")
        return

    print("[SEED] Starting synthetic database population...")

    # -------------------------------------------------------------------------
    # 1. Clinic & Operational Settings
    # -------------------------------------------------------------------------
    clinic = Clinic(
        id=str(uuid.uuid4()),
        name="Kalinga Multi-Specialty Health Centre",
        registration_number="OD-BBSR-2026-MED-0091",
        phone="+916742500000",
        email="contact@kalingaclinic.example.com",
        address="Plot 42, Janpath, Saheed Nagar",
        city="Bhubaneswar",
        state="Odisha",
        pincode="751007",
        timezone="Asia/Kolkata",
        is_active=True,
    )
    db.add(clinic)
    db.flush()

    clinic_setting = ClinicSetting(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        daily_walkin_cutoff_time="20:00",
        online_appointment_grace_minutes=20,
        default_queue_ordering_policy="SLOT_AND_EMERGENCY",
        enable_audio_chime=True,
        audio_languages="en,hi,or",
    )
    db.add(clinic_setting)

    # -------------------------------------------------------------------------
    # 2. RBAC Roles & Permissions
    # -------------------------------------------------------------------------
    roles_data = [
        ("OWNER", "Clinic Owner and Medical Director with unrestricted management access"),
        ("DOCTOR", "Licensed Consulting Physician with patient consultation and EMR access"),
        ("RECEPTIONIST", "Front Desk Receptionist for registration, appointment check-in, and billing"),
        ("NURSE", "Clinical Triage Nurse for patient vitals assessment and queue prep"),
        ("PATIENT", "Registered Patient with portal booking and queue tracking privileges"),
        ("TV_DISPLAY", "Dedicated read-only public waiting room TV display client"),
        ("SYSTEM_ADMIN", "Technical System Administrator for maintenance, security and operations"),
    ]
    roles_map = {}
    for name, desc in roles_data:
        role = Role(id=str(uuid.uuid4()), name=name, description=desc)
        db.add(role)
        roles_map[name] = role
    db.flush()

    permissions_data = [
        ("auth:login", "Account authentication", "auth"),
        ("patient:register", "Register new patient records", "patient"),
        ("patient:view_mpi", "Search and view patient demographic master index", "patient"),
        ("queue:issue_token", "Issue walk-in queue tokens", "queue"),
        ("queue:call_token", "Call next patient to consultation cabin", "queue"),
        ("consultation:write", "Record clinical examination and notes", "emr"),
        ("consultation:read_phi", "Access Protected Health Information (PHI)", "emr"),
        ("rx:issue", "Digitally sign and issue medical prescriptions", "emr"),
        ("rx:verify", "Verify tamper-proof prescription QR codes", "emr"),
        ("billing:collect", "Collect consultation fees and issue receipts", "billing"),
        ("audit:read", "Inspect compliance and access audit logs", "audit"),
        ("settings:manage", "Configure clinic schedules and queue policies", "settings"),
    ]
    for code, desc, mod in permissions_data:
        perm = Permission(id=str(uuid.uuid4()), code=code, description=desc, module=mod)
        db.add(perm)
    db.flush()

    # Default common password hash for synthetic test accounts: "ClinicFlow@2026"
    test_password_hash = hash_password("ClinicFlow@2026")

    # -------------------------------------------------------------------------
    # 3. Clinic Staff Accounts (Owner, Receptionists, Nurses, TV Display)
    # -------------------------------------------------------------------------
    def create_user_with_role(full_name: str, phone: str, email: str, role_name: str) -> User:
        user = User(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            email=email,
            phone=phone,
            hashed_password=test_password_hash,
            full_name=full_name,
            role=role_name,
            is_active=True,
        )
        db.add(user)
        db.flush()
        user_role = UserRole(
            id=str(uuid.uuid4()),
            user_id=user.id,
            role_id=roles_map[role_name].id,
            clinic_id=clinic.id,
        )
        db.add(user_role)
        return user

    owner_user = create_user_with_role(
        "Dr. Ashok Kumar Ray", "+919800000000", "owner@kalingaclinic.example.com", "OWNER"
    )
    rec1_user = create_user_with_role(
        "Priyadarshini Sahoo", "+919800000013", "reception1@kalingaclinic.example.com", "RECEPTIONIST"
    )
    rec2_user = create_user_with_role(
        "Rakesh Kumar Swain", "+919800000014", "reception2@kalingaclinic.example.com", "RECEPTIONIST"
    )
    nurse1_user = create_user_with_role(
        "Sanghamitra Nayak", "+919800000015", "nurse1@kalingaclinic.example.com", "NURSE"
    )
    nurse2_user = create_user_with_role(
        "Tapaswini Panda", "+919800000016", "nurse2@kalingaclinic.example.com", "NURSE"
    )
    tv_display_user = create_user_with_role(
        "Waiting Room TV Lobby 1", "+919800000017", "tv1@kalingaclinic.example.com", "TV_DISPLAY"
    )
    admin_user = create_user_with_role(
        "SysAdmin ClinicFlow", "+919800000019", "admin@kalingaclinic.example.com", "SYSTEM_ADMIN"
    )

    # -------------------------------------------------------------------------
    # 4. Medical Specialties
    # -------------------------------------------------------------------------
    specialties_data = [
        ("Cardiology", "CRD", "Heart and cardiovascular diseases"),
        ("Pediatrics", "PED", "Infant, child, and adolescent healthcare"),
        ("Orthopedics", "ORT", "Musculoskeletal system, joints, and spine"),
        ("General Medicine", "GEN", "Adult internal medicine and chronic diseases"),
        ("Dermatology", "DER", "Skin, hair, nail conditions and cosmetology"),
        ("Gynecology & Obstetrics", "GYN", "Women's health, maternity, and obstetrics"),
        ("ENT", "ENT", "Ear, nose, throat, head and neck disorders"),
        ("Ophthalmology", "OPH", "Comprehensive eye care and vision therapy"),
    ]
    specialties_map = {}
    for name, code, desc in specialties_data:
        spec = Specialty(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            name=name,
            code=code,
            description=desc,
            is_active=True,
        )
        db.add(spec)
        specialties_map[code] = spec
    db.flush()

    # -------------------------------------------------------------------------
    # 5. Doctors (12 Doctors across 8 Specialties)
    # -------------------------------------------------------------------------
    doctors_seed_data = [
        # Name, Phone, Email, SpecCode, RegNo, Qual, Room, Fee, AvgMins
        (
            "Dr. Rajesh Kumar Mohapatra",
            "+919800000001",
            "rajesh.mohapatra@kalingaclinic.example.com",
            "CRD",
            "MCI-14201",
            "MBBS, MD (Cardiology), DM",
            "Cabin 101",
            700.00,
            15,
        ),
        (
            "Dr. Sunita Priyadarshini Tripathy",
            "+919800000002",
            "sunita.tripathy@kalingaclinic.example.com",
            "PED",
            "MCI-18302",
            "MBBS, MD (Pediatrics), DCH",
            "Cabin 102",
            500.00,
            15,
        ),
        (
            "Dr. Alok Ranjan Nayak",
            "+919800000003",
            "alok.nayak@kalingaclinic.example.com",
            "ORT",
            "MCI-21405",
            "MBBS, MS (Orthopedics)",
            "Cabin 103",
            600.00,
            15,
        ),
        (
            "Dr. Meera Satpathy",
            "+919800000004",
            "meera.satpathy@kalingaclinic.example.com",
            "GEN",
            "MCI-11984",
            "MBBS, MD (General Medicine)",
            "Cabin 104",
            400.00,
            15,
        ),
        (
            "Dr. Bikram Keshari Rout",
            "+919800000005",
            "bikram.rout@kalingaclinic.example.com",
            "DER",
            "MCI-25619",
            "MBBS, MD (Dermatology, Venereology)",
            "Cabin 105",
            500.00,
            15,
        ),
        (
            "Dr. Prativa Dash",
            "+919800000006",
            "prativa.dash@kalingaclinic.example.com",
            "GYN",
            "MCI-17554",
            "MBBS, MS (Obstetrics & Gynecology)",
            "Cabin 106",
            600.00,
            15,
        ),
        (
            "Dr. Soumya Ranjan Panda",
            "+919800000007",
            "soumya.panda@kalingaclinic.example.com",
            "ENT",
            "MCI-19882",
            "MBBS, MS (ENT)",
            "Cabin 107",
            500.00,
            15,
        ),
        (
            "Dr. Madhusudan Mishra",
            "+919800000008",
            "madhusudan.mishra@kalingaclinic.example.com",
            "OPH",
            "MCI-16447",
            "MBBS, MS (Ophthalmology)",
            "Cabin 108",
            500.00,
            15,
        ),
        (
            "Dr. Archana Patnaik",
            "+919800000009",
            "archana.patnaik@kalingaclinic.example.com",
            "GEN",
            "MCI-22310",
            "MBBS, DNB (Family Medicine)",
            "Cabin 109",
            400.00,
            15,
        ),
        (
            "Dr. Debashis Pradhan",
            "+919800000010",
            "debashis.pradhan@kalingaclinic.example.com",
            "CRD",
            "MCI-28763",
            "MBBS, MD (Medicine), DM (Cardio)",
            "Cabin 110",
            700.00,
            15,
        ),
        (
            "Dr. Lipsa Biswal",
            "+919800000011",
            "lipsa.biswal@kalingaclinic.example.com",
            "PED",
            "MCI-30114",
            "MBBS, DNB (Pediatrics)",
            "Cabin 111",
            500.00,
            15,
        ),
        (
            "Dr. Subrat Kumar Behera",
            "+919800000012",
            "subrat.behera@kalingaclinic.example.com",
            "ORT",
            "MCI-26991",
            "MBBS, D.Ortho, M.Ch (Ortho)",
            "Cabin 112",
            600.00,
            15,
        ),
    ]

    doctors_map = {}
    for (
        name,
        phone,
        email,
        spec_code,
        reg_no,
        qual,
        room,
        fee,
        avg_mins,
    ) in doctors_seed_data:
        doc_user = create_user_with_role(name, phone, email, "DOCTOR")
        doctor = Doctor(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            user_id=doc_user.id,
            medical_reg_no=reg_no,
            qualification=qual,
            room_number=room,
            consultation_fee=fee,
            avg_consult_minutes=avg_mins,
            status="AVAILABLE",
            is_active=True,
        )
        db.add(doctor)
        db.flush()

        doc_spec = DoctorSpecialty(
            id=str(uuid.uuid4()),
            doctor_id=doctor.id,
            specialty_id=specialties_map[spec_code].id,
            is_primary=True,
        )
        db.add(doc_spec)

        # Weekly schedule: Monday to Saturday (0 to 5)
        for day in range(6):
            sched_morning = DoctorSchedule(
                id=str(uuid.uuid4()),
                doctor_id=doctor.id,
                clinic_id=clinic.id,
                day_of_week=day,
                shift_name="Morning Shift",
                start_time="09:00:00",
                end_time="13:00:00",
                slot_duration_mins=15,
                max_online_slots=10,
                max_walkin_slots=20,
                is_active=True,
            )
            sched_evening = DoctorSchedule(
                id=str(uuid.uuid4()),
                doctor_id=doctor.id,
                clinic_id=clinic.id,
                day_of_week=day,
                shift_name="Evening Shift",
                start_time="16:00:00",
                end_time="20:00:00",
                slot_duration_mins=15,
                max_online_slots=10,
                max_walkin_slots=20,
                is_active=True,
            )
            db.add_all([sched_morning, sched_evening])

        doctors_map[reg_no] = doctor

    # Assign secondary specialty (Dr. Meera Satpathy MCI-11984 also consults in Cardiology CRD)
    if "MCI-11984" in doctors_map and "CRD" in specialties_map:
        sec_spec = DoctorSpecialty(
            id=str(uuid.uuid4()),
            doctor_id=doctors_map["MCI-11984"].id,
            specialty_id=specialties_map["CRD"].id,
            is_primary=False,
        )
        db.add(sec_spec)

    db.flush()

    # -------------------------------------------------------------------------
    # 6. Synthetic Patients (10 Patients with valid UHID CF-202611-XXXXX)
    # -------------------------------------------------------------------------
    patients_data = [
        ("Ramesh Chandra Das", "MALE", date(1982, 4, 15), 44, "+919800000021", "B+", "Penicillin", "Nayapalli, BBSR"),
        ("Sanjukta Mohanty", "FEMALE", date(1990, 8, 22), 36, "+919800000022", "O+", "Sulfa drugs", "Khandagiri, BBSR"),
        ("Manoj Kumar Sahoo", "MALE", date(1975, 11, 5), 51, "+919800000023", "A+", None, "Chandrasekharpur, BBSR"),
        ("Anita Rout", "FEMALE", date(1998, 2, 18), 28, "+919800000024", "AB+", None, "Patia, BBSR"),
        ("Basanta Kumar Pradhan", "MALE", date(1968, 6, 30), 58, "+919800000025", "O-", "Aspirin", "Old Town, BBSR"),
        ("Pooja Priyadarshini", "FEMALE", date(2001, 9, 12), 25, "+919800000026", "B+", None, "Jayadev Vihar, BBSR"),
        ("Dhiren Kumar Barik", "MALE", date(1986, 12, 3), 40, "+919800000027", "A-", None, "Rasulgarh, BBSR"),
        ("Mamata Swain", "FEMALE", date(1993, 7, 27), 33, "+919800000028", "O+", "Ibuprofen", "Baramunda, BBSR"),
        ("Santosh Kumar Jena", "MALE", date(1955, 3, 10), 71, "+919800000029", "B+", None, "Saheed Nagar, BBSR"),
        ("Snigdha Mohapatra", "FEMALE", date(2015, 5, 14), 11, "+919800000030", "A+", None, "Unit 4, BBSR"),
    ]

    patients_list = []
    for idx, (name, gender, dob, age, phone, blood, allergies, addr) in enumerate(patients_data, start=1):
        uhid = f"CF-202611-{idx:05d}"
        patient = Patient(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            uhid=uhid,
            full_name=name,
            gender=gender,
            date_of_birth=dob,
            age_years=age,
            phone=phone,
            address=addr,
            blood_group=blood,
            known_allergies=allergies,
            emergency_contact_name=f"Family of {name.split()[0]}",
            emergency_contact_phone="+919800009999",
        )
        db.add(patient)
        db.flush()

        consent = ConsentRecord(
            id=str(uuid.uuid4()),
            clinic_id=clinic.id,
            patient_id=patient.id,
            consent_type="GENERAL_TREATMENT_AND_DATA_PROCESSING",
            is_granted=True,
            granted_at=now_utc - timedelta(days=idx),
            ip_address="127.0.0.1",
            signature_hash=hashlib.sha256(f"{patient.id}-{uhid}".encode()).hexdigest(),
        )
        db.add(consent)
        patients_list.append(patient)

    db.flush()

    # -------------------------------------------------------------------------
    # 7. Today's Token Sequences and Queue Tokens (Cardiology Cabin 101)
    # -------------------------------------------------------------------------
    crd_doctor = doctors_map["MCI-14201"]  # Dr. Rajesh Kumar Mohapatra (Cardiology)

    token_sequence = TokenSequence(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        sequence_date=today,
        current_serving_token=2,
        last_assigned_token=5,
        is_active=True,
    )
    db.add(token_sequence)
    db.flush()

    # Create appointments for patient 1 and patient 5
    apt1 = Appointment(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[0].id,
        appointment_date=today,
        slot_start_time="09:00:00",
        slot_end_time="09:15:00",
        source="WALK_IN",
        status="CHECKED_IN",
        reason="Chest discomfort on exertion",
    )
    apt5 = Appointment(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[4].id,
        appointment_date=today,
        slot_start_time="11:00:00",
        slot_end_time="11:15:00",
        source="ONLINE",
        status="CONFIRMED",
        reason="Follow-up hypertension review",
    )
    db.add_all([apt1, apt5])
    db.flush()

    # Token 1: COMPLETED (Patient 1)
    t1 = Token(
        id=str(uuid.uuid4()),
        token_sequence_id=token_sequence.id,
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[0].id,
        appointment_id=apt1.id,
        token_number=1,
        display_token="CRD-001",
        source="WALK_IN",
        is_arrived=True,
        status="COMPLETED",
        is_priority=False,
        checked_in_at=now_utc - timedelta(hours=2),
        called_at=now_utc - timedelta(hours=1, minutes=45),
        consultation_start_at=now_utc - timedelta(hours=1, minutes=44),
        consultation_end_at=now_utc - timedelta(hours=1, minutes=25),
        estimated_wait_minutes=0,
    )
    # Token 2: IN_CONSULTATION (Patient 2)
    t2 = Token(
        id=str(uuid.uuid4()),
        token_sequence_id=token_sequence.id,
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[1].id,
        appointment_id=None,
        token_number=2,
        display_token="CRD-002",
        source="WALK_IN",
        is_arrived=True,
        status="IN_CONSULTATION",
        is_priority=False,
        checked_in_at=now_utc - timedelta(hours=1),
        called_at=now_utc - timedelta(minutes=15),
        consultation_start_at=now_utc - timedelta(minutes=14),
        estimated_wait_minutes=0,
    )
    # Token 3: WAITING (Patient 3)
    t3 = Token(
        id=str(uuid.uuid4()),
        token_sequence_id=token_sequence.id,
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[2].id,
        appointment_id=None,
        token_number=3,
        display_token="CRD-003",
        source="WALK_IN",
        is_arrived=True,
        status="WAITING",
        is_priority=False,
        checked_in_at=now_utc - timedelta(minutes=30),
        estimated_wait_minutes=15,
    )
    # Token 4: WAITING with EMERGENCY PRIORITY (Patient 9 - Senior citizen)
    t4 = Token(
        id=str(uuid.uuid4()),
        token_sequence_id=token_sequence.id,
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[8].id,
        appointment_id=None,
        token_number=4,
        display_token="CRD-004",
        source="EMERGENCY",
        is_arrived=True,
        status="WAITING",
        is_priority=True,
        priority_reason="Senior citizen (71 yrs) experiencing acute breathlessness",
        priority_set_by=rec1_user.id,
        checked_in_at=now_utc - timedelta(minutes=10),
        estimated_wait_minutes=5,
    )
    # Token 5: RESERVED (Patient 5 - Online booking, NOT yet checked in)
    t5 = Token(
        id=str(uuid.uuid4()),
        token_sequence_id=token_sequence.id,
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[4].id,
        appointment_id=apt5.id,
        token_number=5,
        display_token="CRD-005",
        source="ONLINE",
        is_arrived=False,  # Not arrived until receptionist confirms desk arrival
        status="RESERVED",
        is_priority=False,
        estimated_wait_minutes=45,
    )
    db.add_all([t1, t2, t3, t4, t5])
    db.flush()

    # Log Queue Events for t1 and t2
    q_event1 = QueueEvent(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        token_id=t1.id,
        previous_status="CALLED",
        new_status="COMPLETED",
        triggered_by_user_id=crd_doctor.user_id,
        event_reason="Consultation concluded normally",
    )
    q_event2 = QueueEvent(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        token_id=t2.id,
        previous_status="CALLED",
        new_status="IN_CONSULTATION",
        triggered_by_user_id=crd_doctor.user_id,
        event_reason="Patient entered cabin",
    )
    db.add_all([q_event1, q_event2])

    # -------------------------------------------------------------------------
    # 8. EMR Records: Vitals, Consultation, Diagnoses, Prescription (For Token 1)
    # -------------------------------------------------------------------------
    # Vitals recorded by Nurse Sanghamitra Nayak
    vital_t1 = Vital(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        patient_id=patients_list[0].id,
        recorded_by_user_id=nurse1_user.id,
        systolic_bp=138,
        diastolic_bp=86,
        pulse_rate=78,
        respiratory_rate=18,
        temperature_f=98.4,
        spo2_percent=98,
        height_cm=172.0,
        weight_kg=74.5,
        bmi=25.2,
        recorded_at=now_utc - timedelta(hours=1, minutes=50),
    )
    db.add(vital_t1)
    db.flush()

    # Consultation finalized by Dr. Rajesh Kumar Mohapatra
    consultation_t1 = Consultation(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[0].id,
        token_id=t1.id,
        appointment_id=apt1.id,
        chief_complaint="Chest tightness and fatigue following 10 minutes of brisk walking for 2 weeks.",
        clinical_notes="S1 S2 heard normal. No murmurs. Bilateral vesicular breath sounds without rhonchi.",
        past_medical_history="Dyslipidemia diagnosed 2 years ago, on dietary management. Non-smoker.",
        investigations_ordered="12-Lead Resting ECG, Fasting Lipid Profile, Serum Creatinine.",
        advice_instructions="Maintain low-salt, low-fat diet. Daily 30 min morning walk. Avoid strenuous exertion.",
        follow_up_date=today + timedelta(days=14),
        is_finalized=True,
        finalized_at=now_utc - timedelta(hours=1, minutes=25),
    )
    db.add(consultation_t1)
    db.flush()

    # Link vital to consultation
    vital_t1.consultation_id = consultation_t1.id

    # Diagnosis: ICD-10 I20.9 (Angina pectoris, unspecified)
    diag_t1 = Diagnosis(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        consultation_id=consultation_t1.id,
        patient_id=patients_list[0].id,
        icd10_code="I20.9",
        diagnosis_name="Angina pectoris, unspecified (Provisional)",
        is_provisional=True,
        notes="Clinical suspicion of stable exertional angina. Awaiting ECG review.",
    )
    db.add(diag_t1)

    # Prescription: Digital HMAC signature and QR verification code
    rx_no = "RX-202611-00001"
    rx_signature_payload = f"{clinic.id}:{consultation_t1.id}:{crd_doctor.id}:{rx_no}"
    rx_signature = hmac.new(settings.SECRET_KEY.encode(), rx_signature_payload.encode(), hashlib.sha256).hexdigest()
    rx_qr_code = f"CF-VERIFY-RX:{rx_no}:{rx_signature[:16]}"

    prescription_t1 = Prescription(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        consultation_id=consultation_t1.id,
        doctor_id=crd_doctor.id,
        patient_id=patients_list[0].id,
        rx_number=rx_no,
        digital_signature_hash=rx_signature,
        qr_verification_code=rx_qr_code,
        pdf_storage_path=f"/storage/rx/{clinic.id}/{rx_no}.pdf",
        is_finalized=True,
    )
    db.add(prescription_t1)
    db.flush()

    rx_items_data = [
        ("Tab. Sorbitrate", "TABLET", "5 mg", "SOS (Sublingual)", "WITH_MEAL", 14, 10, "Take sublingually when chest pain occurs"),
        ("Tab. Atorvastatin", "TABLET", "20 mg", "0-0-1", "AFTER_MEAL", 14, 14, "Take after dinner at bedtime"),
        ("Tab. Metoprolol ER", "TABLET", "25 mg", "1-0-0", "AFTER_MEAL", 14, 14, "Take once daily after morning breakfast"),
    ]
    for drug, form, strength, freq, timing, days, qty, instr in rx_items_data:
        item = PrescriptionItem(
            id=str(uuid.uuid4()),
            prescription_id=prescription_t1.id,
            drug_name=drug,
            form=form,
            strength=strength,
            frequency=freq,
            timing=timing,
            duration_days=days,
            total_quantity=qty,
            instructions=instr,
        )
        db.add(item)

    # -------------------------------------------------------------------------
    # 9. Payment Receipt
    # -------------------------------------------------------------------------
    payment_t1 = Payment(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        patient_id=patients_list[0].id,
        appointment_id=apt1.id,
        token_id=t1.id,
        receipt_number="RCP-202611-00001",
        amount=700.00,
        payment_method="UPI",
        status="COMPLETED",
        transaction_reference="UPI/20261119/918237192",
        collected_by_user_id=rec1_user.id,
        notes="Cardiology OPD consultation fee collected at front desk",
    )
    db.add(payment_t1)

    # -------------------------------------------------------------------------
    # 10. Audit Logs & System Notifications
    # -------------------------------------------------------------------------
    audit1 = AuditLog(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        user_id=rec1_user.id,
        user_role="RECEPTIONIST",
        client_ip="192.168.1.50",
        user_agent="ClinicFlow-ReceptionDesk/1.0",
        action="TOKEN_ISSUED",
        resource_type="Token",
        resource_id=t1.id,
        details_json='{"token_number": 1, "doctor_reg": "MCI-14201", "source": "WALK_IN"}',
    )
    audit2 = AuditLog(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        user_id=crd_doctor.user_id,
        user_role="DOCTOR",
        client_ip="192.168.1.101",
        user_agent="ClinicFlow-DoctorCabin/1.0",
        action="CONSULTATION_FINALIZED",
        resource_type="Consultation",
        resource_id=consultation_t1.id,
        details_json='{"is_finalized": true, "rx_number": "RX-202611-00001"}',
    )
    db.add_all([audit1, audit2])

    notif = Notification(
        id=str(uuid.uuid4()),
        clinic_id=clinic.id,
        patient_id=patients_list[0].id,
        channel="WHATSAPP",
        notification_type="TOKEN_ISSUED",
        recipient=patients_list[0].phone,
        message_body="Welcome to Kalinga Multi-Specialty Health Centre. Your token CRD-001 has been issued for Dr. Rajesh Kumar Mohapatra. Live status: https://kalingaclinic.example.com/track/CRD-001",
        status="DELIVERED",
        sent_at=now_utc - timedelta(hours=2),
    )
    db.add(notif)

    db.commit()
    print("[SEED] Successfully populated database with all 24 entities!")
    print(f"       Clinic: {clinic.name}")
    print(f"       Doctors: {len(doctors_seed_data)} (Cabins 101-112)")
    print(f"       Specialties: {len(specialties_data)}")
    print(f"       Synthetic Patients: {len(patients_list)}")
    print(f"       Sample Tokens for Dr. Mohapatra: 5 (WAITING, CALLED, IN_CONSULTATION, COMPLETED, RESERVED)")


if __name__ == "__main__":
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
