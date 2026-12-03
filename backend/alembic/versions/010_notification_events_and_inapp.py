"""010_notification_events_and_inapp

Revision ID: 010_notification_events_and_inapp
Revises: 009_owner_clinic_settings_enhancements
Create Date: 2026-12-01 20:50:00.000000

Adds title, provider_name, reference_type, reference_id, target_role, is_read,
and read_at columns to notifications for in-app alerts and delivery-status tracking.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '010_notification_events_and_inapp'
down_revision: Union[str, None] = '009_owner_clinic_settings_enhancements'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('notifications') as batch_op:
        batch_op.add_column(
            sa.Column('title', sa.String(length=200), nullable=False, server_default='ClinicFlow Notification')
        )
        batch_op.add_column(sa.Column('provider_name', sa.String(length=60), nullable=True))
        batch_op.add_column(sa.Column('reference_type', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('reference_id', sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column('target_role', sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column('is_read', sa.Boolean(), nullable=False, server_default=sa.text('0')))
        batch_op.add_column(sa.Column('read_at', sa.DateTime(timezone=True), nullable=True))

    op.create_index('idx_notifications_type', 'notifications', ['notification_type'])
    op.create_index('idx_notifications_reference_id', 'notifications', ['reference_id'])
    op.create_index('idx_notifications_is_read', 'notifications', ['is_read'])


def downgrade() -> None:
    op.drop_index('idx_notifications_is_read', table_name='notifications')
    op.drop_index('idx_notifications_reference_id', table_name='notifications')
    op.drop_index('idx_notifications_type', table_name='notifications')

    with op.batch_alter_table('notifications') as batch_op:
        batch_op.drop_column('read_at')
        batch_op.drop_column('is_read')
        batch_op.drop_column('target_role')
        batch_op.drop_column('reference_id')
        batch_op.drop_column('reference_type')
        batch_op.drop_column('provider_name')
        batch_op.drop_column('title')
