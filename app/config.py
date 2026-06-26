from functools import lru_cache

from pydantic import ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", env_file_encoding="utf-8")

    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8088
    APP_ENV: str = "development"

    HA_BASE_URL: str = ""
    HA_TOKEN: str = ""
    HA_TIMEOUT: int = 5

    DEVICES_CONFIG_PATH: str = "config/devices.yaml"
    SCENES_CONFIG_PATH: str = "config/scenes.yaml"
    POLICY_CONFIG_PATH: str = "config/policy.yaml"

    LLM_PROVIDER: str = "fake"
    LLM_DEFAULT_PROVIDER_ID: str = "fake"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-5.5"
    OPENAI_TIMEOUT: int = 30
    OPENAI_COMPATIBLE_PROVIDER_ID: str = "openai_compatible"

    DATABASE_URL: str = "sqlite:///data/home_ai_hub.db"
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "logs"


@lru_cache
def get_settings() -> Settings:
    return Settings()
