from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración de la aplicación cargada desde variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_secret_key: str = "dev-only-secret-change-in-production"
    database_url: str = (
        "postgresql+psycopg://shiftflow:shiftflow_dev_password@postgres:5432/shiftflow"
    )
    cors_origins: str = (
        "http://localhost:5173,capacitor://localhost,http://localhost,https://localhost"
    )
    session_cookie_secure: bool = False
    solver_default_time_limit_seconds: int = 30
    solver_default_workers: int = 1

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Convierte URLs postgres:// o postgresql:// (Railway) al driver psycopg v3."""
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
