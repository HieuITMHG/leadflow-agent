import secrets
from pathlib import Path

from fastapi import Header, HTTPException, status
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

API_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ICP_RULES_PATH = API_ROOT / "icp_rules.yml"


class Settings(BaseSettings):
    internal_api_token: str = "dev-internal-token"
    default_phone_region: str | None = None

    # LLM configuration (provider-agnostic; defaults to OpenAI)
    llm_provider: str = Field(
        default="openai",
        validation_alias=AliasChoices("LLM_PROVIDER"),
    )
    llm_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_API_KEY", "OPENAI_API_KEY"),
    )
    llm_model: str = Field(
        default="gpt-4o-mini",
        validation_alias=AliasChoices("LLM_MODEL", "OPENAI_MODEL"),
    )
    llm_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_BASE_URL", "OPENAI_BASE_URL"),
    )
    llm_temperature: float | None = Field(
        default=0.1,
        validation_alias=AliasChoices("LLM_TEMPERATURE"),
    )
    llm_timeout_seconds: float = Field(
        default=30.0,
        validation_alias=AliasChoices("LLM_TIMEOUT_SECONDS"),
    )
    llm_max_retries: int = Field(
        default=2,
        validation_alias=AliasChoices("LLM_MAX_RETRIES"),
    )

    # ICP rules file path
    icp_rules_path: str = Field(
        default=str(DEFAULT_ICP_RULES_PATH),
        validation_alias=AliasChoices("ICP_RULES_PATH"),
    )

    model_config = SettingsConfigDict(
        env_file=(".env", str(API_ROOT.parent / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()


async def verify_internal_token(
    x_internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
) -> None:
    is_valid = (
        x_internal_token is not None
        and secrets.compare_digest(x_internal_token, settings.internal_api_token)
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Internal-Token",
        )
