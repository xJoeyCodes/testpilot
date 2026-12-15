from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TESTPILOT_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        populate_by_name=True,
        extra="ignore",
    )

    app_name: str = "TestPilot"
    environment: str = "local"
    gemini_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("GEMINI_API_KEY", "TESTPILOT_GEMINI_API_KEY")
    )
    gemini_model_id: str | None = Field(
        default=None, validation_alias=AliasChoices("GEMINI_MODEL", "TESTPILOT_GEMINI_MODEL_ID")
    )
