"""004_appointment_enhancements_and_partial_slot_index

Revision ID: 004_appointment_enhancements_and_partial_slot_index
Revises: 003_patient_corrections_and_status
Create Date: 2026-11-19 22:45:00.000000

Adds cancellation_reason, rescheduled_from_id, checked_in_at to appointments,
drops unconditional uq_appointment_doctor_slot constraint, and adds partial
unique index uq_appointment_active_slot (status != 'CANCELLED').
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '004_appointment_enhancements_and_partial_slot_index'
down_revision: Union[str, None] = '003_patient_corrections_and_status'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Batch alter appointments table
    with op.batch_alter_table('appointments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cancellation_reason', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('rescheduled_from_id', sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column('checked_in_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key('fk_appointments_rescheduled_from', 'appointments', ['rescheduled_from_id'], ['id'], ondelete='SET NULL')
        try:
            batch_op.drop_constraint('uq_appointment_doctor_slot', type_='unique')
        except Exception:
            pass

    # 2. Create partial unique index where status != 'CANCELLED'
    op.create_index(
        'uq_appointment_active_slot',
        'appointments',
        ['doctor_id', 'appointment_date', 'slot_start_time'],
        unique=True,
        postgresql_where=sa.text("status != 'CANCELLED'"),
        sqlite_where=sa.text("status != 'CANCELLED'")
    )


def downgrade() -> None:
    op.drop_index('uq_appointment_active_slot', table_name='appointments')
    with op.batch_alter_table('appointments', schema=None) as batch_op:
        batch_op.create_unique_constraint('uq_appointment_doctor_slot', ['doctor_id', 'appointment_date', 'slot_start_time'])
        batch_op.drop_constraint('fk_appointments_rescheduled_from', type_='foreignkey')
        batch_op.drop_column('checked_in_at')
        batch_op.drop_column('rescheduled_from_id')
        batch_op.drop_column('cancellation_reason')

