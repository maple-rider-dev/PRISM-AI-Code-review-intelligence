"""Application settings, read from environment variables or the repository's .env file."""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PRISM_",
        env_file=REPO_ROOT / ".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    # SecretStr because the URL contains the database password.
    database_url: SecretStr
    environment: Environment = Environment.DEVELOPMENT
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: list[str] = ["http://localhost:5173"]
    worker_poll_seconds: float = Field(default=2.0, gt=0)
    public_url: HttpUrl = HttpUrl("http://localhost:5173")
    encryption_key: SecretStr
    # Empty until a GitHub App is set up. Only sign-in needs them.
    github_client_id: str = ""
    github_client_secret: SecretStr = SecretStr("")

    ai_provider: Literal["ollama", "none"] = "ollama"
    ollama_url: HttpUrl = HttpUrl("http://127.0.0.1:11434")
    ollama_model: str = Field(default="qwen3.5:4b", min_length=1, max_length=100)
    ollama_think: bool = True

    @field_validator("encryption_key")
    @classmethod
    def _valid_key(cls, value: SecretStr) -> SecretStr:
        try:
            Fernet(value.get_secret_value())
        except ValueError:
            raise ValueError("must be a Fernet key; see .env.example") from None
        return value

    @property
    def public_origin(self) -> str:
        return str(self.public_url).rstrip("/")

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.scheme == "https"

    @property
    def github_configured(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
