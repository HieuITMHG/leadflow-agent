from functools import lru_cache
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, Field
import yaml

from app.schemas.scoring import CriterionScore, ScoreBreakdown, ScoringLeadRequest
from app.settings import settings
from app.utils import cleaners


class ICPCompanyRules(BaseModel):
    size: dict[str, int]
    geography: dict[str, int]
    field: dict[str, int]


class ICPContactRules(BaseModel):
    job_title: dict[str, int]
    is_free_email: dict[bool, int]


class ICPDisqualifiers(BaseModel):
    require_valid_contact: bool = True
    spam_intents: list[str] = Field(default_factory=lambda: ["irrelevant_or_spam"])


class ICPCriteria(BaseModel):
    company: ICPCompanyRules
    contact: ICPContactRules
    source: dict[str, int]
    intent: dict[str, int]


class ICPRules(BaseModel):
    version: str = "1.0"
    max_score: int = 100
    description: str = ""
    tiers: dict[str, int] = Field(
        default_factory=lambda: {
            "hot": 75,
            "warm": 45,
            "cold": 20,
            "disqualified": 0,
        }
    )
    disqualifiers: ICPDisqualifiers = Field(default_factory=ICPDisqualifiers)
    icp: ICPCriteria


SOURCE_ALIASES: dict[str, str] = {
    "booking_land": "booking_land",
    "booking": "booking_land",
    "calendly": "booking_land",
    "cal": "booking_land",
    "meeting": "booking_land",
    "demo_booking": "booking_land",
    "webform": "webform",
    "web_form": "webform",
    "website": "webform",
    "contact_form": "webform",
    "landing_page": "webform",
    "ads": "ads",
    "lead_ads": "ads",
    "facebook_ads": "ads",
    "meta_ads": "ads",
    "google_ads": "ads",
    "linkedin_ads": "ads",
    "paid_ads": "ads",
}

# Coarse UnifiedLead CompanySize buckets -> best fallback ICP bucket
COARSE_SIZE_FALLBACK: dict[str, str] = {
    "1-20": "11-19",
    "21-50": "20-49",
    "51-200": "50-100",
    "201-500": "251-500",
    "500+": ">500",
    "501-1000": ">500",
    "1000+": ">500",
    "enterprise": ">500",
}

COUNTRY_TO_GEOGRAPHY: dict[str, str] = {
    # Primary SEA targets
    "vn": "vietnam",
    "vietnam": "vietnam",
    "viet nam": "vietnam",
    "sg": "singapore",
    "singapore": "singapore",
    "th": "thailand",
    "thailand": "thailand",
    "id": "indonesia",
    "indonesia": "indonesia",
    "my": "malaysia",
    "malaysia": "malaysia",
    "ph": "philippines",
    "philippines": "philippines",
    # Secondary Asia targets
    "jp": "japan",
    "japan": "japan",
    "kr": "south_korea",
    "south korea": "south_korea",
    "south_korea": "south_korea",
    "korea": "south_korea",
    "in": "india",
    "india": "india",
    # Other Asia
    "tw": "other_asia",
    "taiwan": "other_asia",
    "hk": "other_asia",
    "hong kong": "other_asia",
    "cn": "other_asia",
    "china": "other_asia",
    "kh": "other_asia",
    "cambodia": "other_asia",
    "la": "other_asia",
    "laos": "other_asia",
    "mm": "other_asia",
    "myanmar": "other_asia",
    "bn": "other_asia",
    "brunei": "other_asia",
    "bd": "other_asia",
    "bangladesh": "other_asia",
    "pk": "other_asia",
    "pakistan": "other_asia",
    "lk": "other_asia",
    "sri lanka": "other_asia",
    "np": "other_asia",
    "nepal": "other_asia",
    "ae": "other_asia",
    "uae": "other_asia",
    "united arab emirates": "other_asia",
    "sa": "other_asia",
    "saudi arabia": "other_asia",
    "il": "other_asia",
    "israel": "other_asia",
    "qa": "other_asia",
    "qatar": "other_asia",
    # Outside Asia
    "us": "outside_asia",
    "usa": "outside_asia",
    "united states": "outside_asia",
    "ca": "outside_asia",
    "canada": "outside_asia",
    "gb": "outside_asia",
    "uk": "outside_asia",
    "united kingdom": "outside_asia",
    "au": "outside_asia",
    "australia": "outside_asia",
    "nz": "outside_asia",
    "new zealand": "outside_asia",
    "de": "outside_asia",
    "germany": "outside_asia",
    "fr": "outside_asia",
    "france": "outside_asia",
    "nl": "outside_asia",
    "netherlands": "outside_asia",
    "es": "outside_asia",
    "spain": "outside_asia",
    "it": "outside_asia",
    "italy": "outside_asia",
    "ch": "outside_asia",
    "switzerland": "outside_asia",
    "se": "outside_asia",
    "sweden": "outside_asia",
    "ie": "outside_asia",
    "ireland": "outside_asia",
    "br": "outside_asia",
    "brazil": "outside_asia",
    "mx": "outside_asia",
    "mexico": "outside_asia",
    "za": "outside_asia",
    "south africa": "outside_asia",
}

