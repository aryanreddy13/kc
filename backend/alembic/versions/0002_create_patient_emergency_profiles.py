"""Create patient_emergency_profiles table.

Revision ID: 0002_stage3_patient_profiles
Revises: 0001_stage2_hospitals
Create Date: 2026-12-18 14:10:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_stage3_patient_profiles"
down_revision: Union[str, None] = "0001_stage2_hospitals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "patient_emergency_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("profile_code", sa.String(length=40), nullable=False),
        sa.Column("emergency_category", sa.String(length=48), nullable=False),
        sa.Column("age_years", sa.Integer(), nullable=True),
        sa.Column("age_category", sa.String(length=32), nullable=False),
        sa.Column("chief_complaint", sa.String(length=255), nullable=False),
        sa.Column("symptoms", sa.JSON(), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("consciousness_status", sa.String(length=32), nullable=False),
        sa.Column("breathing_status", sa.String(length=32), nullable=False),
        sa.Column("pregnancy_status", sa.String(length=32), nullable=False),
        sa.Column("known_allergies", sa.JSON(), nullable=False),
        sa.Column("allergies_verification_status", sa.String(length=32), nullable=False),
        sa.Column("relevant_medical_history", sa.JSON(), nullable=False),
        sa.Column("medical_history_verification_status", sa.String(length=32), nullable=False),
        sa.Column("suspected_clinical_requirements", sa.JSON(), nullable=False),
        sa.Column("mandatory_requirements", sa.JSON(), nullable=False),
        sa.Column("recommended_requirements", sa.JSON(), nullable=False),
        sa.Column("required_specialists", sa.JSON(), nullable=False),
        sa.Column("required_departments", sa.JSON(), nullable=False),
        sa.Column("required_equipment_infrastructure", sa.JSON(), nullable=False),
        sa.Column("patient_overrides", sa.JSON(), nullable=False),
        sa.Column("requires_blood_bank", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("required_blood_group", sa.String(length=16), nullable=False),
        sa.Column("blood_group_verification_status", sa.String(length=32), nullable=False),
        sa.Column("additional_clinical_notes", sa.Text(), nullable=True),
        sa.Column("data_source", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("simulation_disclaimer", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "age_years IS NULL OR (age_years >= 0 AND age_years <= 120)",
            name="ck_patient_age_years_range",
        ),
    )
    op.create_index(
        "ix_patient_emergency_profiles_profile_code",
        "patient_emergency_profiles",
        ["profile_code"],
        unique=True,
    )
    op.create_index(
        "ix_patient_emergency_profiles_emergency_category",
        "patient_emergency_profiles",
        ["emergency_category"],
        unique=False,
    )
    op.create_index(
        "ix_patient_emergency_profiles_severity",
        "patient_emergency_profiles",
        ["severity"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_patient_emergency_profiles_severity", table_name="patient_emergency_profiles")
    op.drop_index(
        "ix_patient_emergency_profiles_emergency_category",
        table_name="patient_emergency_profiles",
    )
    op.drop_index(
        "ix_patient_emergency_profiles_profile_code",
        table_name="patient_emergency_profiles",
    )
    op.drop_table("patient_emergency_profiles")
