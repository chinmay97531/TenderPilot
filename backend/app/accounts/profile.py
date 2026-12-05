from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, StringConstraints, field_validator, model_validator

from app.accounts.schemas import Input

Status = Literal[
    "available", "not_available", "in_progress", "unknown", "expired", "not_applicable"
]
BusinessType = Literal[
    "individual",
    "sole_proprietorship",
    "partnership",
    "llp",
    "private_limited",
    "public_limited",
    "other_registered",
]
Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2, allow_inf_nan=False)]
Years = Annotated[Decimal, Field(ge=0, le=150, max_digits=5, decimal_places=2, allow_inf_nan=False)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Labels = Annotated[list[Label], Field(max_length=30)]


class Registration(Input):
    kind: Literal["pan", "gst", "udyam", "gem_seller", "dpiit", "other"]
    status: Status = "unknown"
    expires_on: date | None = None
    supporting_document: Status = "unknown"
    label: Label | None = None


class FinancialYear(Input):
    # The April–March year is identified by its first calendar year.
    start_year: int = Field(ge=1900, le=2199)
    turnover_inr: Money

    @field_validator("start_year")
    @classmethod
    def finished_year(cls, value: int) -> int:
        if date(value + 1, 4, 1) > date.today():
            raise ValueError("Use a completed April–March financial year")
        return value


class Financials(Input):
    turnover: list[FinancialYear] = Field(default_factory=list, max_length=30)
    working_capital_inr: Money | None = None
    emd_budget_inr: Money | None = None
    contract_limit_inr: Money | None = None
    net_worth_inr: Money | None = None
    solvency_notes: Annotated[str, Field(max_length=500)] | None = None
    audited_statements: Status = "unknown"
    turnover_certificates: Status = "unknown"

    @field_validator("turnover")
    @classmethod
    def unique_years(cls, records: list[FinancialYear]) -> list[FinancialYear]:
        if len({record.start_year for record in records}) != len(records):
            raise ValueError("Provide one amount per financial year")
        return sorted(records, key=lambda item: item.start_year)


class CompletedProject(Input):
    title: Label
    scope: Label
    customer_category: Literal["government", "private", "other"]
    completed_on: date
    value_inr: Money | None = None
    completion_certificate: Status = "unknown"
    purchase_order: Status = "unknown"
    performance_certificate: Status = "unknown"

    @field_validator("completed_on")
    @classmethod
    def past_completion(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Completion date cannot be in the future")
        return value


class Experience(Input):
    operation_years: Years | None = None
    relevant_years: Years | None = None
    products: Labels = Field(default_factory=list)
    services: Labels = Field(default_factory=list)
    completed_projects: list[CompletedProject] = Field(default_factory=list, max_length=75)
    government_contracts: int | None = Field(None, ge=0, le=10000)
    private_contracts: int | None = Field(None, ge=0, le=10000)


class Certification(Input):
    kind: Label
    issuer: Label | None = None
    scope: Label | None = None
    issued_on: date | None = None
    expires_on: date | None = None
    status: Status = "unknown"
    notes: Annotated[str, Field(max_length=300)] | None = None

    @model_validator(mode="after")
    def dates_ordered(self) -> "Certification":
        if self.issued_on and self.expires_on and self.issued_on > self.expires_on:
            raise ValueError("Certification expiry precedes its issue date")
        return self


class Capabilities(Input):
    product_categories: Labels = Field(default_factory=list)
    service_categories: Labels = Field(default_factory=list)
    products: Labels = Field(default_factory=list)
    services: Labels = Field(default_factory=list)
    manufacturing: Labels = Field(default_factory=list)
    distribution: Labels = Field(default_factory=list)
    delivery_locations: Labels = Field(default_factory=list)
    service_locations: Labels = Field(default_factory=list)
    installation: Labels = Field(default_factory=list)
    maintenance: Labels = Field(default_factory=list)
    manpower: Labels = Field(default_factory=list)
    oem: Status = "unknown"
    authorized_reseller: Status = "unknown"


class Preferences(Input):
    industries: Labels = Field(default_factory=list)
    categories: Labels = Field(default_factory=list)
    locations: Labels = Field(default_factory=list)
    min_tender_value_inr: Money | None = None
    max_tender_value_inr: Money | None = None

    @model_validator(mode="after")
    def ordered_tender_values(self) -> "Preferences":
        if (
            self.min_tender_value_inr is not None
            and self.max_tender_value_inr is not None
            and self.min_tender_value_inr > self.max_tender_value_inr
        ):
            raise ValueError("Minimum preferred tender value exceeds the maximum")
        return self

    minimum_days_to_close: int = Field(0, ge=0, le=365)


class BusinessInfo(Input):
    name: Label | None = None
    description: Annotated[str, Field(max_length=1000)] | None = None
    business_type: BusinessType = "individual"
    registration_stage: Literal["unknown", "planning", "not_registered", "registered"] = "unknown"
    industry: Label | None = None
    activities: Labels = Field(default_factory=list)
    locations: Labels = Field(default_factory=list)
    established_on: date | None = None
    website: HttpUrl | None = None
    employees: int | None = Field(None, ge=0, le=1_000_000)

    @field_validator("website")
    @classmethod
    def no_credentials(cls, website: HttpUrl | None) -> HttpUrl | None:
        if website is not None and (website.username or website.password):
            raise ValueError("Do not include credentials in the website URL")
        return website


class Contact(Input):
    city: Label | None = None
    state: Label | None = None
    phone: Annotated[str, StringConstraints(pattern=r"^\+?[0-9 ()-]{7,24}$")] | None = None


class ProfileData(Input):
    contact: Contact = Field(default_factory=Contact)
    business: BusinessInfo = Field(default_factory=BusinessInfo)
    registrations: list[Registration] = Field(default_factory=list, max_length=20)
    financials: Financials = Field(default_factory=Financials)
    experience: Experience = Field(default_factory=Experience)
    capabilities: Capabilities = Field(default_factory=Capabilities)
    certifications: list[Certification] = Field(default_factory=list, max_length=50)
    preferences: Preferences = Field(default_factory=Preferences)
    step: int = Field(1, ge=1, le=9)
    completed: bool = False

    @field_validator("registrations")
    @classmethod
    def unique_registrations(cls, rows: list[Registration]) -> list[Registration]:
        keys = [
            (item.kind, item.label.casefold() if item.kind == "other" and item.label else "")
            for item in rows
        ]
        if len(keys) != len(set(keys)):
            raise ValueError("Provide one declaration per registration")
        return rows

    @model_validator(mode="after")
    def required_business_name(self) -> "ProfileData":
        if (
            self.completed
            and self.business.business_type != "individual"
            and not self.business.name
        ):
            raise ValueError("A registered business profile needs a business name")
        return self


class ProfileUpdate(Input):
    version: int = Field(ge=0)
    data: ProfileData


class ProfileView(BaseModel):
    id: UUID | None
    version: int
    data: ProfileData
    complete_sections: list[str]
    available_sections: int = 7
    average_turnover_inr: Decimal | None = None
    updated_at: datetime | None = None


def profile_view(
    data: ProfileData,
    ident: UUID | None = None,
    version: int = 0,
    updated_at: datetime | None = None,
) -> ProfileView:
    sections = {
        "business": bool(
            data.business.name or data.completed or data.business.registration_stage != "unknown"
        ),
        "registrations": any(item.status != "unknown" for item in data.registrations),
        "capabilities": bool(
            data.capabilities.products
            or data.capabilities.services
            or data.capabilities.product_categories
            or data.capabilities.service_categories
        ),
        "financials": bool(data.financials.turnover),
        "experience": data.experience.relevant_years is not None
        or bool(data.experience.completed_projects),
        "certifications": bool(data.certifications),
        "preferences": bool(
            data.preferences.categories
            or data.preferences.industries
            or data.preferences.locations
            or data.preferences.min_tender_value_inr is not None
            or data.preferences.max_tender_value_inr is not None
        ),
    }
    records = data.financials.turnover
    average = (
        sum((row.turnover_inr for row in records), Decimal(0)) / len(records) if records else None
    )
    return ProfileView(
        id=ident,
        version=version,
        data=data,
        complete_sections=[section for section, ready in sections.items() if ready],
        average_turnover_inr=average,
        updated_at=updated_at,
    )