TIMEZONE_TO_GEOGRAPHY: dict[str, str] = {
    "asia/ho_chi_minh": "vietnam",
    "asia/saigon": "vietnam",
    "asia/hanoi": "vietnam",
    "asia/singapore": "singapore",
    "asia/bangkok": "thailand",
    "asia/jakarta": "indonesia",
    "asia/makassar": "indonesia",
    "asia/jayapura": "indonesia",
    "asia/kuala_lumpur": "malaysia",
    "asia/kuching": "malaysia",
    "asia/manila": "philippines",
    "asia/tokyo": "japan",
    "asia/seoul": "south_korea",
    "asia/kolkata": "india",
    "asia/calcutta": "india",
}

CCTLD_TO_GEOGRAPHY: dict[str, str] = {
    ".vn": "vietnam",
    ".sg": "singapore",
    ".th": "thailand",
    ".id": "indonesia",
    ".my": "malaysia",
    ".ph": "philippines",
    ".jp": "japan",
    ".kr": "south_korea",
    ".in": "india",
    ".tw": "other_asia",
    ".hk": "other_asia",
    ".cn": "other_asia",
    ".ae": "other_asia",
    ".us": "outside_asia",
    ".ca": "outside_asia",
    ".uk": "outside_asia",
    ".co.uk": "outside_asia",
    ".au": "outside_asia",
    ".nz": "outside_asia",
    ".de": "outside_asia",
    ".fr": "outside_asia",
    ".nl": "outside_asia",
    ".eu": "outside_asia",
    ".br": "outside_asia",
}

PHONE_PREFIX_TO_GEOGRAPHY: dict[str, str] = {
    "+84": "vietnam",
    "+65": "singapore",
    "+66": "thailand",
    "+62": "indonesia",
    "+60": "malaysia",
    "+63": "philippines",
    "+81": "japan",
    "+82": "south_korea",
    "+91": "india",
}


def resolve_icp_rules_path(yml_path: str | Path | None = None) -> Path:
    if yml_path is not None:
        return Path(yml_path)
    configured = Path(settings.icp_rules_path)
    if configured.exists():
        return configured
    fallback = Path(__file__).resolve().parents[2] / "icp_rules.yml"
    return fallback


@lru_cache(maxsize=4)
def load_icp_rules(yml_path: str | None = None) -> ICPRules:
    path = resolve_icp_rules_path(yml_path)
    if not path.exists():
        raise FileNotFoundError(f"ICP rules file not found at: {path}")
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.load(fh, Loader=yaml.SafeLoader)
    if not isinstance(raw, dict):
        raise ValueError(f"ICP rules file must contain a YAML mapping: {path}")
    return ICPRules.model_validate(raw)


def bucket_employee_count(count: int) -> str:
    if count <= 10:
        return "1-10"
    if count <= 19:
        return "11-19"
    if count <= 49:
        return "20-49"
    if count <= 100:
        return "50-100"
    if count <= 250:
        return "101-250"
    if count <= 500:
        return "251-500"
    return ">500"


