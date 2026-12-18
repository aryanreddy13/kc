"""Create hospitals, hospital_readiness, and hospital_readiness_logs tables.

Revision ID: 0001_stage2_hospitals
Revises:
Create Date: 2026-12-18 14:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_stage2_hospitals"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hospitals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("hospital_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("zone", sa.String(length=32), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("ownership_type", sa.String(length=32), nullable=False),
        sa.Column("contact_phone", sa.String(length=32), nullable=False),
        sa.Column("emergency_contact_phone", sa.String(length=32), nullable=False),
        sa.Column("contact_email", sa.String(length=200), nullable=False),
        sa.Column("ed_status", sa.String(length=32), nullable=False),
        sa.Column("has_cardiology", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_neurology", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_neurosurgery", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_trauma_care", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_obstetrics", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_paediatrics", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_general_emergency", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("has_stroke_care", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_cardiac_emergency_care", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("total_icu_beds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_emergency_beds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_ventilators", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_operation_theatres", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("has_oxygen_supply", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("has_ct_scan", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_mri", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("has_xray", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("has_blood_bank", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("specialist_departments", sa.JSON(), nullable=False),
        sa.Column("total_emergency_teams", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("total_trauma_teams", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("baseline_specialist_response_time_mins", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("simulation_disclaimer", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_hospitals_lat_range"),
        sa.CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_hospitals_lon_range"),
        sa.CheckConstraint("total_icu_beds >= 0", name="ck_hospitals_total_icu_nonneg"),
        sa.CheckConstraint("total_emergency_beds >= 0", name="ck_hospitals_total_ed_nonneg"),
        sa.CheckConstraint("total_ventilators >= 0", name="ck_hospitals_total_vent_nonneg"),
        sa.CheckConstraint("total_operation_theatres >= 0", name="ck_hospitals_total_ot_nonneg"),
    )
    op.create_index("ix_hospitals_hospital_code", "hospitals", ["hospital_code"], unique=True)
    op.create_index("ix_hospitals_zone", "hospitals", ["zone"], unique=False)
    op.create_index("ix_hospitals_ownership_type", "hospitals", ["ownership_type"], unique=False)

    op.create_table(
        "hospital_readiness",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("available_icu_beds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_emergency_beds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_ventilators", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("oxygen_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("available_operation_theatres", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ct_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("mri_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("xray_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("blood_bank_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("blood_groups_available", sa.JSON(), nullable=False),
        sa.Column("specialists_on_duty", sa.JSON(), nullable=False),
        sa.Column("on_duty_doctors", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("emergency_team_ready", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("trauma_team_ready", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("specialist_response_time_mins", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("current_capacity_pct", sa.Float(), nullable=False, server_default="50.0"),
        sa.Column("incoming_patients", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("predicted_capacity_at_arrival_pct", sa.Float(), nullable=False, server_default="50.0"),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_source", sa.String(length=32), nullable=False),
        sa.Column("data_freshness", sa.String(length=32), nullable=False),
        sa.Column("confirmation_status", sa.String(length=32), nullable=False),
        sa.CheckConstraint("available_icu_beds >= 0", name="ck_readiness_icu_nonneg"),
        sa.CheckConstraint("available_emergency_beds >= 0", name="ck_readiness_ed_nonneg"),
        sa.CheckConstraint("available_ventilators >= 0", name="ck_readiness_vent_nonneg"),
        sa.CheckConstraint("available_operation_theatres >= 0", name="ck_readiness_ot_nonneg"),
        sa.CheckConstraint("on_duty_doctors >= 0", name="ck_readiness_doctors_nonneg"),
        sa.CheckConstraint("incoming_patients >= 0", name="ck_readiness_incoming_nonneg"),
        sa.CheckConstraint("specialist_response_time_mins >= 0", name="ck_readiness_resp_time_nonneg"),
    )
    op.create_index("ix_hospital_readiness_hospital_id", "hospital_readiness", ["hospital_id"], unique=True)
    op.create_index("ix_hospital_readiness_last_updated_at", "hospital_readiness", ["last_updated_at"], unique=False)

    op.create_table(
        "hospital_readiness_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("available_icu_beds", sa.Integer(), nullable=False),
        sa.Column("available_emergency_beds", sa.Integer(), nullable=False),
        sa.Column("available_ventilators", sa.Integer(), nullable=False),
        sa.Column("oxygen_available", sa.Boolean(), nullable=False),
        sa.Column("available_operation_theatres", sa.Integer(), nullable=False),
        sa.Column("ct_available", sa.Boolean(), nullable=False),
        sa.Column("mri_available", sa.Boolean(), nullable=False),
        sa.Column("xray_available", sa.Boolean(), nullable=False),
        sa.Column("blood_bank_available", sa.Boolean(), nullable=False),
        sa.Column("blood_groups_available", sa.JSON(), nullable=False),
        sa.Column("specialists_on_duty", sa.JSON(), nullable=False),
        sa.Column("on_duty_doctors", sa.Integer(), nullable=False),
        sa.Column("emergency_team_ready", sa.Boolean(), nullable=False),
        sa.Column("trauma_team_ready", sa.Boolean(), nullable=False),
        sa.Column("specialist_response_time_mins", sa.Integer(), nullable=False),
        sa.Column("current_capacity_pct", sa.Float(), nullable=False),
        sa.Column("incoming_patients", sa.Integer(), nullable=False),
        sa.Column("predicted_capacity_at_arrival_pct", sa.Float(), nullable=False),
        sa.Column("data_source", sa.String(length=32), nullable=False),
        sa.Column("data_freshness", sa.String(length=32), nullable=False),
        sa.Column("confirmation_status", sa.String(length=32), nullable=False),
        sa.Column("change_reason", sa.String(length=64), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_hospital_readiness_logs_hospital_id", "hospital_readiness_logs", ["hospital_id"], unique=False)
    op.create_index("ix_hospital_readiness_logs_recorded_at", "hospital_readiness_logs", ["recorded_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_hospital_readiness_logs_recorded_at", table_name="hospital_readiness_logs")
    op.drop_index("ix_hospital_readiness_logs_hospital_id", table_name="hospital_readiness_logs")
    op.drop_table("hospital_readiness_logs")

    op.drop_index("ix_hospital_readiness_last_updated_at", table_name="hospital_readiness")
    op.drop_index("ix_hospital_readiness_hospital_id", table_name="hospital_readiness")
    op.drop_table("hospital_readiness")

    op.drop_index("ix_hospitals_ownership_type", table_name="hospitals")
    op.drop_index("ix_hospitals_zone", table_name="hospitals")
    op.drop_index("ix_hospitals_hospital_code", table_name="hospitals")
    op.drop_table("hospitals")
