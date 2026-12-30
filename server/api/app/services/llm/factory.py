from collections.abc import AsyncIterator, Callable

from app.services.llm.base import BaseLLMClient, LLMConfigurationError
from app.services.llm.openai_client import DEFAULT_OPENAI_BASE_URL, OpenAILLMClient
from app.settings import Settings, settings as default_settings

ProviderBuilder = Callable[[Settings], BaseLLMClient]

_OPENAI_COMPATIBLE_DEFAULTS: dict[str, tuple[str | None, bool]] = {
    # provider_name: (default_base_url, require_api_key)
    "openai": (DEFAULT_OPENAI_BASE_URL, True),
    "openai_compatible": (None, False),
    "openrouter": ("https://openrouter.ai/api/v1", True),
    "groq": ("https://api.groq.com/openai/v1", True),
    "deepseek": ("https://api.deepseek.com/v1", True),
}


def _make_openai_compatible_builder(
    provider_name: str,
    default_base_url: str | None,
    require_api_key: bool,
) -> ProviderBuilder:
    def _build(cfg: Settings) -> BaseLLMClient:
        resolved_base_url = cfg.llm_base_url or default_base_url
        if not resolved_base_url:
            raise LLMConfigurationError(
                f"LLM_BASE_URL is required when LLM_PROVIDER='{provider_name}'."
            )
        return OpenAILLMClient(
            model=cfg.llm_model,
            api_key=cfg.llm_api_key,
            base_url=resolved_base_url,
            provider_name=provider_name,
            require_api_key=require_api_key,
            temperature=cfg.llm_temperature,
            timeout_seconds=cfg.llm_timeout_seconds,
            max_retries=cfg.llm_max_retries,
        )

    return _build


_PROVIDER_REGISTRY: dict[str, ProviderBuilder] = {
    name: _make_openai_compatible_builder(name, base_url, require_key)
    for name, (base_url, require_key) in _OPENAI_COMPATIBLE_DEFAULTS.items()
}


def register_llm_provider(name: str, builder: ProviderBuilder) -> None:
    """Register a custom LLM provider builder (e.g., anthropic, gemini)."""
    _PROVIDER_REGISTRY[name.strip().lower()] = builder


def list_llm_providers() -> list[str]:
    """Return all registered provider names."""
    return sorted(_PROVIDER_REGISTRY.keys())


def create_llm_client(app_settings: Settings | None = None) -> BaseLLMClient:
    """Instantiate the configured LLM client based on Settings."""
    cfg = app_settings or default_settings
    provider = cfg.llm_provider.strip().lower()
    builder = _PROVIDER_REGISTRY.get(provider)
    if builder is None:
        supported = ", ".join(list_llm_providers())
        raise LLMConfigurationError(
            f"Unsupported LLM_PROVIDER '{cfg.llm_provider}'. "
            f"Supported providers: {supported}"
        )
    return builder(cfg)


async def get_llm_client() -> AsyncIterator[BaseLLMClient]:
    """FastAPI dependency yielding a configured LLM client and closing it cleanly."""
    client = create_llm_client()
    try:
        yield client
    finally:
        await client.aclose()
