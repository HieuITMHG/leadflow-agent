import re
from email.utils import parseaddr
from typing import Any
from urllib.parse import urlparse, urlunparse

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberFormat

from app.schemas.unified_lead import CompanySize

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "icloud.com",
    "me.com",
    "aol.com",
    "proton.me",
    "protonmail.com",
    "zoho.com",
}

SIZE_MAP: dict[str, CompanySize] = {
    "1": CompanySize.SOLO_SMALL,    
    "1-10": CompanySize.SOLO_SMALL,
    "1 to 10": CompanySize.SOLO_SMALL,
    "1_to_10": CompanySize.SOLO_SMALL,
    "1-19": CompanySize.SOLO_SMALL,
    "1-20": CompanySize.SOLO_SMALL,
    "1 to 20": CompanySize.SOLO_SMALL,
    "1_to_20": CompanySize.SOLO_SMALL,
    "solo": CompanySize.SOLO_SMALL,
    "startup": CompanySize.SOLO_SMALL,
    "11-50": CompanySize.SMALL_MEDIUM,
    "10-50": CompanySize.SMALL_MEDIUM,
    "20-50": CompanySize.SMALL_MEDIUM,
    "21-50": CompanySize.SMALL_MEDIUM,
    "10_to_50": CompanySize.SMALL_MEDIUM,
    "11 to 50": CompanySize.SMALL_MEDIUM,
    "20_to_50": CompanySize.SMALL_MEDIUM,
    "20 to 50": CompanySize.SMALL_MEDIUM,
    "21_to_50": CompanySize.SMALL_MEDIUM,
    "21 to 50": CompanySize.SMALL_MEDIUM,
    "51-200": CompanySize.MEDIUM,
    "50-200": CompanySize.MEDIUM,
    "50_to_200": CompanySize.MEDIUM,
    "51_to_200": CompanySize.MEDIUM,
    "51 to 200": CompanySize.MEDIUM,
    "201-500": CompanySize.MID_MARKET,
    "200-500": CompanySize.MID_MARKET,
    "200_to_500": CompanySize.MID_MARKET,
    "201_to_500": CompanySize.MID_MARKET,
    "201 to 500": CompanySize.MID_MARKET,
    "500+": CompanySize.ENTERPRISE,
    "501-1000": CompanySize.ENTERPRISE,
    "1000+": CompanySize.ENTERPRISE,
    "enterprise": CompanySize.ENTERPRISE,
}

TIMEZONE_TO_REGION: dict[str, str] = {
    "america/new_york": "US",
    "america/chicago": "US",
    "america/denver": "US",
    "america/los_angeles": "US",
    "america/phoenix": "US",
    "america/toronto": "CA",
    "america/vancouver": "CA",
    "europe/london": "GB",
    "europe/dublin": "IE",
    "europe/berlin": "DE",
    "europe/paris": "FR",
    "europe/amsterdam": "NL",
    "europe/madrid": "ES",
    "europe/rome": "IT",
    "europe/zurich": "CH",
    "europe/stockholm": "SE",
    "australia/sydney": "AU",
    "australia/melbourne": "AU",
    "pacific/auckland": "NZ",
    "asia/singapore": "SG",
    "asia/tokyo": "JP",
    "asia/seoul": "KR",
    "asia/dubai": "AE",
    "asia/kolkata": "IN",
    "america/sao_paulo": "BR",
}

CCTLD_TO_REGION: dict[str, str] = {
    ".us": "US",
    ".ca": "CA",
    ".uk": "GB",
    ".co.uk": "GB",
    ".ie": "IE",
    ".de": "DE",
    ".fr": "FR",
    ".nl": "NL",
    ".es": "ES",
    ".it": "IT",
    ".ch": "CH",
    ".se": "SE",
    ".au": "AU",
    ".nz": "NZ",
    ".sg": "SG",
    ".jp": "JP",
    ".kr": "KR",
    ".ae": "AE",
    ".in": "IN",
    ".br": "BR",
}


def clean_text(val: Any) -> str | None:
    if val is None:
        return None
    text = re.sub(r"\s+", " ", str(val)).strip()
    return text if text else None


