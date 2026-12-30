import asyncio
import copy
from typing import Any

import httpx
from pydantic import BaseModel

from app.services.llm.base import (
    BaseLLMClient,
    LLMConfigurationError,
    LLMMessage,
    LLMProviderError,
    LLMRateLimitError,
    LLMResponseParseError,
    LLMResult,
    LLMUsage,
)

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_REASONING_MODEL_PREFIXES = ("o1", "o3", "o4", "gpt-5")


def _is_reasoning_model(model: str) -> bool:
    normalized = model.strip().lower().split("/")[-1]
    return normalized.startswith(_REASONING_MODEL_PREFIXES)


def _enforce_openai_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Transform a Pydantic JSON schema into OpenAI strict structured-output format."""
    result = copy.deepcopy(schema)

    def _visit(node: Any) -> None:
        if not isinstance(node, dict):
            return

        if node.get("type") == "object" or "properties" in node:
            node["additionalProperties"] = False
            props = node.get("properties")
            if isinstance(props, dict):
                node["required"] = list(props.keys())
                for prop_schema in props.values():
                    _visit(prop_schema)

        for key in ("$defs", "definitions"):
            defs = node.get(key)
            if isinstance(defs, dict):
                for def_schema in defs.values():
                    _visit(def_schema)

        if "items" in node:
            _visit(node["items"])

        for key in ("anyOf", "oneOf", "allOf"):
            variants = node.get(key)
            if isinstance(variants, list):
                for variant in variants:
                    _visit(variant)

    _visit(result)
    return result


def _extract_error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
            if err:
                return str(err)
    except ValueError:
        pass
    text = response.text.strip()
    return text[:300] if text else f"HTTP {response.status_code}"


class OpenAILLMClient(BaseLLMClient):
    """LLM client for OpenAI and any OpenAI-compatible Chat Completions API.

    Works with OpenAI directly as well as OpenRouter, Groq, DeepSeek, Ollama,
    vLLM, and LiteLLM by configuring `base_url`, `api_key`, and `model`.
    """

    provider_name = "openai"

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        provider_name: str = "openai",
        require_api_key: bool = True,
        temperature: float | None = 0.1,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        resolved_base_url = (base_url or DEFAULT_OPENAI_BASE_URL).rstrip("/")
        if require_api_key and not api_key:
            raise LLMConfigurationError(
                f"API key is required for LLM provider '{provider_name}'. "
                "Set LLM_API_KEY (or OPENAI_API_KEY) in your environment."
            )
        super().__init__(
            model=model,
            api_key=api_key,
            base_url=resolved_base_url,
            temperature=temperature,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
        )
        self.provider_name = provider_name
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds)
        )

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _build_payload(
        self,
        messages: list[LLMMessage],
        *,
        response_schema: type[BaseModel] | None,
        json_mode: bool,
        use_strict_schema: bool,
        temperature: float | None,
        max_tokens: int | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }

        effective_temp = self.temperature if temperature is None else temperature
        is_reasoning = _is_reasoning_model(self.model)

        if effective_temp is not None and not is_reasoning:
            payload["temperature"] = effective_temp

        if max_tokens is not None:
            if is_reasoning:
                payload["max_completion_tokens"] = max_tokens
            else:
                payload["max_tokens"] = max_tokens

        if response_schema is not None and use_strict_schema:
            strict_schema = _enforce_openai_strict_schema(
                response_schema.model_json_schema()
            )
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": response_schema.__name__,
                    "strict": True,
                    "schema": strict_schema,
                },
            }
        elif json_mode or response_schema is not None:
            payload["response_format"] = {"type": "json_object"}

        return payload

    async def _post_with_retries(
        self, url: str, payload: dict[str, Any]
    ) -> httpx.Response:
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = await self._client.post(
                    url,
                    headers=self._build_headers(),
                    json=payload,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise LLMProviderError(
                    f"Failed to reach {self.provider_name} API: {exc}"
                ) from exc

            if response.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                await asyncio.sleep(0.5 * (2**attempt))
                continue

            return response

        raise LLMProviderError(
            f"Failed to reach {self.provider_name} API: {last_error}"
        )

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        response_schema: type[BaseModel] | None = None,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResult:
        url = f"{self.base_url}/chat/completions"
        use_strict_schema = response_schema is not None

        payload = self._build_payload(
            messages,
            response_schema=response_schema,
            json_mode=json_mode,
            use_strict_schema=use_strict_schema,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        response = await self._post_with_retries(url, payload)

        # Graceful fallback for OpenAI-compatible gateways that don't support json_schema
        if response.status_code == 400 and use_strict_schema:
            err_msg = _extract_error_message(response).lower()
            if "response_format" in err_msg or "json_schema" in err_msg:
                fallback_payload = self._build_payload(
                    messages,
                    response_schema=response_schema,
                    json_mode=True,
                    use_strict_schema=False,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                response = await self._post_with_retries(url, fallback_payload)

        if response.status_code in (401, 403):
            raise LLMConfigurationError(
                f"Authentication failed for {self.provider_name}: "
                f"{_extract_error_message(response)}"
            )
        if response.status_code == 429:
            raise LLMRateLimitError(
                f"Rate limit exceeded for {self.provider_name}: "
                f"{_extract_error_message(response)}",
                status_code=429,
            )
        if response.status_code >= 400:
            raise LLMProviderError(
                f"{self.provider_name} API error ({response.status_code}): "
                f"{_extract_error_message(response)}",
                status_code=response.status_code,
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMResponseParseError(
                f"Invalid JSON body returned by {self.provider_name}"
            ) from exc

        choices = body.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise LLMResponseParseError(
                f"{self.provider_name} response contained no choices"
            )

        message = choices[0].get("message") or {}
        content = message.get("content")
        if content is None:
            refusal = message.get("refusal")
            raise LLMResponseParseError(
                f"{self.provider_name} returned empty content"
                + (f" (refusal: {refusal})" if refusal else "")
            )

        usage_raw = body.get("usage")
        usage = (
            LLMUsage(
                prompt_tokens=usage_raw.get("prompt_tokens"),
                completion_tokens=usage_raw.get("completion_tokens"),
                total_tokens=usage_raw.get("total_tokens"),
            )
            if isinstance(usage_raw, dict)
            else None
        )

        return LLMResult(
            content=str(content),
            model=str(body.get("model") or self.model),
            provider=self.provider_name,
            usage=usage,
            raw_response=body,
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
