import logging
import secrets
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
STORAGE_DIR = BASE_DIR / "storage"
IMAGES_DIR = STORAGE_DIR / "images"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
IMAGES_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    app_name: str = "eSimENADE API"
    database_url: str = f"sqlite:///{(STORAGE_DIR / 'esimenade.db').as_posix()}"
    jwt_secret_key: str = ""
    jwt_issuer: str = "esimenade-api"
    jwt_audience: str = "esimenade-web"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 8

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    max_upload_size_mb: int = 30

    seed_admin_name: str = "Professor Administrador"
    seed_admin_email: str = "admin@esimenade.com"
    seed_admin_password: str = "admin123"

    seed_student_name: str = "Aluno ENADE"
    seed_student_email: str = "aluno@esimenade.com"
    seed_student_password: str = "aluno123"

    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), extra="ignore", validate_default=True)

    @field_validator("jwt_secret_key")
    @classmethod
    def _require_strong_secret(cls, value: str) -> str:
        # Fail secure: segredo ausente, curto ou de exemplo nunca é usado.
        if len(value) >= 32 and "change" not in value.lower():
            return value
        logging.getLogger("uvicorn.error").warning(
            "JWT_SECRET_KEY ausente ou fraco: usando chave aleatória (sessões expiram ao reiniciar)."
        )
        return secrets.token_urlsafe(48)


settings = Settings()
