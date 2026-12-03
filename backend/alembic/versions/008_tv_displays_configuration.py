"""008_tv_displays_configuration

Revision ID: 008_tv_displays_configuration
Revises: 007_emr_dose_and_treatment_plan
Create Date: 2026-12-01 19:00:00.000000

Adds tv_displays table for multi-TV doctor filtering, layout modes
(SINGLE_DOCTOR, TWO_DOCTORS, MULTI_COLUMN), and clinic announcements.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '008_tv_displays_configuration'
down_revision: Union[str, None] = '007_emr_dose_and_treatment_plan'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'tv_displays',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('clinic_id', sa.String(length=36), nullable=False),
        sa.Column('screen_code', sa.String(length=50), nullable=False),
        sa.Column('display_name', sa.String(length=120), nullable=False),
        sa.Column('layout_mode', sa.String(length=30), nullable=False, server_default='MULTI_COLUMN'),
        sa.Column('visible_doctor_ids_json', sa.Text(), nullable=True),
        sa.Column('announcement_text', sa.Text(), nullable=True),
        sa.Column('announcement_enabled', sa.Boolean(), nullable=False, server_default=sa.text('0')),
        sa.Column('show_masked_patient_name', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('1')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['clinic_id'], ['clinics.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('clinic_id', 'screen_code', name='uq_tv_display_clinic_screen_code'),
    )
    op.create_index('idx_tv_displays_clinic_id', 'tv_displays', ['clinic_id'])
    op.create_index('idx_tv_displays_screen_code', 'tv_displays', ['screen_code'])


def downgrade() -> None:
    op.drop_index('idx_tv_displays_screen_code', table_name='tv_displays')
    op.drop_index('idx_tv_displays_clinic_id', table_name='tv_displays')
    op.drop_table('tv_displays')
