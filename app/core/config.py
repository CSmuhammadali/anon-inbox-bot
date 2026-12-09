"""Application configuration.

Every tunable value lives here and is sourced from the environment, so that
nothing (limits, admin ids, secrets) is hardcoded across the codebase.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Telegram
    bot_token: str = ""
    bot_username: str = ""

    # Storage
    database_url: str = "postgresql+asyncpg://anon:anon@postgres:5432/anonbot"
    redis_url: str | None = None

    # Access control: comma separated list, parsed lazily into `admin_ids`.
    admin_ids_raw: str = Field(default="", alias="ADMIN_IDS")

    # Anti-abuse
    rate_limit_per_minute: int = 3
    rate_limit_per_hour: int = 20
    rate_limit_per_day: int = 60
    flood_interval_seconds: float = 0.5
    max_message_length: int = 1000
    max_report_reason_length: int = 300
    public_token_bytes: int = 12
    idempotency_ttl_seconds: int = 3600
    inbox_page_size: int = 10
    broadcast_chunk_size: int = 25
    broadcast_pause_seconds: float = 1.0

    # Runtime
    log_level: str = "INFO"
    environment: str = "development"
    sql_echo: bool = False

    @field_validator("log_level")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.upper()

    @property
    def admin_ids(self) -> frozenset[int]:
        ids: set[int] = set()
        for chunk in self.admin_ids_raw.replace(";", ",").split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            try:
                ids.add(int(chunk))
            except ValueError:  # pragma: no cover - misconfiguration
                continue
        return frozenset(ids)

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"prod", "production"}

    def personal_link(self, token: str) -> str:
        username = self.bot_username.lstrip("@") or "your_bot"
        return f"https://t.me/{username}?start={token}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
