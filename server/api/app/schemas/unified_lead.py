from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class LeadSource(StrEnum):
    WEB_FORM = "web_form"
    BOOKING = "booking"
    LEAD_ADS = "lead_ads"


class CompanySize(StrEnum):
    SOLO_SMALL = "1-20"
    SMALL_MEDIUM = "21-50"
    MEDIUM = "51-200"
    MID_MARKET = "201-500"
    ENTERPRISE = "500+"
    UNKNOWN = "unknown"


class LeadMeta(BaseModel):
    correlation_id: str
    idempotency_key: str
    source: LeadSource
    source_event_id: str | None = None
    submitted_at: str


class LeadContact(BaseModel):
    email: str | None = None
    phone: str | None = None
    full_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    job_title: str | None = None
    country: str | None = None
    is_free_email: bool = True


class LeadCompany(BaseModel):
    name: str | None = None
    website: str | None = None
    domain: str | None = None
    size: CompanySize = CompanySize.UNKNOWN


class LeadIntent(BaseModel):
    message: str | None = None
    booking_time: str | None = None
    timezone: str = "UTC"
    product_interest: str | None = None


class LeadAttribution(BaseModel):
    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None
    campaign_id: str | None = None
    page_url: str | None = None
    referrer: str | None = None


class UnifiedLead(BaseModel):
    """Canonical data model normalized across all lead ingestion sources."""

    is_valid: bool = Field(
        ...,
        description="True when lead has at least a valid email or E.164 phone number",
    )
    meta: LeadMeta
    contact: LeadContact
    company: LeadCompany
    intent: LeadIntent
    attribution: LeadAttribution
    raw_payload: dict[str, Any]