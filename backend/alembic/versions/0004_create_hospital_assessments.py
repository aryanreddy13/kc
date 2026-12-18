"""Create hospital_assessments table.

Revision ID: 0004_stage4_assessments
Revises: 0003_patient_validation_warnings
Create Date: 2026-12-18 14:15:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_stage4_assessments"
down_revision: Union[str, None] = "0003_patient_validation_warnings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hospital_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "patient_profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("patient_emergency_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("emergency_category", sa.String(length=48), nullable=False),
        sa.Column("weights_applied", sa.JSON(), nullable=False),
        sa.Column("eta_inputs", sa.JSON(), nullable=False),
        sa.Column("hospital_results", sa.JSON(), nullable=False),
        sa.Column("eligible_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ineligible_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unverified_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("complete_scores_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("incomplete_scores_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("disclaimer", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_hospital_assessments_patient_profile_id",
        "hospital_assessments",
        ["patient_profile_id"],
        unique=False,
    )
    op.create_index(
        "ix_hospital_assessments_emergency_category",
        "hospital_assessments",
        ["emergency_category"],
        unique=False,
    )
    op.create_index(
        "ix_hospital_assessments_created_at",
        "hospital_assessments",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_hospital_assessments_created_at", table_name="hospital_assessments")
    op.drop_index("ix_hospital_assessments_emergency_category", table_name="hospital_assessments")
    op.drop_index("ix_hospital_assessments_patient_profile_id", table_name="hospital_assessments")
    op.drop_table("hospital_assessments")
