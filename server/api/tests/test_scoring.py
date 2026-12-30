import json
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from app.main import app
from app.schemas.scoring import ScoringLeadRequest
from app.services.llm import (
    BaseLLMClient,
    LLMConfigurationError,
    LLMMessage,
    LLMRateLimitError,
    LLMResponseParseError,
    LLMResult,
    OpenAILLMClient,
    create_llm_client,
    get_llm_client,
    register_llm_provider,
)
from app.services.scorer import LLMLeadClassification, score_lead
from app.settings import Settings, settings
from app.utils.scorers import (
    load_icp_rules,
    resolve_company_size,
    resolve_geography,
    resolve_source,
)


class StubLLMClient(BaseLLMClient):
    provider_name = "stub"

    def __init__(self, payload: dict[str, Any], model: str = "stub-model") -> None:
        super().__init__(model=model)
        self._payload = payload
        self.calls: list[list[LLMMessage]] = []

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        response_schema=None,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResult:
        self.calls.append(messages)
        return LLMResult(
            content=json.dumps(self._payload),
            model=self.model,
            provider=self.provider_name,
        )


def test_load_icp_rules_valid():
    load_icp_rules.cache_clear()
    rules = load_icp_rules()
    assert rules.max_score == 100
    assert rules.tiers["hot"] == 75
    assert rules.tiers["warm"] == 45
    assert rules.tiers["cold"] == 20

    max_sum = (
        max(rules.icp.company.size.values())
        + max(rules.icp.company.geography.values())
        + max(rules.icp.company.field.values())
        + max(rules.icp.contact.job_title.values())
        + max(rules.icp.contact.is_free_email.values())
        + max(rules.icp.source.values())
        + max(rules.icp.intent.values())
    )
    assert max_sum == rules.max_score


def test_deterministic_resolvers():
    rules = load_icp_rules()
    allowed_sizes = set(rules.icp.company.size.keys())

    assert resolve_company_size("50-100", allowed_sizes) == ("50-100", None)
    assert resolve_company_size("75 employees", allowed_sizes) == ("50-100", None)
    assert resolve_company_size("51-200", allowed_sizes) == (None, "50-100")
    assert resolve_company_size("21-50", allowed_sizes) == ("20-49", None)
    assert resolve_company_size("500+", allowed_sizes) == (">500", None)
    assert resolve_company_size("unknown", allowed_sizes) == (None, None)

    assert resolve_geography(country="VN", timezone=None, domain=None, phone=None) == "vietnam"
    assert (
        resolve_geography(country=None, timezone="Asia/Singapore", domain=None, phone=None)
        == "singapore"
    )
    assert (
        resolve_geography(country=None, timezone="UTC", domain="acme.jp", phone=None)
        == "japan"
    )
    assert (
        resolve_geography(country=None, timezone="UTC", domain=None, phone="+66812345678")
        == "thailand"
    )
    assert (
        resolve_geography(country="US", timezone=None, domain=None, phone=None)
        == "outside_asia"
    )

    assert resolve_source("web_form") == "webform"
    assert resolve_source("booking") == "booking_land"
    assert resolve_source("lead_ads") == "ads"
    assert resolve_source(None, booking_time="2026-12-31T10:00:00Z") == "booking_land"


@pytest.mark.anyio
async def test_openai_client_structured_output_and_headers():
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini-2024-07-18",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "company_size": "50-100",
                                    "company_geography": "vietnam",
                                    "company_field": "saas",
                                    "contact_job_title": "ceo",
                                    "intent": "high_urgency_buy",
                                    "reason": "CEO of a 70-person Vietnamese SaaS company ready to buy.",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenAILLMClient(
            model="gpt-4o-mini",
            api_key="test-key",
            http_client=http_client,
        )
        parsed, result = await client.generate_structured(
            [LLMMessage(role="user", content="Score this lead")],
            LLMLeadClassification,
        )

    assert captured["url"] == "https://api.openai.com/v1/chat/completions"
    assert captured["auth"] == "Bearer test-key"
    assert captured["body"]["response_format"]["type"] == "json_schema"
    assert captured["body"]["response_format"]["json_schema"]["strict"] is True
    assert parsed.company_field == "saas"
    assert parsed.contact_job_title == "ceo"
    assert result.provider == "openai"
    assert result.usage is not None and result.usage.total_tokens == 140


