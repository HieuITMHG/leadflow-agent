import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.scoring import (
    ScoringEngineMeta,
    ScoringLeadRequest,
    ScoringLeadResponse,
)
from app.services.llm.base import BaseLLMClient, LLMMessage
from app.utils.scorers import (
    ICPRules,
    compute_score_and_tier,
    extract_deterministic_facts,
    load_icp_rules,
)


class LLMLeadClassification(BaseModel):
    """Structured classification returned by the LLM against ICP categories."""

    company_size: str = Field(
        description="Exact key from allowed company.size categories, or 'unknown'."
    )
    company_geography: str = Field(
        description="Exact key from allowed company.geography categories, or 'unknown'."
    )
    company_field: str = Field(
        description="Exact key from allowed company.field categories, or 'unknown'."
    )
    contact_job_title: str = Field(
        description="Exact key from allowed contact.job_title categories, or 'unknown'."
    )
    intent: str = Field(
        description="Exact key from allowed intent categories, or 'unknown'."
    )
    reason: str = Field(
        description=(
            "Concise 2-4 sentence sales-ready explanation justifying the lead's ICP fit, "
            "referencing concrete signals from the lead (company size/field/region, role, "
            "email type, source, and buying intent)."
        )
    )


def _format_categories(weights: dict[str, int]) -> str:
    return ", ".join(f"{k} ({v}pts)" for k, v in weights.items())


def build_scoring_messages(
    lead: ScoringLeadRequest,
    rules: ICPRules,
    deterministic_facts: dict[str, Any],
) -> list[LLMMessage]:
    icp = rules.icp
    system_prompt = (
        "You are a senior B2B Revenue Operations and Lead Qualification analyst.\n"
        "Your job is to classify an incoming lead against our Ideal Customer Profile (ICP) "
        "rubric and write a concise, factual explanation (`reason`) for the sales team.\n\n"
        f"ICP Summary:\n{rules.description.strip()}\n\n"
        "Allowed categories and point weights (you MUST choose exact keys from these lists):\n"
        f"- company_size: {_format_categories(icp.company.size)}\n"
        f"- company_geography: {_format_categories(icp.company.geography)}\n"
        f"- company_field: {_format_categories(icp.company.field)}\n"
        f"- contact_job_title: {_format_categories(icp.contact.job_title)}\n"
        f"- intent: {_format_categories(icp.intent)}\n\n"
        "Classification rules:\n"
        "1. Return ONLY a valid JSON object matching the required schema.\n"
        "2. Use ONLY exact category keys listed above. If evidence is missing or genuinely "
        "unclear, return 'unknown' instead of guessing.\n"
        "3. Infer company_field from company name, website/domain, product_interest, and message "
        "when possible; otherwise 'unknown'.\n"
        "4. Normalize free-text job titles (including non-English titles like 'Giám đốc kinh doanh' "
        "-> 'head_of_sales', 'CTO' -> 'executive' or 'co_founder' if stated) to the closest key.\n"
        "5. Classify intent strictly based on message, booking_time, and product_interest:\n"
        "   - high_urgency_buy: ready to buy soon, explicit timeline/budget, urgent rollout.\n"
        "   - demo_or_pricing_request: explicitly asks for a demo, call, quote, or pricing.\n"
        "   - clear_pain_point: describes a concrete workflow/lead/sales problem to solve.\n"
        "   - general_inquiry: broad or exploratory question.\n"
        "   - low_or_unclear: vague, minimal, or empty intent.\n"
        "   - irrelevant_or_spam: spam, gibberish, job applicant, vendor pitch, or completely off-topic.\n"
        "6. Keep `reason` concise (2-4 sentences), factual, in English, and directly useful in a CRM/n8n alert. "
        "Do NOT invent facts not present in the lead payload."
    )

    lead_context = {
        "meta": lead.meta.model_dump(exclude_none=True),
        "contact": lead.contact.model_dump(exclude_none=True),
        "company": lead.company.model_dump(exclude_none=True),
        "intent": lead.intent.model_dump(exclude_none=True),
        "pre_resolved_signals": {
            "company_size_exact": deterministic_facts["exact_size"],
            "company_size_hint": deterministic_facts["coarse_size"],
            "company_geography": deterministic_facts["geography"],
            "company_field": deterministic_facts["exact_field"],
            "contact_is_free_email": deterministic_facts["is_free_email"],
            "source": deterministic_facts["source"],
        },
    }

    user_prompt = (
        "Classify the following lead according to the ICP rubric and explain the reasoning.\n"
        "Lead JSON:\n"
        f"{json.dumps(lead_context, ensure_ascii=False, indent=2)}"
    )

    return [
        LLMMessage(role="system", content=system_prompt),
        LLMMessage(role="user", content=user_prompt),
    ]


