import secrets

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Golden-Hour Ambulance Routing & Hospital Pre-Alert — Mumbai Edition"
    app_version: str = "0.6.1-remediated"
    app_env: str = "development"
    app_debug: bool = True

    # PostgreSQL default; tests can override with sqlite or test Postgres URL
    database_url: str = (
        "postgresql+psycopg://kc_user:kc_password@localhost:5432/kc_golden_hour"
    )

    # Security & CORS (never hardcode production secrets)
    auth_secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    auth_token_expire_minutes: int = 60
    cors_allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Configurable data freshness thresholds (in minutes)
    freshness_aging_threshold_minutes: int = 15
    freshness_stale_threshold_minutes: int = 60

    # Stage 6: OSRM Routing & Open-Meteo Weather configuration
    osrm_base_url: str = "https://router.project-osrm.org"
    osrm_timeout_seconds: float = 5.0
    osrm_max_retries: int = 2
    osrm_retry_backoff_seconds: float = 0.1
    osrm_circuit_failure_threshold: int = 3
    osrm_circuit_recovery_seconds: float = 30.0
    fallback_average_speed_kmh: float = 24.0
    open_meteo_base_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_timeout_seconds: float = 5.0

    # Stage 7: Resend, PagerDuty, Acknowledgement Deadlines & Rerouting Safeguards
    resend_api_key: str | None = None
    resend_from_email: str = "alerts@goldenhour-mumbai.sim.local"
    resend_base_url: str = "https://api.resend.com/emails"
    resend_timeout_seconds: float = 5.0

    pagerduty_routing_key: str | None = None
    pagerduty_events_url: str = "https://events.pagerduty.com/v2/enqueue"
    pagerduty_timeout_seconds: float = 5.0

    # Prototype acknowledgement deadlines in seconds (not clinically validated SLAs)
    ack_deadline_normal_seconds: int = 120
    ack_deadline_high_seconds: int = 60
    ack_deadline_critical_seconds: int = 30

    # Rerouting safeguards
    max_reroutes_per_case: int = 5
    eta_change_reroute_threshold_minutes: float = 10.0
    background_poll_interval_seconds: int = 15


settings = Settings()
