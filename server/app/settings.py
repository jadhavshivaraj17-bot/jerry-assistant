from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JERRY_")

    database_url: str = "sqlite:///./data/jerry.db"
    rename_rate_limit_per_day: int = 10
    undo_window_minutes: int = 10
    relay_dir: str = ""
