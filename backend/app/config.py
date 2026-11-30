from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    secret_key: str
    environment: Literal["development", "production"] = "development"
    database_url: str | None = None
    data_dir: Path = PROJECT_ROOT / "data"
    max_upload_mb: int = 50
    max_rows: int = 500000

    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / "backend" / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        database_path = (self.data_dir / "app.db").resolve()
        return f"sqlite:///{database_path.as_posix()}"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)