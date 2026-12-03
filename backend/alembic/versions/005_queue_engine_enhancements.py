"""005_queue_engine_enhancements

Revision ID: 005_queue_engine_enhancements
Revises: 004_appointment_enhancements_and_partial_slot_index
Create Date: 2026-11-20 19:45:00.000000

Adds is_paused, paused_reason, paused_at to token_sequences.
Adds call_count, skipped_at, returned_at, skip_reason to tokens.
Adds skipped_patient_return_policy to clinic_settings.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '005_queue_engine_enhancements'
down_revision: Union[str, None] = '004_appointment_enhancements_and_partial_slot_index'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. token_sequences
    with op.batch_alter_table('token_sequences', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_paused', sa.Boolean(), nullable=False, server_default=sa.text('0')))
        batch_op.add_column(sa.Column('paused_reason', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('paused_at', sa.DateTime(timezone=True), nullable=True))

    # 2. tokens
    with op.batch_alter_table('tokens', schema=None) as batch_op:
        batch_op.add_column(sa.Column('call_count', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('skipped_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('returned_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('skip_reason', sa.String(length=255), nullable=True))

    # 3. clinic_settings
    with op.batch_alter_table('clinic_settings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('skipped_patient_return_policy', sa.String(length=50), nullable=False, server_default='NEXT_IN_LINE'))


def downgrade() -> None:
    with op.batch_alter_table('clinic_settings', schema=None) as batch_op:
        batch_op.drop_column('skipped_patient_return_policy')

    with op.batch_alter_table('tokens', schema=None) as batch_op:
        batch_op.drop_column('skip_reason')
        batch_op.drop_column('returned_at')
        batch_op.drop_column('skipped_at')
        batch_op.drop_column('call_count')

    with op.batch_alter_table('token_sequences', schema=None) as batch_op:
        batch_op.drop_column('paused_at')
        batch_op.drop_column('paused_reason')
        batch_op.drop_column('is_paused')

