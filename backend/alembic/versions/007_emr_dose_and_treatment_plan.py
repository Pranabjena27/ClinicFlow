"""007_emr_dose_and_treatment_plan

Revision ID: 007_emr_dose_and_treatment_plan
Revises: 006_consultation_addenda
Create Date: 2026-12-01 15:12:00.000000

Adds treatment_plan to consultations and dose to prescription_items for complete
clinical documentation and prescription clarity.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '007_emr_dose_and_treatment_plan'
down_revision: Union[str, None] = '006_consultation_addenda'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('consultations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('treatment_plan', sa.Text(), nullable=True))

    with op.batch_alter_table('prescription_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('dose', sa.String(length=50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('prescription_items', schema=None) as batch_op:
        batch_op.drop_column('dose')

    with op.batch_alter_table('consultations', schema=None) as batch_op:
        batch_op.drop_column('treatment_plan')