def resolve_company_size(
    raw_size: str | None,
    allowed_keys: set[str],
) -> tuple[str | None, str | None]:
    """Return `(exact_bucket, coarse_fallback_bucket)`.

    - `exact_bucket` is set when `raw_size` maps unambiguously to an ICP key.
    - `coarse_fallback_bucket` is set when `raw_size` is a broader bucket (e.g. "51-200")
      that the LLM may refine if the lead's message mentions exact headcount.
    """
    cleaned = cleaners.clean_text(raw_size)
    if not cleaned:
        return None, None

    normalized = cleaned.lower().replace(" ", "")
    if normalized in allowed_keys and normalized != "unknown":
        return normalized, None

    if normalized in ("unknown", "n/a", "none", "null"):
        return None, None

    if normalized in (">500", "500+", "501+", "1000+", "enterprise"):
        return ">500", None

    # Exact integer (e.g. "75", "75 employees")
    num_match = re.fullmatch(r"(\d+)(?:employees|people|staff|persons)?", normalized)
    if num_match:
        return bucket_employee_count(int(num_match.group(1))), None

    if normalized in COARSE_SIZE_FALLBACK:
        fallback = COARSE_SIZE_FALLBACK[normalized]
        if normalized in ("21-50", "500+", "501-1000", "1000+", "enterprise"):
            return fallback, None
        return None, fallback

    return None, None


def resolve_geography(
    *,
    country: str | None,
    timezone: str | None,
    domain: str | None,
    phone: str | None,
) -> str | None:
    cleaned_country = cleaners.clean_text(country)
    if cleaned_country:
        key = cleaned_country.lower().replace("-", "_")
        if key in COUNTRY_TO_GEOGRAPHY:
            return COUNTRY_TO_GEOGRAPHY[key]
        key_spaced = cleaned_country.lower()
        if key_spaced in COUNTRY_TO_GEOGRAPHY:
            return COUNTRY_TO_GEOGRAPHY[key_spaced]

    cleaned_tz = cleaners.clean_text(timezone)
    if cleaned_tz:
        tz_lower = cleaned_tz.lower()
        if tz_lower in TIMEZONE_TO_GEOGRAPHY:
            return TIMEZONE_TO_GEOGRAPHY[tz_lower]
        if tz_lower.startswith("asia/"):
            return "other_asia"
        if tz_lower.startswith(("america/", "europe/", "africa/", "australia/", "pacific/")):
            return "outside_asia"

    cleaned_domain = (cleaners.clean_text(domain) or "").lower()
    if cleaned_domain:
        for suffix, geo in sorted(CCTLD_TO_GEOGRAPHY.items(), key=lambda x: -len(x[0])):
            if cleaned_domain.endswith(suffix):
                return geo

    cleaned_phone = (cleaners.clean_text(phone) or "").replace(" ", "")
    if cleaned_phone.startswith("+"):
        for prefix, geo in sorted(PHONE_PREFIX_TO_GEOGRAPHY.items(), key=lambda x: -len(x[0])):
            if cleaned_phone.startswith(prefix):
                return geo

    return None


def resolve_source(raw_source: str | None, booking_time: str | None = None) -> str:
    cleaned = cleaners.clean_text(raw_source)
    if cleaned:
        normalized = cleaned.lower().replace("-", "_").replace(" ", "_")
        if normalized in SOURCE_ALIASES:
            return SOURCE_ALIASES[normalized]
    if cleaners.clean_text(booking_time):
        return "booking_land"
    return "unknown"


def resolve_is_free_email(is_free_email: bool | None, email: str | None) -> bool:
    if is_free_email is not None:
        return bool(is_free_email)
    cleaned_email = cleaners.clean_email(email)
    return cleaners.is_free_email(cleaned_email)


def resolve_tier(score: int, rules: ICPRules, disqualified: bool = False) -> str:
    if disqualified:
        return "disqualified"
    ordered = sorted(rules.tiers.items(), key=lambda item: item[1], reverse=True)
    for tier_name, min_score in ordered:
        if score >= min_score:
            return tier_name
    return "disqualified"


def _normalize_category(value: str | None, table: dict[str, int]) -> str:
    if not value:
        return "unknown" if "unknown" in table else next(iter(table))
    cleaned = value.strip().lower().replace(" ", "_")
    if cleaned in table:
        return cleaned
    if value.strip() in table:
        return value.strip()
    return "unknown" if "unknown" in table else "other" if "other" in table else next(iter(table))


