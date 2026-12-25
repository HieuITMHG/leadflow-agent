from pydantic import BaseModel

class ScoringMeta(BaseModel):
    correlation_id: int
    idempotency_key: str
    source: str
    source_event_id: str | None = None
    summitted_at: str | None = None

class ScoringContact(BaseModel):
    email: str | None = None
    phone: str| None = None
    full_name: str | None = None
    job_title: str | None = None
    country: str | None = None
    is_free_email: bool | None = None

class ScoringCompany(BaseModel):
    name: str | None = None
    website: str | None = None
    domain: str | None = None
    size: str | None = None

class ScoringIntent(BaseModel):
    message: str | None = None
    booking_time: str | None = None
    time_zone: str | None = None
    product_interest: str | None = None

class ScoringLeadRequest(BaseModel):
    is_valid: bool | None = None
    meta: ScoringMeta
    contact: ScoringContact
    company: ScoringCompany
    intent: ScoringIntent


class ScoringLeadResponse(BaseModel):
    score: int
    reason: str

    meta: ScoringMeta
    contact: ScoringContact
    company: ScoringCompany
    intent: ScoringIntent
