import logging
import tomllib

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from aq.config import ENV_PATH, SECRETS_PATH

_SECRETS: set[str] = set()


def redact(text: object) -> str:
    out = str(text)
    for secret in _SECRETS:
        out = out.replace(secret, "****")
    return out


class _RedactKeyFilter(logging.Filter):
    # hide the api key if it ever ends up in a log message
    def filter(self, record: logging.LogRecord) -> bool:
        if _SECRETS:
            record.msg = redact(record.getMessage())
            record.args = None
        return True


for _handler in logging.getLogger().handlers:
    _handler.addFilter(_RedactKeyFilter())


class Settings(BaseSettings):
    # OPENAQ_API_KEY is read from the environment first, then from .env
    model_config = SettingsConfigDict(env_file=ENV_PATH, env_file_encoding="utf-8", extra="ignore")

    openaq_api_key: SecretStr = SecretStr("")


def env_api_key() -> str:
    """Read the key from .env (pydantic-settings), or from .streamlit/secrets.toml."""
    key = Settings().openaq_api_key.get_secret_value().strip()
    if key:
        return key
    try:
        with open(SECRETS_PATH, "rb") as f:
            return str(tomllib.load(f).get("OPENAQ_API_KEY", "")).strip()
    except (OSError, tomllib.TOMLDecodeError):
        return ""
