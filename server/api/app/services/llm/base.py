from abc import ABC, abstractmethod
import json
import re
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ValidationError

TModel = TypeVar("TModel", bound=BaseModel)

_CODE_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$",
    flags=re.DOTALL | re.IGNORECASE,
)


class LLMError(Exception):
    """Base exception for all LLM client failures."""


class LLMConfigurationError(LLMError):
    """Raised when provider configuration (API key, base URL, provider name) is invalid."""


class LLMProviderError(LLMError):
    """Raised when the upstream LLM provider returns an unexpected error."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class LLMRateLimitError(LLMProviderError):
    """Raised when the upstream LLM provider rate-limits requests."""


class LLMResponseParseError(LLMError):
    """Raised when the LLM returns malformed JSON or fails schema validation."""


class LLMMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class LLMResult(BaseModel):
    content: str
    model: str
    provider: str
    usage: LLMUsage | None = None
    raw_response: dict[str, Any] | None = None


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw model text, stripping optional markdown fences."""
    cleaned = raw_text.strip()
    fence_match = _CODE_FENCE_RE.match(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise LLMResponseParseError(
                f"Model output did not contain a valid JSON object: {raw_text[:200]!r}"
            ) from None
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMResponseParseError(
                f"Failed to decode JSON from model output: {exc}"
            ) from exc

    if not isinstance(parsed, dict):
        raise LLMResponseParseError(
            f"Expected JSON object from LLM, got {type(parsed).__name__}"
        )
    return parsed


class BaseLLMClient(ABC):
    """Provider-agnostic interface for text and structured JSON completions.

    To add a new provider (e.g., Anthropic, Google Gemini), subclass `BaseLLMClient`,
    implement `complete`, and register it in `app.services.llm.factory`.
    """

    provider_name: str = "base"

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float | None = 0.1,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    @abstractmethod
    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        response_schema: type[BaseModel] | None = None,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResult:
        """Send chat messages to the provider and return the raw text result."""

    async def generate_structured(
        self,
        messages: list[LLMMessage],
        response_model: type[TModel],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> tuple[TModel, LLMResult]:
        """Request structured JSON output and validate it into `response_model`."""
        result = await self.complete(
            messages,
            response_schema=response_model,
            json_mode=True,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        payload = extract_json_payload(result.content)
        try:
            validated = response_model.model_validate(payload)
        except ValidationError as exc:
            raise LLMResponseParseError(
                f"LLM JSON output failed schema validation for {response_model.__name__}: {exc}"
            ) from exc
        return validated, result

    async def aclose(self) -> None:
        """Release any underlying network resources."""

    async def __aenter__(self) -> "BaseLLMClient":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()
