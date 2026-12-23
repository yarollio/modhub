"""Конфигурация приложения. Секреты читаются из переменных окружения / файла .env."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv необязателен
        return
    load_dotenv(BASE_DIR / ".env")


def _resolve(path_value: str) -> str:
    path = Path(path_value)
    return str(path if path.is_absolute() else BASE_DIR / path)


def _secret_key() -> str:
    """SECRET_KEY берётся из окружения; для локальной разработки
    ключ генерируется один раз и хранится в instance/secret_key (не в коде)."""
    env_value = os.environ.get("SECRET_KEY")
    if env_value:
        return env_value
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    key_file = INSTANCE_DIR / "secret_key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32))
        try:
            key_file.chmod(0o600)
        except OSError:
            pass
    return key_file.read_text().strip()


def load_config() -> dict:
    _load_dotenv()
    max_mb = int(os.environ.get("MAX_UPLOAD_MB", "5"))
    return {
        "SECRET_KEY": _secret_key(),
        "DATABASE": _resolve(os.environ.get("DATABASE", "instance/moderation.sqlite3")),
        "UPLOAD_FOLDER": _resolve(os.environ.get("UPLOAD_FOLDER", "instance/uploads")),
        "MAX_CONTENT_LENGTH": max_mb * 1024 * 1024,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PER_PAGE": 9,
    }
