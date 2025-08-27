# app/resources/config/settings.py
from __future__ import annotations

from functools import lru_cache
from typing import Optional, Literal
from urllib.parse import quote_plus

# Pydantic v2-first, fallback to v1
try:
    from pydantic_settings import BaseSettings  # v2
    from pydantic import Field, SecretStr, field_validator, model_validator
    V2 = True
except Exception:  # v1
    # Import legacy validator and wrap it to emulate v2.field_validator API
    from pydantic import BaseSettings, Field, SecretStr, validator as _validator  # type: ignore
    V2 = False

    def model_validator(*args, **kwargs):  # noop for v1
        def _inner(fn):
            return fn
        return _inner

    def field_validator(*fields, mode: str = "before"):
        """Compatibility wrapper: map v2 field_validator(mode=...) to v1.validator(pre=...).

        Usage stays the same in code: @field_validator('X', mode='after')
        """
        def _decorator(fn):
            pre = True if mode == "before" else False
            return _validator(*fields, pre=pre)(fn)

        return _decorator


class Settings(BaseSettings):
    """
    Application settings.
    Поддерживает основные конфиги: БД, Redis, RabbitMQ, CBR/FX, безопасность.
    Значения читаются из окружения или .env.
    """

    # General
    ENV: Literal["development", "staging", "production"] = Field(
        "development", description="Environment name"
    )
    DEBUG: bool = Field(False, description="Enable debug mode")
    SECRET_KEY: SecretStr = Field(..., description="Secret key for signing cookies/tokens")

    # Session/cookie
    SESS_COOKIE_NAME: str = Field("sid", description="Session cookie name")
    SESSION_EXPIRE_SECONDS: int = Field(14 * 24 * 3600, description="Session TTL (seconds)")

    # Database (Postgres)
    DB_USER: str = Field("postgres")
    DB_PASSWORD: SecretStr = Field("postgres")
    DB_HOST: str = Field("localhost")
    DB_PORT: int = Field(5432)
    DB_NAME: str = Field("delivery")
    DB_POOL_MIN_SIZE: int = Field(1)
    DB_POOL_MAX_SIZE: int = Field(10)

    # Redis
    REDIS_HOST: str = Field("localhost")
    REDIS_PORT: int = Field(6379)
    REDIS_DB: int = Field(0)
    REDIS_PASSWORD: Optional[SecretStr] = Field(None)

    # RabbitMQ
    RABBIT_HOST: str = Field("localhost")
    RABBIT_PORT: int = Field(5672)
    RABBIT_USER: str = Field("guest")
    RABBIT_PASSWORD: SecretStr = Field("guest")
    RABBIT_VHOST: str = Field("/", description="RabbitMQ virtual host")

    # FX / CBR
    CBR_BASE_URL: str = Field("https://www.cbr-xml-daily.ru", description="CBR API base URL")
    FX_CACHE_KEY_USD_RUB: str = Field("fx:usd_rub")
    FX_CACHE_TTL_SECONDS: int = Field(60 * 10)

    # Admin/debug
    DEBUG_KEY: Optional[SecretStr] = Field(None, description="X-Debug-Key header value")

    # Rate limiting (simple)
    RATE_LIMIT_REQUESTS: int = Field(100)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(60)

    # --- v1/v2 config ---
    if V2:
        model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "case_sensitive": False}
    else:
        class Config:
            env_file = ".env"
            env_file_encoding = "utf-8"
            case_sensitive = False

    # ----------------- Helpers -----------------

    @field_validator("DB_PORT", "REDIS_PORT", "RABBIT_PORT", mode="after")
    def _validate_ports(cls, v: int) -> int:
        if not (1 <= v <= 65535):
            raise ValueError("Port must be in 1..65535")
        return v

    @field_validator("SESSION_EXPIRE_SECONDS", "FX_CACHE_TTL_SECONDS",
                     "RATE_LIMIT_REQUESTS", "RATE_LIMIT_WINDOW_SECONDS", mode="after")
    def _positive_ints(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("Value must be > 0")
        return v

    # ---- DSN builders ----
    def _unsecret(self, s: SecretStr | str | None) -> str:
        if s is None:
            return ""
        return s.get_secret_value() if isinstance(s, SecretStr) else str(s)

    def database_dsn_async(self) -> str:
        user = quote_plus(self.DB_USER)
        pwd = quote_plus(self._unsecret(self.DB_PASSWORD))
        host = self.DB_HOST
        port = self.DB_PORT
        name = self.DB_NAME
        return f"postgresql+asyncpg://{user}:{pwd}@{host}:{port}/{name}"

    def database_dsn_sync(self) -> str:
        """Для Alembic (sync driver)."""
        user = quote_plus(self.DB_USER)
        pwd = quote_plus(self._unsecret(self.DB_PASSWORD))
        host = self.DB_HOST
        port = self.DB_PORT
        name = self.DB_NAME
        return f"postgresql://{user}:{pwd}@{host}:{port}/{name}"

    def redis_dsn(self) -> str:
        pwd = self._unsecret(self.REDIS_PASSWORD)
        auth = f":{quote_plus(pwd)}@" if pwd else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    def rabbitmq_dsn(self) -> str:
        user = quote_plus(self.RABBIT_USER)
        pwd = quote_plus(self._unsecret(self.RABBIT_PASSWORD))
        host = self.RABBIT_HOST
        port = self.RABBIT_PORT
        vhost = quote_plus(self.RABBIT_VHOST)
        return f"amqp://{user}:{pwd}@{host}:{port}/{vhost}"


@lru_cache()
def get_settings() -> Settings:
    """Get cached Settings instance (memoized)."""
    return Settings()


__all__ = ["Settings", "get_settings"]
