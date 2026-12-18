"""Create hospital_rankings table.

Revision ID: 0005_stage5_rankings
Revises: 0004_stage4_assessments
Create Date: 2026-12-18 14:20:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_stage5_rankings"
down_revision: Union[str, None] = "0004_stage4_assessments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hospital_rankings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospital_assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "patient_profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("patient_emergency_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ranking_version", sa.String(length=64), nullable=False),
        sa.Column("ranking_rules", sa.JSON(), nullable=False),
        sa.Column("ordered_hospital_ids", sa.JSON(), nullable=False),
        sa.Column("recommended_hospital_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("ranked_eligible_complete", sa.JSON(), nullable=False),
        sa.Column("eligible_incomplete", sa.JSON(), nullable=False),
        sa.Column("unverified_hospitals", sa.JSON(), nullable=False),
        sa.Column("ineligible_hospitals", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("disclaimer", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_hospital_rankings_assessment_id",
        "hospital_rankings",
        ["assessment_id"],
        unique=False,
    )
    op.create_index(
        "ix_hospital_rankings_patient_profile_id",
        "hospital_rankings",
        ["patient_profile_id"],
        unique=False,
    )
    op.create_index(
        "ix_hospital_rankings_created_at",
        "hospital_rankings",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_hospital_rankings_created_at", table_name="hospital_rankings")
    op.drop_index("ix_hospital_rankings_patient_profile_id", table_name="hospital_rankings")
    op.drop_index("ix_hospital_rankings_assessment_id", table_name="hospital_rankings")
    op.drop_table("hospital_rankings")
