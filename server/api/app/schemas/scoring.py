from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


class ScoringMeta(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    correlation_id: str | None = None
    idempotency_key: str | None = None
    source: str | None = None
    source_event_id: str | None = None
    submitted_at: str | None = Field(
        default=None,
        validation_alias=AliasChoices("submitted_at", "summitted_at"),
    )

    @field_validator("correlation_id", mode="before")
    @classmethod
    def coerce_correlation_id(cls, value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None


class ScoringContact(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    email: str | None = None
    phone: str | None = None
    full_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    job_title: str | None = None
    country: str | None = None
    is_free_email: bool | None = None


class ScoringCompany(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: str | None = None
    website: str | None = None
    domain: str | None = None
    size: str | None = None
    field: str | None = Field(
        default=None,
        validation_alias=AliasChoices("field", "industry"),
    )


class ScoringIntent(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    message: str | None = None
    booking_time: str | None = None
    timezone: str | None = Field(
        default=None,
        validation_alias=AliasChoices("timezone", "time_zone"),
    )
    product_interest: str | None = None


class ScoringLeadRequest(BaseModel):
    """Input payload for `/v1/leads/score`.

    Accepts `UnifiedLead` payloads from `/v1/leads/normalize/*` directly,
    as well as custom n8n payloads with `meta`, `contact`, `company`, and `intent`.
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    is_valid: bool | None = None
    meta: ScoringMeta = Field(default_factory=ScoringMeta)
    contact: ScoringContact = Field(default_factory=ScoringContact)
    company: ScoringCompany = Field(default_factory=ScoringCompany)
    intent: ScoringIntent = Field(default_factory=ScoringIntent)


class CriterionScore(BaseModel):
    category: str
    points: int
    max_points: int
    source: Literal["rule", "ai", "default"]


class ScoreBreakdown(BaseModel):
    company_size: CriterionScore
    company_geography: CriterionScore
    company_field: CriterionScore
    contact_job_title: CriterionScore
    contact_is_free_email: CriterionScore
    source: CriterionScore
    intent: CriterionScore


class ScoringEngineMeta(BaseModel):
    provider: str
    model: str
    max_score: int = 100
    icp_version: str = "1.0"
    disqualified: bool = False


class ScoringLeadResponse(BaseModel):
    score: int = Field(..., ge=0, le=100)
    tier: str
    reason: str
    breakdown: ScoreBreakdown
    scoring_meta: ScoringEngineMeta

    meta: ScoringMeta
    contact: ScoringContact
    company: ScoringCompany
    intent: ScoringIntent
