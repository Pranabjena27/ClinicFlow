"""006_consultation_addenda

Revision ID: 006_consultation_addenda
Revises: 005_queue_engine_enhancements
Create Date: 2026-11-20 22:00:00.000000

Adds addendum_notes to consultations for immutable post-finalization amendments.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '006_consultation_addenda'
down_revision: Union[str, None] = '005_queue_engine_enhancements'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('consultations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('addendum_notes', sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('consultations', schema=None) as batch_op:
        batch_op.drop_column('addendum_notes')

