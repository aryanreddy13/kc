"""Create Stage 7 tables: emergency_cases, pre_alerts, hospital_acknowledgements, escalation_events, reroute_events.

Revision ID: 0007_stage7_alerts_rerouting
Revises: 0006_stage6_routing
Create Date: 2026-12-18 14:40:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_stage7_alerts_rerouting"
down_revision: Union[str, None] = "0006_stage6_routing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "emergency_cases",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_ref", sa.String(length=48), nullable=False),
        sa.Column(
            "patient_profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("patient_emergency_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ambulance_ref", sa.String(length=48), nullable=False),
        sa.Column("pickup_lat", sa.Float(), nullable=False),
        sa.Column("pickup_lon", sa.Float(), nullable=False),
        sa.Column(
            "current_hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("case_status", sa.String(length=32), nullable=False),
        sa.Column("reroute_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_reassessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_emergency_cases_case_ref", "emergency_cases", ["case_ref"], unique=True)
    op.create_index(
        "ix_emergency_cases_patient_profile_id",
        "emergency_cases",
        ["patient_profile_id"],
        unique=False,
    )
    op.create_index(
        "ix_emergency_cases_current_hospital_id",
        "emergency_cases",
        ["current_hospital_id"],
        unique=False,
    )

    op.create_table(
        "pre_alerts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "case_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("emergency_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=32), nullable=False),
        sa.Column("preparation_status", sa.String(length=32), nullable=False),
        sa.Column("notification_channel", sa.String(length=32), nullable=False),
        sa.Column("notification_mode", sa.String(length=32), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("external_message_id", sa.String(length=128), nullable=True),
        sa.Column("payload_snapshot", sa.JSON(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pre_alerts_case_id", "pre_alerts", ["case_id"], unique=False)
    op.create_index("ix_pre_alerts_hospital_id", "pre_alerts", ["hospital_id"], unique=False)
    op.create_index("ix_pre_alerts_status", "pre_alerts", ["status"], unique=False)
    op.create_index("ix_pre_alerts_expires_at", "pre_alerts", ["expires_at"], unique=False)

    op.create_table(
        "hospital_acknowledgements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "pre_alert_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("pre_alerts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("staff_id", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("preparation_status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_hospital_acknowledgements_pre_alert_id",
        "hospital_acknowledgements",
        ["pre_alert_id"],
        unique=False,
    )
    op.create_index(
        "ix_hospital_acknowledgements_hospital_id",
        "hospital_acknowledgements",
        ["hospital_id"],
        unique=False,
    )

    op.create_table(
        "escalation_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "pre_alert_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("pre_alerts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("escalation_provider", sa.String(length=32), nullable=False),
        sa.Column("escalation_status", sa.String(length=32), nullable=False),
        sa.Column("external_event_id", sa.String(length=128), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_escalation_events_pre_alert_id",
        "escalation_events",
        ["pre_alert_id"],
        unique=False,
    )

    op.create_table(
        "reroute_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "case_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("emergency_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "previous_hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "proposed_hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "approved_hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospital_assessments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "ranking_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospital_rankings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("trigger_reason", sa.String(length=200), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("previous_eta", sa.Float(), nullable=True),
        sa.Column("proposed_eta", sa.Float(), nullable=True),
        sa.Column("approval_status", sa.String(length=32), nullable=False),
        sa.Column("approved_by", sa.String(length=100), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_reroute_events_case_id", "reroute_events", ["case_id"], unique=False)
    op.create_index(
        "ix_reroute_events_approval_status",
        "reroute_events",
        ["approval_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_reroute_events_approval_status", table_name="reroute_events")
    op.drop_index("ix_reroute_events_case_id", table_name="reroute_events")
    op.drop_table("reroute_events")

    op.drop_index("ix_escalation_events_pre_alert_id", table_name="escalation_events")
    op.drop_table("escalation_events")

    op.drop_index(
        "ix_hospital_acknowledgements_hospital_id", table_name="hospital_acknowledgements"
    )
    op.drop_index(
        "ix_hospital_acknowledgements_pre_alert_id", table_name="hospital_acknowledgements"
    )
    op.drop_table("hospital_acknowledgements")

    op.drop_index("ix_pre_alerts_expires_at", table_name="pre_alerts")
    op.drop_index("ix_pre_alerts_status", table_name="pre_alerts")
    op.drop_index("ix_pre_alerts_hospital_id", table_name="pre_alerts")
    op.drop_index("ix_pre_alerts_case_id", table_name="pre_alerts")
    op.drop_table("pre_alerts")

    op.drop_index("ix_emergency_cases_current_hospital_id", table_name="emergency_cases")
    op.drop_index("ix_emergency_cases_patient_profile_id", table_name="emergency_cases")
    op.drop_index("ix_emergency_cases_case_ref", table_name="emergency_cases")
    op.drop_table("emergency_cases")
