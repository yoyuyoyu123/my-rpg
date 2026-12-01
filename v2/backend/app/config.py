"""Wuji 2.0 configuration — reuses the repository's existing backend/.env keys safely."""
from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
V1_ENV_PATH = REPO_ROOT / "backend" / ".env"
ROOT_ENV_PATH = REPO_ROOT / ".env"
V2_DATA_DIR = Path(
    os.environ.get("WUJI_V2_DATA_DIR") or (REPO_ROOT / "v2" / "backend" / "data")
).resolve()
V2_DATA_DIR.mkdir(parents=True, exist_ok=True)
V2_STATIC_DIR = Path(
    os.environ.get("WUJI_V2_STATIC_DIR") or (REPO_ROOT / "v2" / "frontend" / "dist")
).resolve()


def _detect_env_files() -> list[str]:
    files: list[str] = []
    if V1_ENV_PATH.exists():
        files.append(str(V1_ENV_PATH))
    if ROOT_ENV_PATH.exists():
        files.append(str(ROOT_ENV_PATH))
    return files


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=tuple(_detect_env_files()) or None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    deepseek_api_key: str = ""
    siliconflow_api_key: str = ""
    zhipu_api_key: str = ""
    openrouter_api_key: str = ""
    default_provider: str = "deepseek"
    request_timeout_s: float = 120.0
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:18800,http://localhost:18800"
    wuji_access_password: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
