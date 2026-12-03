"""
Database Model & Repository Tests
"""

from app.database.session import SessionLocal
from app.models.clinic import Clinic
from app.models.user import User, UserRole
from app.repositories.base import BaseRepository


def test_clinic_and_user_creation():
    db = SessionLocal()
    try:
        clinic_repo = BaseRepository(Clinic)
        user_repo = BaseRepository(User)

        # Create Clinic
        clinic = Clinic(
            name="Kalinga Health Centre",
            registration_number="REG-TEST-001",
            phone="06742391000",
            email="admin@kalingahealth.org",
            address="Unit 4, Capital Hospital Road",
            city="Bhubaneswar",
            state="Odisha",
            pincode="751001",
        )
        saved_clinic = clinic_repo.create(db, clinic)
        assert saved_clinic.id is not None
        assert saved_clinic.name == "Kalinga Health Centre"

        # Create User
        user = User(
            clinic_id=saved_clinic.id,
            email="doctor.mohapatra@kalingahealth.org",
            phone="9876543210",
            hashed_password="hashed_placeholder_pw",
            full_name="Dr. Subhashree Mohapatra",
            role=UserRole.DOCTOR.value,
        )
        saved_user = user_repo.create(db, user)
        assert saved_user.id is not None
        assert saved_user.role == UserRole.DOCTOR.value
        assert saved_user.clinic_id == saved_clinic.id

        # Clean up
        user_repo.delete(db, saved_user.id)
        clinic_repo.delete(db, saved_clinic.id)
    finally:
        db.close()