def format_person_name(raw_name: Any) -> str | None:
    cleaned = clean_text(raw_name)
    if not cleaned:
        return None
    # Preserve intentional mixed-case surnames (e.g., "McDonald", "O'Connor", "van Dijk")
    if cleaned.islower() or cleaned.isupper():
        return cleaned.title()
    return cleaned


def split_full_name(full_name: str | None) -> tuple[str | None, str | None]:
    """Split a full name into (first_name, last_name) using international standard order."""
    if not full_name:
        return None, None
    parts = full_name.split(" ")
    if len(parts) == 1:
        return parts[0], None
    return parts[0], " ".join(parts[1:])


def clean_url(
    raw_url: str | None,
    root_only: bool = False,
    strip_www: bool = True,
) -> str | None:
    if not raw_url or not isinstance(raw_url, str):
        return None

    url = re.sub(r"\s+", "", raw_url)
    if not url:
        return None

    if not re.match(r"^https?://", url, flags=re.IGNORECASE):
        if "://" in url or url.startswith(("mailto:", "tel:")):
            return None
        url = "https://" + url

    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()

    if not netloc or "@" in netloc or "." not in netloc:
        return None

    if strip_www and netloc.startswith("www."):
        netloc = netloc[4:]
    netloc = re.sub(r":(80|443)$", "", netloc)

    path = "" if root_only else parsed.path.rstrip("/")

    return urlunparse((scheme, netloc, path, "", "", ""))


def clean_email(raw_email: str | None) -> str | None:
    if not raw_email or not isinstance(raw_email, str):
        return None

    text = re.sub(r"[\r\n\t\u200b-\u200d\ufeff]+", "", raw_email).strip()
    if not text:
        return None

    text = re.sub(r"^mailto:", "", text, flags=re.IGNORECASE)

    if "<" in text and ">" in text:
        _, text = parseaddr(text)

    email = re.sub(r"\s+", "", text).strip(".,;:\"'<>()[]").lower()

    pattern = r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$"
    if not re.match(pattern, email):
        return None

    local_part, _ = email.split("@", 1)
    if ".." in email or local_part.startswith(".") or local_part.endswith("."):
        return None
    return email


def is_free_email(email: str | None) -> bool:
    if not email or "@" not in email:
        return True
    return email.split("@", 1)[-1] in FREE_EMAIL_DOMAINS


def extract_domain(cleaned_website: str | None, cleaned_email: str | None) -> str | None:
    if cleaned_website:
        host = urlparse(cleaned_website).netloc.lower().removeprefix("www.").strip()
        if host:
            return host
    if cleaned_email and not is_free_email(cleaned_email) and "@" in cleaned_email:
        return cleaned_email.split("@", 1)[-1]
    return None


def infer_region(
    country: str | None = None,
    timezone: str | None = None,
    domain: str | None = None,
    fallback: str | None = None,
) -> str | None:
    if country and len(country.strip()) == 2:
        return country.strip().upper()
    if timezone:
        region = TIMEZONE_TO_REGION.get(timezone.strip().lower())
        if region:
            return region
    if domain:
        for suffix, region in sorted(CCTLD_TO_REGION.items(), key=lambda x: -len(x[0])):
            if domain.endswith(suffix):
                return region
    return fallback.upper() if fallback else None


def clean_phone(raw_phone: str | None, default_region: str | None = None) -> str | None:
    if not raw_phone or not isinstance(raw_phone, str):
        return None

    text = re.sub(r"[\r\n\t\u200b-\u200d\ufeff]+", "", raw_phone).strip()
    text = re.sub(r"^tel:", "", text, flags=re.IGNORECASE).strip()
    if not text:
        return None

    # Normalize international exit prefix "00" to "+"
    if text.startswith("00") and not text.startswith("000"):
        text = "+" + text[2:]

    region = default_region.upper() if default_region else None
    try:
        parsed = phonenumbers.parse(text, region)
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, PhoneNumberFormat.E164)
    except NumberParseException:
        return None
    return None


def normalize_company_size(raw_size: str | None) -> CompanySize:
    cleaned = clean_text(raw_size)
    if not cleaned:
        return CompanySize.UNKNOWN
    normalized = cleaned.lower()
    if normalized in SIZE_MAP:
        return SIZE_MAP[normalized]
    try:
        return CompanySize(normalized)
    except ValueError:
        return CompanySize.UNKNOWN