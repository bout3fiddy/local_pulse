from typing import List
from pydantic_settings import BaseSettings


class ApiSettings(BaseSettings):
    """API settings for De Onderbuik v2."""

    # API title and version
    title: str = "De Onderbuik Event Intelligence API"
    version: str = "2.0"

    # Runtime environment
    runtime_env: str = "dev"

    # Set to False to disable docs at /docs and /redoc
    docs_enabled: bool = True

    # CORS settings
    cors_origins: List[str] = [
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:8000",
        "http://localhost:8501"
    ]

    model_config = {"env_file": ".env", "case_sensitive": False, "extra": "ignore"}


# Create ApiSettings object
api_settings = ApiSettings()
