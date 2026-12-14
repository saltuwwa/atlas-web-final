from datetime import date, datetime, timezone
from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, computed_field, model_validator


class Document(BaseModel):
    document_name: str = Field(min_length=1)
    is_required: bool | None = None
    quantity: int | None = Field(None, gt=0)
    additional_notes: str | None = None
    original_source_text: str = Field(min_length=1)


class Listing(BaseModel, extra="forbid", str_strip_whitespace=True):
    title: str = Field(min_length=1)
    source_name: str
    source_id: str = Field(min_length=1)
    source_url: HttpUrl
    published_at: date | None = None


class Award(Listing):
    @model_validator(mode="before")
    @classmethod
    def recompute_hash(cls, values):
        if isinstance(values, dict):
            return {k: v for k, v in values.items() if k != "content_hash"}
        return values

    organization: str | None = None
    university: str | None = None
    country: str | None = None
    city: str | None = None
    description: str | None = None
    opportunity_type: Literal["scholarship", "summer_school", "research_program",
                              "exchange_program", "research_internship", "fellowship"]
    official_application_url: HttpUrl | None = None
    cycle: str | None = None
    application_deadline: date | None = None
    deadline_kind: Literal["fixed", "rolling", "unknown"] = "unknown"
    deadline_timezone: str | None = None
    application_open_date: date | None = None
    program_start_date: date | None = None
    program_end_date: date | None = None
    duration: str | None = None
    funding_type: str | None = None
    tuition_covered: bool | None = None
    accommodation_covered: bool | None = None
    travel_covered: bool | None = None
    monthly_stipend: str | None = None
    insurance_covered: bool | None = None
    application_fee: str | None = None
    eligible_nationalities: list[str] | None = None
    excluded_nationalities: list[str] | None = None
    degree_levels: list[str] | None = None
    fields_of_study: list[str] | None = None
    minimum_gpa: float | None = Field(None, ge=0)
    gpa_scale: float | None = Field(None, gt=0)
    minimum_age: int | None = None
    maximum_age: int | None = None
    language_requirements: str | None = None
    ielts_minimum: float | None = Field(None, ge=0, le=9)
    toefl_minimum: float | None = None
    eligible_study_years: list[int] | None = None
    documents: list[Document] | None = None
    evidence: dict[str, str] = Field(default_factory=dict)
    availability: Literal["open", "closed"] | None = None
    opportunity_status: Literal["unknown", "open", "closed", "expired"] = "unknown"
    review_status: Literal["needs_review", "reviewed"] = "needs_review"
    last_checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @model_validator(mode="after")
    def normalize(self):
        if self.application_deadline:
            self.deadline_kind = "fixed"
        elif self.deadline_kind == "fixed":
            raise ValueError("fixed deadline requires a date")
        self.opportunity_status = self.availability or "unknown"
        if self.application_deadline and self.application_deadline < self.last_checked_at.date():
            self.opportunity_status = "expired"
        self.created_at = self.created_at or self.last_checked_at
        self.updated_at = self.updated_at or self.last_checked_at
        return self

    @computed_field
    @property
    def content_hash(self) -> str:
        data = self.model_dump(mode="json", exclude={
            "content_hash", "last_checked_at", "created_at", "updated_at", "review_status"
        })
        return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
