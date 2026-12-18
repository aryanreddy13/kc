"""Create routing_assessments table.

Revision ID: 0006_stage6_routing
Revises: 0005_stage5_rankings
Create Date: 2026-12-18 14:25:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_stage6_routing"
down_revision: Union[str, None] = "0005_stage5_rankings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "routing_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "hospital_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("hospitals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("origin_lat", sa.Float(), nullable=False),
        sa.Column("origin_lon", sa.Float(), nullable=False),
        sa.Column("dest_lat", sa.Float(), nullable=False),
        sa.Column("dest_lon", sa.Float(), nullable=False),
        sa.Column("distance_meters", sa.Float(), nullable=False),
        sa.Column("baseline_eta_minutes", sa.Float(), nullable=False),
        sa.Column("weather_penalty_minutes", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("adjusted_eta_minutes", sa.Float(), nullable=False),
        sa.Column("routing_source", sa.String(length=32), nullable=False),
        sa.Column("is_routing_fallback", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("weather_source", sa.String(length=32), nullable=False),
        sa.Column("weather_risk_level", sa.String(length=32), nullable=False),
        sa.Column("flood_corridors_crossed", sa.JSON(), nullable=False),
        sa.Column("route_geojson", sa.JSON(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_routing_assessments_hospital_id",
        "routing_assessments",
        ["hospital_id"],
        unique=False,
    )
    op.create_index(
        "ix_routing_assessments_created_at",
        "routing_assessments",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_routing_assessments_created_at", table_name="routing_assessments")
    op.drop_index("ix_routing_assessments_hospital_id", table_name="routing_assessments")
    op.drop_table("routing_assessments")
