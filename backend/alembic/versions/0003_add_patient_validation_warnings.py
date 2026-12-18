"""Add validation_warnings column to patient_emergency_profiles.

Revision ID: 0003_patient_validation_warnings
Revises: 0002_stage3_patient_profiles
Create Date: 2026-12-18 14:07:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_patient_validation_warnings"
down_revision: Union[str, None] = "0002_stage3_patient_profiles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "patient_emergency_profiles",
        sa.Column("validation_warnings", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("patient_emergency_profiles", "validation_warnings")
