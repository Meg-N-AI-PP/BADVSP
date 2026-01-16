from __future__ import annotations

from dataclasses import dataclass
import os

from dotenv import load_dotenv


load_dotenv()


@dataclass
class AppConfig:
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")

    default_solution_id: str | None = os.getenv("DV_SOLUTION_ID")
    default_environment_id: str | None = os.getenv("DV_ENVIRONMENT_ID")
    default_tenant_id: str | None = os.getenv("DV_TENANT_ID")
    default_client_id: str | None = os.getenv("DV_CLIENT_ID")
    default_client_secret: str | None = os.getenv("DV_CLIENT_SECRET")


def get_config() -> AppConfig:
    return AppConfig()
