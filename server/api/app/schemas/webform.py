from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class WebFormContact(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    job_title: str | None = Field(default=None, alias="jobTitle")
    country: str | None = None


class WebFormCompany(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    name: str | None = None
    website: str | None = None
    size: str | None = None


class WebFormMetadata(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    event_id: str | None = Field(default=None, alias="eventId")
    submitted_at: str | None = Field(default=None, alias="submittedAt")
    timezone: str | None = None
    utm_source: str | None = Field(default=None, alias="utmSource")
    utm_medium: str | None = Field(default=None, alias="utmMedium")
    utm_campaign: str | None = Field(default=None, alias="utmCampaign")
    page_url: str | None = Field(default=None, alias="pageUrl")
    referrer: str | None = None


class WebFormInput(BaseModel):

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    contact: WebFormContact = Field(default_factory=WebFormContact)
    company: WebFormCompany = Field(default_factory=WebFormCompany)
    message: str | None = None
    product_interest: str | None = Field(default=None, alias="productInterest")
    metadata: WebFormMetadata = Field(default_factory=WebFormMetadata)

    def to_raw_dict(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, exclude_none=False)