@pytest.mark.anyio
async def test_openai_client_falls_back_to_json_object():
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        body = json.loads(request.content.decode("utf-8"))
        if body["response_format"]["type"] == "json_schema":
            return httpx.Response(
                400,
                json={"error": {"message": "json_schema response_format is not supported"}},
            )
        return httpx.Response(
            200,
            json={
                "model": "custom-model",
                "choices": [
                    {
                        "message": {
                            "content": "```json\n"
                            + json.dumps(
                                {
                                    "company_size": "unknown",
                                    "company_geography": "singapore",
                                    "company_field": "fintech",
                                    "contact_job_title": "head_of_sales",
                                    "intent": "demo_or_pricing_request",
                                    "reason": "Head of Sales in Singapore requesting a demo.",
                                }
                            )
                            + "\n```"
                        }
                    }
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenAILLMClient(
            model="custom-model",
            api_key="test-key",
            base_url="https://compat.example/v1",
            provider_name="openai_compatible",
            http_client=http_client,
        )
        parsed, _ = await client.generate_structured(
            [LLMMessage(role="user", content="Score")],
            LLMLeadClassification,
        )

    assert attempts == 2
    assert parsed.company_field == "fintech"


@pytest.mark.anyio
async def test_openai_client_error_mapping():
    def auth_error(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid API key"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(auth_error)) as http_client:
        client = OpenAILLMClient(model="gpt-4o-mini", api_key="bad", http_client=http_client)
        with pytest.raises(LLMConfigurationError):
            await client.complete([LLMMessage(role="user", content="hi")])

    def rate_limit(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Rate limit exceeded"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(rate_limit)) as http_client:
        client = OpenAILLMClient(
            model="gpt-4o-mini", api_key="ok", max_retries=0, http_client=http_client
        )
        with pytest.raises(LLMRateLimitError):
            await client.complete([LLMMessage(role="user", content="hi")])

    def bad_json(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not json at all"}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_json)) as http_client:
        client = OpenAILLMClient(model="gpt-4o-mini", api_key="ok", http_client=http_client)
        with pytest.raises(LLMResponseParseError):
            await client.generate_structured(
                [LLMMessage(role="user", content="hi")],
                LLMLeadClassification,
            )


def test_provider_factory_and_custom_registration():
    cfg = Settings(llm_provider="openai", llm_api_key="sk-test", llm_model="gpt-4o-mini")
    client = create_llm_client(cfg)
    assert isinstance(client, OpenAILLMClient)
    assert client.base_url == "https://api.openai.com/v1"

    openrouter_cfg = Settings(
        llm_provider="openrouter",
        llm_api_key="or-test",
        llm_model="anthropic/claude-3.7-sonnet",
    )
    or_client = create_llm_client(openrouter_cfg)
    assert or_client.base_url == "https://openrouter.ai/api/v1"
    assert or_client.provider_name == "openrouter"

    register_llm_provider("custom_stub", lambda c: StubLLMClient({}, model=c.llm_model))
    custom_client = create_llm_client(Settings(llm_provider="custom_stub", llm_model="my-v1"))
    assert isinstance(custom_client, StubLLMClient)
    assert custom_client.model == "my-v1"


@pytest.mark.anyio
async def test_score_lead_service_hot_lead_and_disqualified():
    stub = StubLLMClient(
        {
            "company_size": "50-100",
            "company_geography": "vietnam",
            "company_field": "saas",
            "contact_job_title": "ceo",
            "intent": "high_urgency_buy",
            "reason": "Strong ICP fit: CEO at a 70-person Vietnamese SaaS company requesting an immediate rollout.",
        }
    )
    lead = ScoringLeadRequest(
        is_valid=True,
        meta={
            "correlation_id": "req_hot123",
            "idempotency_key": "idem_1",
            "source": "booking",
            "submitted_at": "2026-12-30T03:00:00Z",
        },
        contact={
            "email": "ceo@acmesaas.vn",
            "phone": "+84901234567",
            "full_name": "Nguyen Van A",
            "job_title": "CEO & Co-Founder",
            "country": "VN",
            "is_free_email": False,
        },
        company={
            "name": "Acme SaaS",
            "website": "https://acmesaas.vn",
            "domain": "acmesaas.vn",
            "size": "51-200",
        },
        intent={
            "message": "We have 70 employees and need to buy lead automation this month.",
            "booking_time": "2026-12-31T09:00:00+07:00",
            "timezone": "Asia/Ho_Chi_Minh",
            "product_interest": "LeadFlow Pro",
        },
    )

    result = await score_lead(lead, llm_client=stub)
    # 20 (50-100) + 10 (vietnam) + 15 (saas) + 20 (ceo) + 5 (work email) + 10 (booking_land) + 20 (high_urgency_buy) = 100
    assert result.score == 100
    assert result.tier == "hot"
    assert result.scoring_meta.disqualified is False
    assert "Vietnamese SaaS" in result.reason
    assert len(stub.calls) == 1

    # Invalid contact should short-circuit without calling LLM
    stub.calls.clear()
    invalid_lead = ScoringLeadRequest(is_valid=False)
    invalid_res = await score_lead(invalid_lead, llm_client=stub)
    assert invalid_res.score == 0
    assert invalid_res.tier == "disqualified"
    assert invalid_res.scoring_meta.disqualified is True
    assert len(stub.calls) == 0


def test_score_endpoint_with_n8n_payloads():
    stub = StubLLMClient(
        {
            "company_size": "20-49",
            "company_geography": "singapore",
            "company_field": "it_services",
            "contact_job_title": "head_of_sales",
            "intent": "demo_or_pricing_request",
            "reason": "Qualified fit: Head of Sales at a Singapore IT services firm requesting pricing.",
        },
        model="gpt-4o-mini",
    )

    async def override_llm_client():
        yield stub

    app.dependency_overrides[get_llm_client] = override_llm_client
    client = TestClient(app)

    try:
        # Test legacy/custom n8n field names (int correlation_id, summitted_at, time_zone)
        resp = client.post(
            "/v1/leads/score",
            headers={
                "X-Internal-Token": settings.internal_api_token,
                "X-Correlation-Id": "corr_n8n_001",
            },
            json={
                "is_valid": True,
                "meta": {
                    "correlation_id": 12345,
                    "idempotency_key": "key_abc",
                    "source": "web_form",
                    "summitted_at": "2026-12-30T03:00:00Z",
                },
                "contact": {
                    "email": "sales@cloudops.sg",
                    "full_name": "Alex Tan",
                    "job_title": "Head of Sales",
                    "country": "SG",
                    "is_free_email": False,
                },
                "company": {
                    "name": "CloudOps SG",
                    "domain": "cloudops.sg",
                    "size": "21-50",
                },
                "intent": {
                    "message": "Can we schedule a product demo and review pricing?",
                    "time_zone": "Asia/Singapore",
                },
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["meta"]["correlation_id"] == "corr_n8n_001"
        data = body["data"]
        # 14 (20-49) + 10 (singapore) + 12 (it_services) + 20 (head_of_sales) + 5 (work email) + 6 (webform) + 16 (demo) = 83
        assert data["score"] == 83
        assert data["tier"] == "hot"
        assert "Singapore IT services" in data["reason"]
        assert data["breakdown"]["company_size"]["points"] == 14
        assert data["breakdown"]["source"]["category"] == "webform"
        assert data["meta"]["submitted_at"] == "2026-12-30T03:00:00Z"
        assert data["intent"]["timezone"] == "Asia/Singapore"
    finally:
        app.dependency_overrides.clear()


def test_score_endpoint_missing_api_key_returns_503():
    async def failing_llm_client():
        raise LLMConfigurationError("API key is required")
        yield  # pragma: no cover

    app.dependency_overrides[get_llm_client] = failing_llm_client
    client = TestClient(app)

    try:
        resp = client.post(
            "/v1/leads/score",
            headers={"X-Internal-Token": settings.internal_api_token},
            json={"is_valid": True},
        )
        assert resp.status_code == 503
        body = resp.json()
        assert body["success"] is False
        assert body["error"]["code"] == "LLM_CONFIGURATION_ERROR"
    finally:
        app.dependency_overrides.clear()


def test_normalize_to_score_pipeline_for_n8n():
    stub = StubLLMClient(
        {
            "company_size": "50-100",
            "company_geography": "vietnam",
            "company_field": "saas",
            "contact_job_title": "founder",
            "intent": "clear_pain_point",
            "reason": "Founder at a SaaS company in Vietnam describing manual lead routing pain.",
        }
    )

    async def override_llm_client():
        yield stub

    app.dependency_overrides[get_llm_client] = override_llm_client
    client = TestClient(app)
    headers = {
        "X-Internal-Token": settings.internal_api_token,
        "X-Correlation-Id": "corr_pipe_1",
    }

    try:
        norm_resp = client.post(
            "/v1/leads/normalize/webform",
            headers=headers,
            json={
                "contact": {
                    "name": "le minh",
                    "email": "minh@saasflow.vn",
                    "phone": "+84909123456",
                    "jobTitle": "Founder",
                    "country": "VN",
                },
                "company": {
                    "name": "SaaSFlow",
                    "website": "saasflow.vn",
                    "size": "51-200",
                },
                "message": "Our team of 65 struggles with slow lead handoff to sales.",
                "productInterest": "Lead Scoring",
                "metadata": {"timezone": "Asia/Ho_Chi_Minh"},
            },
        )
        assert norm_resp.status_code == 200
        unified_lead = norm_resp.json()["data"]

        score_resp = client.post(
            "/v1/leads/score",
            headers=headers,
            json=unified_lead,
        )
        assert score_resp.status_code == 200
        scored = score_resp.json()["data"]
        # 20 (50-100) + 10 (vietnam) + 15 (saas) + 20 (founder) + 5 (work email) + 6 (webform) + 12 (clear_pain_point) = 88
        assert scored["score"] == 88
        assert scored["tier"] == "hot"
        assert "manual lead routing" in scored["reason"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_spam_intent_disqualifies_and_reasoning_model_omits_temperature():
    stub = StubLLMClient(
        {
            "company_size": "unknown",
            "company_geography": "vietnam",
            "company_field": "other",
            "contact_job_title": "unknown",
            "intent": "irrelevant_or_spam",
            "reason": "Disqualified: unsolicited SEO link-building pitch unrelated to our product.",
        }
    )
    res = await score_lead(
        ScoringLeadRequest(
            is_valid=True,
            contact={"email": "promo@spam.vn", "country": "VN", "is_free_email": False},
            intent={"message": "Buy 10,000 backlinks cheap!"},
        ),
        llm_client=stub,
    )
    assert res.score == 0
    assert res.tier == "disqualified"
    assert res.scoring_meta.disqualified is True
    assert "unsolicited SEO" in res.reason

    captured_body: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"model": "gpt-5-mini", "choices": [{"message": {"content": "{}"}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OpenAILLMClient(
            model="gpt-5-mini",
            api_key="test-key",
            temperature=0.2,
            http_client=http_client,
        )
        await client.complete([LLMMessage(role="user", content="hi")], max_tokens=200)

    assert "temperature" not in captured_body
    assert captured_body["max_completion_tokens"] == 200
    assert "max_tokens" not in captured_body


def test_score_endpoint_requires_internal_token():
    client = TestClient(app)
    resp = client.post("/v1/leads/score", json={})
    assert resp.status_code == 401
