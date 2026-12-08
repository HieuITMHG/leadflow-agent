import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from app.schemas.unified_lead import (
    LeadAttribution,
    LeadCompany,
    LeadContact,
    LeadIntent,
    LeadMeta,
    LeadSource,
    UnifiedLead,
)
from app.schemas.webform import WebFormInput
from app.settings import settings
from app.utils import cleaners


def _parse_utc_timestamp(raw_ts: str | None) -> datetime:
    if raw_ts:
        try:
            dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _build_idempotency_key(source: LeadSource, identifier: str, dt_utc: datetime) -> str:
    # 5-minute time bucket to deduplicate accidental double-submits and webhook retries
    bucket_minute = (dt_utc.minute // 5) * 5
    time_bucket = dt_utc.strftime(f"%Y-%m-%dT%H:{bucket_minute:02d}")
    seed = f"{source.value}|{identifier}|{time_bucket}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _build_unified_lead(
    *,
    source: LeadSource,
    flat_data: dict[str, Any],
    raw_payload: dict[str, Any],
    correlation_id: str | None = None,  
) -> UnifiedLead:
    email = cleaners.clean_email(flat_data.get("email"))
    website = cleaners.clean_url(flat_data.get("company_website"))
    domain = cleaners.extract_domain(website, email)
    tz = cleaners.clean_text(flat_data.get("timezone")) or "UTC"
    country_code = cleaners.clean_text(flat_data.get("country"))

    region = cleaners.infer_region(
        country=country_code,
        timezone=tz,
        domain=domain,
        fallback=settings.default_phone_region,
    )
    phone = cleaners.clean_phone(flat_data.get("phone"), default_region=region)

    full_name = cleaners.format_person_name(flat_data.get("full_name"))
    first_name, last_name = cleaners.split_full_name(full_name)

    submitted_dt = _parse_utc_timestamp(cleaners.clean_text(flat_data.get("submitted_at")))
    source_event_id = cleaners.clean_text(flat_data.get("source_event_id"))
    resolved_correlation_id = (
        cleaners.clean_text(correlation_id) or f"req_{uuid.uuid4().hex[:12]}"
    )

    dedup_identifier = source_event_id or email or phone or "unknown"
    idempotency_key = _build_idempotency_key(source, dedup_identifier, submitted_dt)

    return UnifiedLead(
        is_valid=bool(email or phone),
        meta=LeadMeta(
            correlation_id=resolved_correlation_id,
            idempotency_key=idempotency_key,
            source=source,
            source_event_id=source_event_id,
            submitted_at=submitted_dt.isoformat(),
        ),
        contact=LeadContact(
            email=email,
            phone=phone,
            full_name=full_name,
            first_name=first_name,
            last_name=last_name,
            job_title=cleaners.clean_text(flat_data.get("job_title")),
            country=region if (country_code or region) else None,
            is_free_email=cleaners.is_free_email(email),
        ),
        company=LeadCompany(
            name=cleaners.clean_text(flat_data.get("company_name")),
            website=website,
            domain=domain,
            size=cleaners.normalize_company_size(flat_data.get("company_size")),
        ),
        intent=LeadIntent(
            message=cleaners.clean_text(flat_data.get("message")),
            booking_time=cleaners.clean_text(flat_data.get("booking_time")),
            timezone=tz,
            product_interest=cleaners.clean_text(flat_data.get("product_interest")),
        ),
        attribution=LeadAttribution(
            utm_source=(cleaners.clean_text(flat_data.get("utm_source")) or "").lower() or None,
            utm_medium=(cleaners.clean_text(flat_data.get("utm_medium")) or "").lower() or None,
            utm_campaign=(cleaners.clean_text(flat_data.get("utm_campaign")) or "").lower() or None,
            campaign_id=cleaners.clean_text(flat_data.get("campaign_id")),
            page_url=cleaners.clean_url(flat_data.get("page_url")),
            referrer=cleaners.clean_url(flat_data.get("referrer")),
        ),
        raw_payload=raw_payload,
    )


def normalize_webform(
    payload: WebFormInput,
    correlation_id: str | None = None,
) -> UnifiedLead:
    flat_data = {
        "source_event_id": payload.metadata.event_id,
        "submitted_at": payload.metadata.submitted_at,
        "email": payload.contact.email,
        "phone": payload.contact.phone,
        "full_name": payload.contact.name,
        "job_title": payload.contact.job_title,
        "country": payload.contact.country,
        "company_name": payload.company.name,
        "company_website": payload.company.website,
        "company_size": payload.company.size,
        "message": payload.message,
        "booking_time": None,
        "timezone": payload.metadata.timezone,
        "product_interest": payload.product_interest,
        "utm_source": payload.metadata.utm_source,
        "utm_medium": payload.metadata.utm_medium,
        "utm_campaign": payload.metadata.utm_campaign,
        "campaign_id": None,
        "page_url": payload.metadata.page_url,
        "referrer": payload.metadata.referrer,
    }

    return _build_unified_lead(
        source=LeadSource.WEB_FORM,
        flat_data=flat_data,
        raw_payload=payload.to_raw_dict(),
        correlation_id=correlation_id,
    )