def compute_score_and_tier(
    *,
    company_size: tuple[str, Literal["rule", "ai", "default"]],
    company_geography: tuple[str, Literal["rule", "ai", "default"]],
    company_field: tuple[str, Literal["rule", "ai", "default"]],
    contact_job_title: tuple[str, Literal["rule", "ai", "default"]],
    contact_is_free_email: tuple[bool, Literal["rule", "ai", "default"]],
    source: tuple[str, Literal["rule", "ai", "default"]],
    intent: tuple[str, Literal["rule", "ai", "default"]],
    rules: ICPRules,
    is_valid: bool | None = None,
) -> tuple[int, str, bool, ScoreBreakdown]:
    icp = rules.icp

    size_key = _normalize_category(company_size[0], icp.company.size)
    geo_key = _normalize_category(company_geography[0], icp.company.geography)
    field_key = _normalize_category(company_field[0], icp.company.field)
    title_key = _normalize_category(contact_job_title[0], icp.contact.job_title)
    email_bool = bool(contact_is_free_email[0])
    source_key = _normalize_category(source[0], icp.source)
    intent_key = _normalize_category(intent[0], icp.intent)

    size_pts = icp.company.size.get(size_key, 0)
    geo_pts = icp.company.geography.get(geo_key, 0)
    field_pts = icp.company.field.get(field_key, 0)
    title_pts = icp.contact.job_title.get(title_key, 0)
    email_pts = icp.contact.is_free_email.get(email_bool, 0)
    source_pts = icp.source.get(source_key, 0)
    intent_pts = icp.intent.get(intent_key, 0)

    breakdown = ScoreBreakdown(
        company_size=CriterionScore(
            category=size_key,
            points=size_pts,
            max_points=max(icp.company.size.values(), default=0),
            source=company_size[1],
        ),
        company_geography=CriterionScore(
            category=geo_key,
            points=geo_pts,
            max_points=max(icp.company.geography.values(), default=0),
            source=company_geography[1],
        ),
        company_field=CriterionScore(
            category=field_key,
            points=field_pts,
            max_points=max(icp.company.field.values(), default=0),
            source=company_field[1],
        ),
        contact_job_title=CriterionScore(
            category=title_key,
            points=title_pts,
            max_points=max(icp.contact.job_title.values(), default=0),
            source=contact_job_title[1],
        ),
        contact_is_free_email=CriterionScore(
            category=str(email_bool).lower(),
            points=email_pts,
            max_points=max(icp.contact.is_free_email.values(), default=0),
            source=contact_is_free_email[1],
        ),
        source=CriterionScore(
            category=source_key,
            points=source_pts,
            max_points=max(icp.source.values(), default=0),
            source=source[1],
        ),
        intent=CriterionScore(
            category=intent_key,
            points=intent_pts,
            max_points=max(icp.intent.values(), default=0),
            source=intent[1],
        ),
    )

    disqualified = False
    if rules.disqualifiers.require_valid_contact and is_valid is False:
        disqualified = True
    if intent_key in rules.disqualifiers.spam_intents:
        disqualified = True

    if disqualified:
        total_score = 0
    else:
        raw_total = (
            size_pts
            + geo_pts
            + field_pts
            + title_pts
            + email_pts
            + source_pts
            + intent_pts
        )
        total_score = max(0, min(rules.max_score, raw_total))

    tier = resolve_tier(total_score, rules, disqualified=disqualified)
    return total_score, tier, disqualified, breakdown


def extract_deterministic_facts(
    lead: ScoringLeadRequest,
    rules: ICPRules,
) -> dict[str, object]:
    """Resolve deterministic ICP fields directly from structured lead attributes."""
    exact_size, coarse_size = resolve_company_size(
        lead.company.size,
        set(rules.icp.company.size.keys()),
    )
    geography = resolve_geography(
        country=lead.contact.country,
        timezone=lead.intent.timezone,
        domain=lead.company.domain or lead.company.website,
        phone=lead.contact.phone,
    )
    is_free = resolve_is_free_email(lead.contact.is_free_email, lead.contact.email)
    source = resolve_source(lead.meta.source, lead.intent.booking_time)

    exact_field: str | None = None
    if lead.company.field:
        candidate = lead.company.field.strip().lower().replace(" ", "_")
        if candidate in rules.icp.company.field and candidate != "unknown":
            exact_field = candidate

    return {
        "exact_size": exact_size,
        "coarse_size": coarse_size,
        "geography": geography,
        "exact_field": exact_field,
        "is_free_email": is_free,
        "source": source,
    }
