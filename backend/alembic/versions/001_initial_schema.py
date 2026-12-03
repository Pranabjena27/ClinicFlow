"""001_initial_schema

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-11-19 20:00:00.000000

Complete initial schema for ClinicFlow (all 24 core domain tables).
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. clinics
    op.create_table(
        'clinics',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('registration_number', sa.String(length=100), nullable=False),
        sa.Column('phone', sa.String(length=20), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('address', sa.Text(), nullable=False),
        sa.Column('city', sa.String(length=100), nullable=False),
        sa.Column('state', sa.String(length=100), nullable=False),
        sa.Column('pincode', sa.String(length=20), nullable=False),
        sa.Column('timezone', sa.String(length=50), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('registration_number')
    )
    op.create_index('idx_clinics_reg_no', 'clinics', ['registration_number'], unique=True)

    # 2. clinic_settings
    op.create_table(
        'clinic_settings',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('daily_walkin_cutoff_time', sa.String(length=10), nullable=True),
        sa.Column('online_appointment_grace_minutes', sa.Integer(), nullable=False),
        sa.Column('default_queue_ordering_policy', sa.String(length=50), nullable=False),
        sa.Column('enable_audio_chime', sa.Boolean(), nullable=False),
        sa.Column('audio_languages', sa.String(length=50), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('clinic_id')
    )
    op.create_index('idx_clinic_settings_clinic_id', 'clinic_settings', ['clinic_id'])

    # 3. roles
    op.create_table(
        'roles',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=50), nullable=False),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )
    op.create_index('idx_roles_name', 'roles', ['name'], unique=True)

    # 4. permissions
    op.create_table(
        'permissions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('code', sa.String(length=100), nullable=False),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('module', sa.String(length=50), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code')
    )
    op.create_index('idx_permissions_code', 'permissions', ['code'], unique=True)

    # 5. users
    op.create_table(
        'users',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('phone', sa.String(length=20), nullable=False),
        sa.Column('hashed_password', sa.String(length=255), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=50), nullable=False, server_default='PATIENT'),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
        sa.UniqueConstraint('phone')
    )
    op.create_index('idx_users_clinic_id', 'users', ['clinic_id'])
    op.create_index('idx_users_phone', 'users', ['phone'], unique=True)
    op.create_index('idx_users_email', 'users', ['email'], unique=True)

    # 6. user_roles
    op.create_table(
        'user_roles',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('role_id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'role_id', 'clinic_id', name='uq_user_role_clinic')
    )
    op.create_index('idx_user_roles_user_id', 'user_roles', ['user_id'])
    op.create_index('idx_user_roles_role_id', 'user_roles', ['role_id'])

    # 7. specialties
    op.create_table(
        'specialties',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('code', sa.String(length=20), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('clinic_id', 'code', name='uq_specialty_clinic_code')
    )
    op.create_index('idx_specialties_clinic_code', 'specialties', ['clinic_id', 'code'])

    # 8. doctors
    op.create_table(
        'doctors',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('medical_reg_no', sa.String(length=100), nullable=False),
        sa.Column('qualification', sa.String(length=255), nullable=False),
        sa.Column('room_number', sa.String(length=50), nullable=False),
        sa.Column('consultation_fee', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('avg_consult_minutes', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('clinic_id', 'medical_reg_no', name='uq_doctor_clinic_reg_no'),
        sa.UniqueConstraint('user_id')
    )
    op.create_index('idx_doctors_clinic_id', 'doctors', ['clinic_id'])
    op.create_index('idx_doctors_user_id', 'doctors', ['user_id'])

    # 9. doctor_specialties
    op.create_table(
        'doctor_specialties',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('specialty_id', sa.String(length=36), nullable=False),
        sa.Column('is_primary', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['specialty_id'], ['specialties.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('doctor_id', 'specialty_id', name='uq_doctor_specialty')
    )
    op.create_index('idx_doctor_specialties_doc', 'doctor_specialties', ['doctor_id'])
    op.create_index('idx_doctor_specialties_spec', 'doctor_specialties', ['specialty_id'])

    # 10. doctor_schedules
    op.create_table(
        'doctor_schedules',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('day_of_week', sa.SmallInteger(), nullable=False),
        sa.Column('shift_name', sa.String(length=50), nullable=False),
        sa.Column('start_time', sa.String(length=8), nullable=False),
        sa.Column('end_time', sa.String(length=8), nullable=False),
        sa.Column('slot_duration_mins', sa.Integer(), nullable=False),
        sa.Column('max_online_slots', sa.Integer(), nullable=False),
        sa.Column('max_walkin_slots', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_doctor_schedules_lookup', 'doctor_schedules', ['doctor_id', 'day_of_week'])

    # 11. patients
    op.create_table(
        'patients',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('uhid', sa.String(length=50), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('gender', sa.String(length=20), nullable=False),
        sa.Column('date_of_birth', sa.Date(), nullable=True),
        sa.Column('age_years', sa.Integer(), nullable=True),
        sa.Column('phone', sa.String(length=20), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('emergency_contact_name', sa.String(length=100), nullable=True),
        sa.Column('emergency_contact_phone', sa.String(length=20), nullable=True),
        sa.Column('blood_group', sa.String(length=10), nullable=True),
        sa.Column('known_allergies', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('clinic_id', 'uhid', name='uq_patient_clinic_uhid')
    )
    op.create_index('idx_patients_clinic_uhid', 'patients', ['clinic_id', 'uhid'])
    op.create_index('idx_patients_phone', 'patients', ['phone'])
    op.create_index('idx_patients_full_name', 'patients', ['full_name'])

    # 12. consent_records
    op.create_table(
        'consent_records',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('consent_type', sa.String(length=50), nullable=False),
        sa.Column('is_granted', sa.Boolean(), nullable=False),
        sa.Column('granted_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('signature_hash', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_consent_patient_id', 'consent_records', ['patient_id'])

    # 13. appointments
    op.create_table(
        'appointments',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('appointment_date', sa.Date(), nullable=False),
        sa.Column('slot_start_time', sa.String(length=8), nullable=False),
        sa.Column('slot_end_time', sa.String(length=8), nullable=False),
        sa.Column('source', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('doctor_id', 'appointment_date', 'slot_start_time', name='uq_appointment_doctor_slot')
    )
    op.create_index('idx_appointments_lookup', 'appointments', ['doctor_id', 'appointment_date', 'status'])
    op.create_index('idx_appointments_patient_id', 'appointments', ['patient_id'])

    # 14. token_sequences
    op.create_table(
        'token_sequences',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('sequence_date', sa.Date(), nullable=False),
        sa.Column('current_serving_token', sa.Integer(), nullable=True),
        sa.Column('last_assigned_token', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('doctor_id', 'sequence_date', name='uq_token_sequence_doctor_date')
    )
    op.create_index('idx_token_sequences_lookup', 'token_sequences', ['clinic_id', 'doctor_id', 'sequence_date'])

    # 15. tokens
    op.create_table(
        'tokens',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('token_sequence_id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('appointment_id', sa.String(length=36), nullable=True),
        sa.Column('token_number', sa.Integer(), nullable=False),
        sa.Column('display_token', sa.String(length=50), nullable=False),
        sa.Column('source', sa.String(length=50), nullable=False),
        sa.Column('is_arrived', sa.Boolean(), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('is_priority', sa.Boolean(), nullable=False),
        sa.Column('priority_reason', sa.String(length=255), nullable=True),
        sa.Column('priority_set_by', sa.String(length=36), nullable=True),
        sa.Column('checked_in_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('called_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('consultation_start_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('consultation_end_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('estimated_wait_minutes', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['appointment_id'], ['appointments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['priority_set_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['token_sequence_id'], ['token_sequences.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_sequence_id', 'token_number', name='uq_token_sequence_number')
    )
    op.create_index('idx_tokens_sequence_lookup', 'tokens', ['token_sequence_id', 'token_number'])
    op.create_index('idx_tokens_doctor_status', 'tokens', ['doctor_id', 'status'])
    op.create_index('idx_tokens_patient_id', 'tokens', ['patient_id'])

    # 16. queue_events
    op.create_table(
        'queue_events',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('token_id', sa.String(length=36), nullable=False),
        sa.Column('previous_status', sa.String(length=50), nullable=True),
        sa.Column('new_status', sa.String(length=50), nullable=False),
        sa.Column('triggered_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('event_reason', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['token_id'], ['tokens.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['triggered_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_queue_events_token_id', 'queue_events', ['token_id'])

    # 17. consultations
    op.create_table(
        'consultations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('token_id', sa.String(length=36), nullable=True),
        sa.Column('appointment_id', sa.String(length=36), nullable=True),
        sa.Column('chief_complaint', sa.Text(), nullable=False),
        sa.Column('clinical_notes', sa.Text(), nullable=True),
        sa.Column('past_medical_history', sa.Text(), nullable=True),
        sa.Column('investigations_ordered', sa.Text(), nullable=True),
        sa.Column('advice_instructions', sa.Text(), nullable=True),
        sa.Column('follow_up_date', sa.Date(), nullable=True),
        sa.Column('is_finalized', sa.Boolean(), nullable=False),
        sa.Column('finalized_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['appointment_id'], ['appointments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['token_id'], ['tokens.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_consultations_patient', 'consultations', ['patient_id'])
    op.create_index('idx_consultations_doctor', 'consultations', ['doctor_id'])

    # 18. vitals
    op.create_table(
        'vitals',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('consultation_id', sa.String(length=36), nullable=True),
        sa.Column('recorded_by_user_id', sa.String(length=36), nullable=False),
        sa.Column('systolic_bp', sa.Integer(), nullable=True),
        sa.Column('diastolic_bp', sa.Integer(), nullable=True),
        sa.Column('pulse_rate', sa.Integer(), nullable=True),
        sa.Column('respiratory_rate', sa.Integer(), nullable=True),
        sa.Column('temperature_f', sa.Numeric(precision=4, scale=1), nullable=True),
        sa.Column('spo2_percent', sa.Integer(), nullable=True),
        sa.Column('height_cm', sa.Numeric(precision=5, scale=1), nullable=True),
        sa.Column('weight_kg', sa.Numeric(precision=5, scale=1), nullable=True),
        sa.Column('bmi', sa.Numeric(precision=4, scale=1), nullable=True),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['consultation_id'], ['consultations.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recorded_by_user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_vitals_patient_id', 'vitals', ['patient_id'])

    # 19. diagnoses
    op.create_table(
        'diagnoses',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('consultation_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('icd10_code', sa.String(length=20), nullable=True),
        sa.Column('diagnosis_name', sa.String(length=255), nullable=False),
        sa.Column('is_provisional', sa.Boolean(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['consultation_id'], ['consultations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_diagnoses_consultation', 'diagnoses', ['consultation_id'])
    op.create_index('idx_diagnoses_patient', 'diagnoses', ['patient_id'])

    # 20. prescriptions
    op.create_table(
        'prescriptions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('consultation_id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('rx_number', sa.String(length=50), nullable=False),
        sa.Column('digital_signature_hash', sa.String(length=255), nullable=False),
        sa.Column('qr_verification_code', sa.String(length=255), nullable=False),
        sa.Column('pdf_storage_path', sa.String(length=500), nullable=True),
        sa.Column('is_finalized', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['consultation_id'], ['consultations.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('consultation_id'),
        sa.UniqueConstraint('rx_number')
    )
    op.create_index('idx_prescriptions_rx_number', 'prescriptions', ['rx_number'], unique=True)
    op.create_index('idx_prescriptions_patient_id', 'prescriptions', ['patient_id'])

    # 21. prescription_items
    op.create_table(
        'prescription_items',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('prescription_id', sa.String(length=36), nullable=False),
        sa.Column('drug_name', sa.String(length=255), nullable=False),
        sa.Column('form', sa.String(length=50), nullable=False),
        sa.Column('strength', sa.String(length=50), nullable=False),
        sa.Column('frequency', sa.String(length=50), nullable=False),
        sa.Column('timing', sa.String(length=50), nullable=False),
        sa.Column('duration_days', sa.Integer(), nullable=False),
        sa.Column('total_quantity', sa.Integer(), nullable=True),
        sa.Column('instructions', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['prescription_id'], ['prescriptions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_prescription_items_rx_id', 'prescription_items', ['prescription_id'])

    # 22. payments
    op.create_table(
        'payments',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('appointment_id', sa.String(length=36), nullable=True),
        sa.Column('token_id', sa.String(length=36), nullable=True),
        sa.Column('receipt_number', sa.String(length=50), nullable=False),
        sa.Column('amount', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('payment_method', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('transaction_reference', sa.String(length=100), nullable=True),
        sa.Column('collected_by_user_id', sa.String(length=36), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['appointment_id'], ['appointments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['collected_by_user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['token_id'], ['tokens.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('receipt_number')
    )
    op.create_index('idx_payments_receipt_number', 'payments', ['receipt_number'], unique=True)
    op.create_index('idx_payments_patient_id', 'payments', ['patient_id'])

    # 23. notifications
    op.create_table(
        'notifications',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('patient_id', sa.String(length=36), nullable=True),
        sa.Column('channel', sa.String(length=50), nullable=False),
        sa.Column('notification_type', sa.String(length=50), nullable=False),
        sa.Column('recipient', sa.String(length=100), nullable=False),
        sa.Column('message_body', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('delivery_response', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_notifications_clinic_status', 'notifications', ['clinic_id', 'status'])

    # 24. audit_logs
    op.create_table(
        'audit_logs',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=True),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('user_role', sa.String(length=50), nullable=False),
        sa.Column('client_ip', sa.String(length=45), nullable=False),
        sa.Column('user_agent', sa.String(length=255), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('resource_type', sa.String(length=100), nullable=False),
        sa.Column('resource_id', sa.String(length=100), nullable=True),
        sa.Column('details_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_audit_logs_action', 'audit_logs', ['action'])
    op.create_index('idx_audit_logs_created_at', 'audit_logs', ['created_at'])


def downgrade() -> None:
    # 24. audit_logs
    op.drop_index('idx_audit_logs_created_at', table_name='audit_logs')
    op.drop_index('idx_audit_logs_action', table_name='audit_logs')
    op.drop_table('audit_logs')

    # 23. notifications
    op.drop_index('idx_notifications_clinic_status', table_name='notifications')
    op.drop_table('notifications')

    # 22. payments
    op.drop_index('idx_payments_patient_id', table_name='payments')
    op.drop_index('idx_payments_receipt_number', table_name='payments')
    op.drop_table('payments')

    # 21. prescription_items
    op.drop_index('idx_prescription_items_rx_id', table_name='prescription_items')
    op.drop_table('prescription_items')

    # 20. prescriptions
    op.drop_index('idx_prescriptions_patient_id', table_name='prescriptions')
    op.drop_index('idx_prescriptions_rx_number', table_name='prescriptions')
    op.drop_table('prescriptions')

    # 19. diagnoses
    op.drop_index('idx_diagnoses_patient', table_name='diagnoses')
    op.drop_index('idx_diagnoses_consultation', table_name='diagnoses')
    op.drop_table('diagnoses')

    # 18. vitals
    op.drop_index('idx_vitals_patient_id', table_name='vitals')
    op.drop_table('vitals')

    # 17. consultations
    op.drop_index('idx_consultations_doctor', table_name='consultations')
    op.drop_index('idx_consultations_patient', table_name='consultations')
    op.drop_table('consultations')

    # 16. queue_events
    op.drop_index('idx_queue_events_token_id', table_name='queue_events')
    op.drop_table('queue_events')

    # 15. tokens
    op.drop_index('idx_tokens_patient_id', table_name='tokens')
    op.drop_index('idx_tokens_doctor_status', table_name='tokens')
    op.drop_index('idx_tokens_sequence_lookup', table_name='tokens')
    op.drop_table('tokens')

    # 14. token_sequences
    op.drop_index('idx_token_sequences_lookup', table_name='token_sequences')
    op.drop_table('token_sequences')

    # 13. appointments
    op.drop_index('idx_appointments_patient_id', table_name='appointments')
    op.drop_index('idx_appointments_lookup', table_name='appointments')
    op.drop_table('appointments')

    # 12. consent_records
    op.drop_index('idx_consent_patient_id', table_name='consent_records')
    op.drop_table('consent_records')

    # 11. patients
    op.drop_index('idx_patients_full_name', table_name='patients')
    op.drop_index('idx_patients_phone', table_name='patients')
    op.drop_index('idx_patients_clinic_uhid', table_name='patients')
    op.drop_table('patients')

    # 10. doctor_schedules
    op.drop_index('idx_doctor_schedules_lookup', table_name='doctor_schedules')
    op.drop_table('doctor_schedules')

    # 9. doctor_specialties
    op.drop_index('idx_doctor_specialties_spec', table_name='doctor_specialties')
    op.drop_index('idx_doctor_specialties_doc', table_name='doctor_specialties')
    op.drop_table('doctor_specialties')

    # 8. doctors
    op.drop_index('idx_doctors_user_id', table_name='doctors')
    op.drop_index('idx_doctors_clinic_id', table_name='doctors')
    op.drop_table('doctors')

    # 7. specialties
    op.drop_index('idx_specialties_clinic_code', table_name='specialties')
    op.drop_table('specialties')

    # 6. user_roles
    op.drop_index('idx_user_roles_role_id', table_name='user_roles')
    op.drop_index('idx_user_roles_user_id', table_name='user_roles')
    op.drop_table('user_roles')

    # 5. users
    op.drop_index('idx_users_email', table_name='users')
    op.drop_index('idx_users_phone', table_name='users')
    op.drop_index('idx_users_clinic_id', table_name='users')
    op.drop_table('users')

    # 4. permissions
    op.drop_index('idx_permissions_code', table_name='permissions')
    op.drop_table('permissions')

    # 3. roles
    op.drop_index('idx_roles_name', table_name='roles')
    op.drop_table('roles')

    # 2. clinic_settings
    op.drop_index('idx_clinic_settings_clinic_id', table_name='clinic_settings')
    op.drop_table('clinic_settings')

    # 1. clinics
    op.drop_index('idx_clinics_reg_no', table_name='clinics')
    op.drop_table('clinics')
