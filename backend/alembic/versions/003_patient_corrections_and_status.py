"""003_patient_corrections_and_status

Revision ID: 003_patient_corrections_and_status
Revises: 002_doctor_leaves_and_queue_settings
Create Date: 2026-11-19 21:50:00.000000

Adds status column to patients and creates patient_corrections table.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '003_patient_corrections_and_status'
down_revision: Union[str, None] = '002_doctor_leaves_and_queue_settings'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add status column to patients table
    with op.batch_alter_table('patients', schema=None) as batch_op:
        batch_op.add_column(sa.Column('status', sa.String(length=20), nullable=False, server_default='ACTIVE'))

    # 2. Create patient_corrections table
    op.create_table(
        'patient_corrections',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('patient_id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('changed_by_user_id', sa.String(length=36), nullable=False),
        sa.Column('field_name', sa.String(length=50), nullable=False),
        sa.Column('old_value', sa.Text(), nullable=True),
        sa.Column('new_value', sa.Text(), nullable=True),
        sa.Column('reason', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['changed_by_user_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_patient_corrections_patient_id', 'patient_corrections', ['patient_id'])
    op.create_index('idx_patient_corrections_clinic_id', 'patient_corrections', ['clinic_id'])


def downgrade() -> None:
    op.drop_index('idx_patient_corrections_clinic_id', table_name='patient_corrections')
    op.drop_index('idx_patient_corrections_patient_id', table_name='patient_corrections')
    op.drop_table('patient_corrections')
    with op.batch_alter_table('patients', schema=None) as batch_op:
        batch_op.drop_column('status')

