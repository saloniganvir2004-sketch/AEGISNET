"""Application configuration management using pydantic-settings."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from aegisnet.core.enums import RoutingMetric


class Settings(BaseSettings):
    """Centralized runtime settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_prefix="AEGISNET_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    log_level: str = "INFO"
    log_json: bool = False

    database_url: str = "sqlite:///./aegisnet.db"

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    api_base_url: str = "http://127.0.0.1:8000"

    default_metric: RoutingMetric = RoutingMetric.CONGESTION_AWARE
    sla_max_latency_ms: float = Field(default=80.0, gt=0.0)
    sla_max_loss_pct: float = Field(default=2.0, ge=0.0, le=100.0)
    sla_max_utilization_pct: float = Field(default=85.0, gt=0.0, le=100.0)

    random_seed: int = 42
    anomaly_contamination: float = Field(default=0.08, gt=0.0, lt=0.5)

    models_dir: Path = Path("models")
    experiments_dir: Path = Path("experiments")


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
