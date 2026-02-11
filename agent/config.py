import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str
    app_env: str = "dev"


def get_settings() -> Settings:
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL missing. Create .env from .env.example")
    return Settings(database_url=db_url, app_env=os.getenv("APP_ENV", "dev"))
