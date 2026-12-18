from datetime import datetime, timezone

from app.core.config import settings
from app.models.enums import DataFreshness


def compute_data_freshness(
    last_updated_at: datetime | None,
    *,
    now: datetime | None = None,
    aging_threshold_minutes: int | None = None,
    stale_threshold_minutes: int | None = None,
) -> DataFreshness:
    """Calculate FRESH / AGING / STALE using configurable minute thresholds."""
    if last_updated_at is None:
        return DataFreshness.STALE

    reference_now = now or datetime.now(timezone.utc)
    if last_updated_at.tzinfo is None:
        last_updated_at = last_updated_at.replace(tzinfo=timezone.utc)
    if reference_now.tzinfo is None:
        reference_now = reference_now.replace(tzinfo=timezone.utc)

    aging_mins = (
        aging_threshold_minutes
        if aging_threshold_minutes is not None
        else settings.freshness_aging_threshold_minutes
    )
    stale_mins = (
        stale_threshold_minutes
        if stale_threshold_minutes is not None
        else settings.freshness_stale_threshold_minutes
    )

    age_minutes = (reference_now - last_updated_at).total_seconds() / 60.0
    if age_minutes <= aging_mins:
        return DataFreshness.FRESH
    if age_minutes <= stale_mins:
        return DataFreshness.AGING
    return DataFreshness.STALE
