import os
import re
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    pg_service: str = "gis_arc_ovh"
    pg_service_file: str | None = None
    db_schema: str = "public"
    pool_min_size: int = 1
    pool_max_size: int = 10

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("db_schema")
    @classmethod
    def validate_schema_identifier(cls, v: str) -> str:
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", v):
            raise ValueError(f"Invalid PostgreSQL schema name: {v}")
        return v


settings = Settings()

if settings.pg_service_file:
    os.environ["PGSERVICEFILE"] = settings.pg_service_file