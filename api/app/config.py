"""Configuración mediante variables de entorno, sin credenciales en el código."""

from dataclasses import dataclass, field
from datetime import date, datetime
import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ConfigurationError(Exception):
    """Configuración incompleta o inválida (no contiene valores secretos)."""


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
        if value < 1:
            raise ValueError
        return value
    except ValueError as exc:
        raise ConfigurationError(f"{name} debe ser un entero positivo") from exc


@dataclass(frozen=True)
class Settings:
    pg_host: str = ""
    pg_port: int = 5432
    pg_database: str = ""
    pg_user: str = ""
    pg_password: str = field(default="", repr=False)
    pg_sslmode: str = "require"
    pg_sslrootcert: str = ""
    db_schema: str = "public"
    db_table: str = "recommendations"
    app_timezone: str = "America/Buenos_Aires"
    api_date_policy: str = "today"
    connect_timeout: int = 5
    statement_timeout_ms: int = 5000

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            pg_host=os.getenv("PG_HOST", ""),
            pg_port=_positive_int("PG_PORT", 5432),
            pg_database=os.getenv("PG_DB", ""),
            pg_user=os.getenv("PG_USER", ""),
            pg_password=os.getenv("PG_PASSWORD", ""),
            pg_sslmode=os.getenv("PG_SSLMODE", "require"),
            pg_sslrootcert=os.getenv("PG_SSLROOTCERT", ""),
            db_schema=os.getenv("DB_SCHEMA", "public"),
            db_table=os.getenv("DB_TABLE", "recommendations"),
            app_timezone=os.getenv("APP_TIMEZONE", "America/Buenos_Aires"),
            api_date_policy=os.getenv("API_DATE_POLICY", "today"),
            connect_timeout=_positive_int("DB_CONNECT_TIMEOUT", 5),
            statement_timeout_ms=_positive_int("DB_STATEMENT_TIMEOUT_MS", 5000),
        )
        if settings.pg_port > 65535:
            raise ConfigurationError("PG_PORT debe ser menor o igual a 65535")
        if settings.pg_sslmode not in {
            "disable", "allow", "prefer", "require", "verify-ca", "verify-full"
        }:
            raise ConfigurationError("PG_SSLMODE no es válido")
        if not settings.db_schema or not settings.db_table:
            raise ConfigurationError("DB_SCHEMA y DB_TABLE no pueden estar vacíos")
        if settings.api_date_policy not in {"today", "latest"}:
            raise ConfigurationError("API_DATE_POLICY debe ser today o latest")
        try:
            ZoneInfo(settings.app_timezone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ConfigurationError("APP_TIMEZONE no es válido") from exc
        return settings

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.app_timezone)).date()

    def connection_kwargs(self) -> dict:
        # Las verificaciones se postergan hasta consultar la BD: /health no depende de ella.
        if not all((self.pg_host, self.pg_database, self.pg_user, self.pg_password)):
            raise ConfigurationError("Faltan PG_HOST, PG_DB, PG_USER o PG_PASSWORD")
        kwargs = {
            "host": self.pg_host,
            "port": self.pg_port,
            "dbname": self.pg_database,
            "user": self.pg_user,
            "password": self.pg_password,
            "sslmode": self.pg_sslmode,
            "connect_timeout": self.connect_timeout,
            "application_name": "adtech-api",
            "options": f"-c statement_timeout={self.statement_timeout_ms}",
        }
        if self.pg_sslrootcert:
            kwargs["sslrootcert"] = self.pg_sslrootcert
        return kwargs
