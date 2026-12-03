"""
Database models export package for ClinicFlow.
Exports all 24 core domain entities and declarative Base.
"""

from app.database.base import Base
from app.models.clinic import Clinic, ClinicSetting
from app.models.auth import Role, Permission, User, UserRole, RefreshToken
from app.models.doctor import Specialty, Doctor, DoctorSpecialty, DoctorSchedule, DoctorLeave
from app.models.patient import Patient, ConsentRecord, PatientCorrection
from app.models.appointment import Appointment
from app.models.queue import TokenSequence, Token, QueueEvent
from app.models.emr import Consultation, Vital, Diagnosis, Prescription, PrescriptionItem
from app.models.billing import Payment
from app.models.notification import Notification
from app.models.audit import AuditLog
from app.models.tv_display import TVDisplay

__all__ = [
    "Base",
    # 1. clinics & 24. clinic_settings
    "Clinic",
    "ClinicSetting",
    "TVDisplay",
    # 2. users, 3. roles, 4. permissions, 5. user_roles
    "User",
    "Role",
    "Permission",
    "UserRole",
    "RefreshToken",
    # 6. patients & 23. consent_records
    "Patient",
    "ConsentRecord",
    "PatientCorrection",
    # 7. specialties, 8. doctors, 9. doctor_specialties, 10. doctor_schedules, doctor_leaves
    "Specialty",
    "Doctor",
    "DoctorSpecialty",
    "DoctorSchedule",
    "DoctorLeave",
    # 11. appointments
    "Appointment",
    # 12. token_sequences, 13. tokens, 14. queue_events
    "TokenSequence",
    "Token",
    "QueueEvent",
    # 15. consultations, 16. vitals, 17. diagnoses, 18. prescriptions, 19. prescription_items
    "Consultation",
    "Vital",
    "Diagnosis",
    "Prescription",
    "PrescriptionItem",
    # 20. payments
    "Payment",
    # 21. notifications
    "Notification",
    # 22. audit_logs
    "AuditLog",
]
