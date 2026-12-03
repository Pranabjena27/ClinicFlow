"""002_doctor_leaves_and_queue_settings

Revision ID: 002_doctor_leaves_and_queue_settings
Revises: 001_initial_schema
Create Date: 2026-11-19 21:00:00.000000

Adds doctor_leaves table and doctor queue settings columns.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '002_doctor_leaves_and_queue_settings'
down_revision: Union[str, None] = '001_initial_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add queue setting columns to doctors table
    with op.batch_alter_table('doctors', schema=None) as batch_op:
        batch_op.add_column(sa.Column('daily_token_limit', sa.Integer(), nullable=False, server_default='50'))
        batch_op.add_column(sa.Column('auto_call_next', sa.Boolean(), nullable=False, server_default=sa.text('0')))
        batch_op.add_column(sa.Column('buffer_minutes', sa.Integer(), nullable=False, server_default='0'))

    # 2. Create doctor_leaves table
    op.create_table(
        'doctor_leaves',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('doctor_id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('reason', sa.String(length=255), nullable=False),
        sa.Column('leave_type', sa.String(length=50), nullable=False, server_default='ANNUAL'),
        sa.Column('is_approved', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_doctor_leaves_doctor_id', 'doctor_leaves', ['doctor_id'])
    op.create_index('idx_doctor_leaves_dates', 'doctor_leaves', ['start_date', 'end_date'])


def downgrade() -> None:
    op.drop_index('idx_doctor_leaves_dates', table_name='doctor_leaves')
    op.drop_index('idx_doctor_leaves_doctor_id', table_name='doctor_leaves')
    op.drop_table('doctor_leaves')

    with op.batch_alter_table('doctors', schema=None) as batch_op:
        batch_op.drop_column('buffer_minutes')
        batch_op.drop_column('auto_call_next')
        batch_op.drop_column('daily_token_limit')