def _pick_size(
    deterministic_facts: dict[str, Any],
    ai_size: str,
    allowed_sizes: set[str],
) -> tuple[str, Literal["rule", "ai", "default"]]:
    exact = deterministic_facts["exact_size"]
    if exact:
        return str(exact), "rule"

    ai_norm = ai_size.strip().lower().replace(" ", "")
    if ai_norm in allowed_sizes and ai_norm != "unknown":
        return ai_norm, "ai"

    coarse = deterministic_facts["coarse_size"]
    if coarse:
        return str(coarse), "rule"

    return "unknown", "default"


def _pick_with_rule_priority(
    rule_value: str | None,
    ai_value: str,
    allowed: set[str],
) -> tuple[str, Literal["rule", "ai", "default"]]:
    if rule_value and rule_value in allowed:
        return rule_value, "rule"
    ai_norm = ai_value.strip().lower().replace(" ", "_")
    if ai_norm in allowed and ai_norm != "unknown":
        return ai_norm, "ai"
    return ("unknown" if "unknown" in allowed else "other"), "default"


async def score_lead(
    lead: ScoringLeadRequest,
    llm_client: BaseLLMClient,
    rules: ICPRules | None = None,
) -> ScoringLeadResponse:
    """Score a lead using ICP rules + provider-agnostic LLM classification & reasoning."""
    icp_rules = rules or load_icp_rules()
    facts = extract_deterministic_facts(lead, icp_rules)

    # Short-circuit invalid leads without wasting an LLM call
    if icp_rules.disqualifiers.require_valid_contact and lead.is_valid is False:
        size_val = facts["exact_size"] or facts["coarse_size"] or "unknown"
        geo_val = facts["geography"] or "unknown"
        field_val = facts["exact_field"] or "unknown"
        score_val, tier, disqualified, breakdown = compute_score_and_tier(
            company_size=(str(size_val), "rule" if size_val != "unknown" else "default"),
            company_geography=(str(geo_val), "rule" if geo_val != "unknown" else "default"),
            company_field=(str(field_val), "rule" if field_val != "unknown" else "default"),
            contact_job_title=("unknown", "default"),
            contact_is_free_email=(bool(facts["is_free_email"]), "rule"),
            source=(str(facts["source"]), "rule" if facts["source"] != "unknown" else "default"),
            intent=("unknown", "default"),
            rules=icp_rules,
            is_valid=False,
        )
        return ScoringLeadResponse(
            score=score_val,
            tier=tier,
            reason=(
                "Lead disqualified: contact failed validation "
                "(missing a valid email address and phone number)."
            ),
            breakdown=breakdown,
            scoring_meta=ScoringEngineMeta(
                provider=llm_client.provider_name,
                model=llm_client.model,
                max_score=icp_rules.max_score,
                icp_version=icp_rules.version,
                disqualified=disqualified,
            ),
            meta=lead.meta,
            contact=lead.contact,
            company=lead.company,
            intent=lead.intent,
        )

    messages = build_scoring_messages(lead, icp_rules, facts)
    classification, llm_result = await llm_client.generate_structured(
        messages,
        LLMLeadClassification,
    )

    icp = icp_rules.icp
    resolved_size = _pick_size(facts, classification.company_size, set(icp.company.size.keys()))
    resolved_geo = _pick_with_rule_priority(
        facts["geography"],
        classification.company_geography,
        set(icp.company.geography.keys()),
    )
    resolved_field = _pick_with_rule_priority(
        facts["exact_field"],
        classification.company_field,
        set(icp.company.field.keys()),
    )
    resolved_title = _pick_with_rule_priority(
        None,
        classification.contact_job_title,
        set(icp.contact.job_title.keys()),
    )
    resolved_intent = _pick_with_rule_priority(
        None,
        classification.intent,
        set(icp.intent.keys()),
    )
    resolved_source: tuple[str, Literal["rule", "ai", "default"]] = (
        str(facts["source"]),
        "rule" if facts["source"] != "unknown" else "default",
    )

    total_score, tier, disqualified, breakdown = compute_score_and_tier(
        company_size=resolved_size,
        company_geography=resolved_geo,
        company_field=resolved_field,
        contact_job_title=resolved_title,
        contact_is_free_email=(bool(facts["is_free_email"]), "rule"),
        source=resolved_source,
        intent=resolved_intent,
        rules=icp_rules,
        is_valid=lead.is_valid,
    )

    return ScoringLeadResponse(
        score=total_score,
        tier=tier,
        reason=classification.reason.strip(),
        breakdown=breakdown,
        scoring_meta=ScoringEngineMeta(
            provider=llm_result.provider,
            model=llm_result.model,
            max_score=icp_rules.max_score,
            icp_version=icp_rules.version,
            disqualified=disqualified,
        ),
        meta=lead.meta,
        contact=lead.contact,
        company=lead.company,
        intent=lead.intent,
    )
