"""009_owner_clinic_settings_enhancements

Revision ID: 009_owner_clinic_settings_enhancements
Revises: 008_tv_displays_configuration
Create Date: 2026-12-01 19:30:00.000000

Adds clinic timings fields to clinics and appointment limits, language defaults,
waiting room preferences, and notification preference columns to clinic_settings.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '009_owner_clinic_settings_enhancements'
down_revision: Union[str, None] = '008_tv_displays_configuration'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('clinics') as batch_op:
        batch_op.add_column(sa.Column('opening_time', sa.String(length=10), nullable=False, server_default='08:30'))
        batch_op.add_column(sa.Column('closing_time', sa.String(length=10), nullable=False, server_default='20:30'))
        batch_op.add_column(
            sa.Column(
                'working_days_json',
                sa.Text(),
                nullable=False,
                server_default='["MON","TUE","WED","THU","FRI","SAT"]',
            )
        )

    with op.batch_alter_table('clinic_settings') as batch_op:
        batch_op.add_column(sa.Column('max_advance_booking_days', sa.Integer(), nullable=False, server_default='14'))
        batch_op.add_column(sa.Column('default_online_slots_per_shift', sa.Integer(), nullable=False, server_default='12'))
        batch_op.add_column(sa.Column('default_walkin_slots_per_shift', sa.Integer(), nullable=False, server_default='20'))
        batch_op.add_column(
            sa.Column('allow_same_day_online_booking', sa.Boolean(), nullable=False, server_default=sa.text('1'))
        )
        batch_op.add_column(
            sa.Column('max_appointments_per_patient_per_day', sa.Integer(), nullable=False, server_default='2')
        )
        batch_op.add_column(sa.Column('default_language', sa.String(length=10), nullable=False, server_default='en'))
        batch_op.add_column(
            sa.Column('supported_languages', sa.String(length=50), nullable=False, server_default='en,hi,or')
        )
        batch_op.add_column(
            sa.Column('waiting_room_refresh_seconds', sa.Integer(), nullable=False, server_default='15')
        )
        batch_op.add_column(
            sa.Column('waiting_room_show_next_count', sa.Integer(), nullable=False, server_default='3')
        )
        batch_op.add_column(
            sa.Column('waiting_room_mask_patient_names', sa.Boolean(), nullable=False, server_default=sa.text('1'))
        )
        batch_op.add_column(sa.Column('notify_sms_enabled', sa.Boolean(), nullable=False, server_default=sa.text('1')))
        batch_op.add_column(
            sa.Column('notify_whatsapp_enabled', sa.Boolean(), nullable=False, server_default=sa.text('0'))
        )
        batch_op.add_column(sa.Column('notify_email_enabled', sa.Boolean(), nullable=False, server_default=sa.text('1')))
        batch_op.add_column(
            sa.Column('notify_on_appointment_confirm', sa.Boolean(), nullable=False, server_default=sa.text('1'))
        )
        batch_op.add_column(
            sa.Column('notify_on_token_issued', sa.Boolean(), nullable=False, server_default=sa.text('1'))
        )
        batch_op.add_column(
            sa.Column('notify_near_turn_threshold', sa.Integer(), nullable=False, server_default='3')
        )


def downgrade() -> None:
    with op.batch_alter_table('clinic_settings') as batch_op:
        batch_op.drop_column('notify_near_turn_threshold')
        batch_op.drop_column('notify_on_token_issued')
        batch_op.drop_column('notify_on_appointment_confirm')
        batch_op.drop_column('notify_email_enabled')
        batch_op.drop_column('notify_whatsapp_enabled')
        batch_op.drop_column('notify_sms_enabled')
        batch_op.drop_column('waiting_room_mask_patient_names')
        batch_op.drop_column('waiting_room_show_next_count')
        batch_op.drop_column('waiting_room_refresh_seconds')
        batch_op.drop_column('supported_languages')
        batch_op.drop_column('default_language')
        batch_op.drop_column('max_appointments_per_patient_per_day')
        batch_op.drop_column('allow_same_day_online_booking')
        batch_op.drop_column('default_walkin_slots_per_shift')
        batch_op.drop_column('default_online_slots_per_shift')
        batch_op.drop_column('max_advance_booking_days')

    with op.batch_alter_table('clinics') as batch_op:
        batch_op.drop_column('working_days_json')
        batch_op.drop_column('closing_time')
        batch_op.drop_column('opening_time')
