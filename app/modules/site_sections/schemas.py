import uuid
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.common.validation import EmailAddress, Medium, Name, Phone, Short
from app.modules.site_sections.constants import SectionStatus

Slug = Annotated[str, Field(min_length=2, max_length=120, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Category = Annotated[str, Field(min_length=1, max_length=80)]
# Site-relative path (e.g. /media/{id}/file) or https URL; forbids javascript:, data:, http://
SafeUrl = Annotated[
    str, Field(max_length=500, pattern=r"^(/|/[^/\s<>\"'][^\s<>\"']*|https://[^\s<>\"']+)$")
]
HttpsUrl = Annotated[str, Field(max_length=500, pattern=r"^https://[^\s<>\"']+$")]


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("contains invalid characters")
    return value


BodyText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50_000),
    AfterValidator(_no_nul),
]


class ReorderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordered_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _unique_ids(self) -> "ReorderIn":
        if len(set(self.ordered_ids)) != len(self.ordered_ids):
            raise ValueError("ordered_ids must not contain duplicates")
        return self


# ------------------------------------------------------------------ 1. Available Projects
class AvailableProjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    title: Short
    category: Category
    summary: Medium | None = None
    description: BodyText
    scope: BodyText | None = None
    location: Annotated[str, Field(max_length=120)] | None = None
    timeline: Annotated[str, Field(max_length=120)] | None = None
    budget_range: Annotated[str, Field(max_length=120)] | None = None
    required_capabilities: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=30
    )
    engagement_type: Annotated[str, Field(max_length=80)] | None = None
    application_deadline: datetime | None = None
    image_url: SafeUrl | None = None
    cta_label: Annotated[str, Field(max_length=80)] | None = None
    cta_url: SafeUrl | None = None
    is_featured: bool = False
    display_order: int = Field(default=0, ge=0, le=10_000)


class AvailableProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug | None = None
    title: Short | None = None
    category: Category | None = None
    summary: Medium | None = None
    description: BodyText | None = None
    scope: BodyText | None = None
    location: Annotated[str, Field(max_length=120)] | None = None
    timeline: Annotated[str, Field(max_length=120)] | None = None
    budget_range: Annotated[str, Field(max_length=120)] | None = None
    required_capabilities: list[Annotated[str, Field(min_length=1, max_length=80)]] | None = Field(
        default=None, max_length=30
    )
    engagement_type: Annotated[str, Field(max_length=80)] | None = None
    application_deadline: datetime | None = None
    image_url: SafeUrl | None = None
    cta_label: Annotated[str, Field(max_length=80)] | None = None
    cta_url: SafeUrl | None = None
    is_featured: bool | None = None
    display_order: int | None = Field(default=None, ge=0, le=10_000)


class AvailableProjectPublicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    category: str
    summary: str | None
    description: str
    scope: str | None
    location: str | None
    timeline: str | None
    budget_range: str | None
    required_capabilities: list[str]
    engagement_type: str | None
    application_deadline: datetime | None
    image_url: str | None
    cta_label: str | None
    cta_url: str | None
    is_featured: bool
    display_order: int
    published_at: datetime | None


class AvailableProjectAdminOut(AvailableProjectPublicOut):
    status: SectionStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------------ 2. Certifications & Compliance
class CertificationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    name: Short
    code: Annotated[str, Field(max_length=80)] | None = None
    issuing_body: Short
    category: Category | None = None
    summary: Medium | None = None
    description: BodyText | None = None
    certificate_number: Annotated[str, Field(max_length=120)] | None = None
    issued_date: date | None = None
    valid_until: date | None = None
    badge_image_url: SafeUrl | None = None
    verification_url: HttpsUrl | None = None
    document_url: SafeUrl | None = None
    scope: Medium | None = None
    display_order: int = Field(default=0, ge=0, le=10_000)

    @model_validator(mode="after")
    def _valid_dates(self) -> "CertificationIn":
        if self.issued_date and self.valid_until and self.valid_until < self.issued_date:
            raise ValueError("valid_until cannot be earlier than issued_date")
        return self


class CertificationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug | None = None
    name: Short | None = None
    code: Annotated[str, Field(max_length=80)] | None = None
    issuing_body: Short | None = None
    category: Category | None = None
    summary: Medium | None = None
    description: BodyText | None = None
    certificate_number: Annotated[str, Field(max_length=120)] | None = None
    issued_date: date | None = None
    valid_until: date | None = None
    badge_image_url: SafeUrl | None = None
    verification_url: HttpsUrl | None = None
    document_url: SafeUrl | None = None
    scope: Medium | None = None
    display_order: int | None = Field(default=None, ge=0, le=10_000)


class CertificationDocumentOut(BaseModel):
    filename: str
    content_type: str | None
    size: int | None
    download_url: str


class CertificationPublicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    code: str | None
    issuing_body: str
    category: str | None
    summary: str | None
    description: str | None
    certificate_number: str | None
    issued_date: date | None
    valid_until: date | None
    badge_image_url: str | None
    verification_url: str | None
    document_url: str | None = None
    document: CertificationDocumentOut | None = None
    scope: str | None
    display_order: int
    published_at: datetime | None


class CertificationAdminOut(CertificationPublicOut):
    status: SectionStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------------ 3. Company Statistics
class StatisticIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Slug
    label: Name
    value: Annotated[str, Field(min_length=1, max_length=80)]
    unit: Annotated[str, Field(max_length=40)] | None = None
    category: Category | None = None
    description: Annotated[str, Field(max_length=300)] | None = None
    icon: Annotated[str, Field(max_length=80)] | None = None
    source_note: Annotated[str, Field(max_length=300)] | None = None
    display_order: int = Field(default=0, ge=0, le=10_000)


class StatisticUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Slug | None = None
    label: Name | None = None
    value: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    unit: Annotated[str, Field(max_length=40)] | None = None
    category: Category | None = None
    description: Annotated[str, Field(max_length=300)] | None = None
    icon: Annotated[str, Field(max_length=80)] | None = None
    source_note: Annotated[str, Field(max_length=300)] | None = None
    display_order: int | None = Field(default=None, ge=0, le=10_000)


class StatisticPublicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    label: str
    value: str
    unit: str | None
    category: str | None
    description: str | None
    icon: str | None
    display_order: int
    published_at: datetime | None


class StatisticAdminOut(StatisticPublicOut):
    source_note: str | None
    status: SectionStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------------ 4. Case Studies
class CaseStudyMetric(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: Annotated[str, Field(min_length=1, max_length=100)]
    value: Annotated[str, Field(min_length=1, max_length=60)]


class CaseStudyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    title: Short
    subtitle: Annotated[str, Field(max_length=300)] | None = None
    client_name: Name | None = None
    is_client_anonymized: bool = False
    industry: Category | None = None
    category: Category | None = None
    summary: Medium | None = None
    challenge: BodyText
    solution: BodyText
    outcome: BodyText
    metrics: list[CaseStudyMetric] = Field(default_factory=list, max_length=15)
    tags: list[Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[a-z0-9-]+$")]] = Field(
        default_factory=list, max_length=15
    )
    cover_image_url: SafeUrl | None = None
    testimonial_quote: Annotated[str, Field(max_length=1000)] | None = None
    testimonial_author: Name | None = None
    testimonial_role: Name | None = None
    is_featured: bool = False
    display_order: int = Field(default=0, ge=0, le=10_000)


class CaseStudyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug | None = None
    title: Short | None = None
    subtitle: Annotated[str, Field(max_length=300)] | None = None
    client_name: Name | None = None
    is_client_anonymized: bool | None = None
    industry: Category | None = None
    category: Category | None = None
    summary: Medium | None = None
    challenge: BodyText | None = None
    solution: BodyText | None = None
    outcome: BodyText | None = None
    metrics: list[CaseStudyMetric] | None = Field(default=None, max_length=15)
    tags: (
        list[Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[a-z0-9-]+$")]] | None
    ) = Field(default=None, max_length=15)
    cover_image_url: SafeUrl | None = None
    testimonial_quote: Annotated[str, Field(max_length=1000)] | None = None
    testimonial_author: Name | None = None
    testimonial_role: Name | None = None
    is_featured: bool | None = None
    display_order: int | None = Field(default=None, ge=0, le=10_000)


class CaseStudyPublicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    subtitle: str | None
    client_name: str | None
    is_client_anonymized: bool
    industry: str | None
    category: str | None
    summary: str | None
    challenge: str
    solution: str
    outcome: str
    metrics: list[dict[str, str]]
    tags: list[str]
    cover_image_url: str | None
    testimonial_quote: str | None
    testimonial_author: str | None
    testimonial_role: str | None
    is_featured: bool
    display_order: int
    published_at: datetime | None


class CaseStudyAdminOut(CaseStudyPublicOut):
    status: SectionStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------------ 5. Leadership & Company Info
class LeadershipMemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    full_name: Name
    role_title: Name
    department: Annotated[str, Field(max_length=100)] | None = None
    bio: BodyText
    short_bio: Medium | None = None
    photo_url: SafeUrl | None = None
    email: EmailAddress | None = None
    linkedin_url: HttpsUrl | None = None
    is_featured: bool = False
    display_order: int = Field(default=0, ge=0, le=10_000)


class LeadershipMemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug | None = None
    full_name: Name | None = None
    role_title: Name | None = None
    department: Annotated[str, Field(max_length=100)] | None = None
    bio: BodyText | None = None
    short_bio: Medium | None = None
    photo_url: SafeUrl | None = None
    email: EmailAddress | None = None
    linkedin_url: HttpsUrl | None = None
    is_featured: bool | None = None
    display_order: int | None = Field(default=None, ge=0, le=10_000)


class LeadershipMemberPublicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    full_name: str
    role_title: str
    department: str | None
    bio: str
    short_bio: str | None
    photo_url: str | None
    email: str | None
    linkedin_url: str | None
    is_featured: bool
    display_order: int
    published_at: datetime | None


class LeadershipMemberAdminOut(LeadershipMemberPublicOut):
    status: SectionStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class CompanyValueItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=1, max_length=120)]
    description: Annotated[str, Field(min_length=1, max_length=500)]


class CompanyInfoUpsertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: Short
    tagline: Annotated[str, Field(max_length=300)] | None = None
    overview: BodyText
    mission: BodyText | None = None
    vision: BodyText | None = None
    values: list[CompanyValueItem] = Field(default_factory=list, max_length=20)
    founded_year: int | None = Field(default=None, ge=1800, le=2100)
    headquarters: Short | None = None
    registration_number: Annotated[str, Field(max_length=120)] | None = None
    website_url: HttpsUrl | None = None
    contact_email: EmailAddress | None = None
    contact_phone: Phone | None = None
    extra: dict[str, Any] | None = None


class CompanyInfoPublicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_name: str
    tagline: str | None
    overview: str
    mission: str | None
    vision: str | None
    values: list[dict[str, str]]
    founded_year: int | None
    headquarters: str | None
    registration_number: str | None
    website_url: str | None
    contact_email: str | None
    contact_phone: str | None
    extra: dict[str, Any] | None
    published_at: datetime | None


class CompanyInfoAdminOut(CompanyInfoPublicOut):
    status: SectionStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------------ 6. Security & Data Handling
class SecurityHandlingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    title: Short
    category: Category | None = None
    summary: Medium | None = None
    description: BodyText
    controls: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        default_factory=list, max_length=30
    )
    compliance_frameworks: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=20
    )
    icon: Annotated[str, Field(max_length=80)] | None = None
    last_reviewed_at: datetime | None = None
    display_order: int = Field(default=0, ge=0, le=10_000)


class SecurityHandlingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug | None = None
    title: Short | None = None
    category: Category | None = None
    summary: Medium | None = None
    description: BodyText | None = None
    controls: list[Annotated[str, Field(min_length=1, max_length=200)]] | None = Field(
        default=None, max_length=30
    )
    compliance_frameworks: list[Annotated[str, Field(min_length=1, max_length=80)]] | None = Field(
        default=None, max_length=20
    )
    icon: Annotated[str, Field(max_length=80)] | None = None
    last_reviewed_at: datetime | None = None
    display_order: int | None = Field(default=None, ge=0, le=10_000)


class SecurityHandlingPublicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    category: str | None
    summary: str | None
    description: str
    controls: list[str]
    compliance_frameworks: list[str]
    icon: str | None
    last_reviewed_at: datetime | None
    display_order: int
    published_at: datetime | None


class SecurityHandlingAdminOut(SecurityHandlingPublicOut):
    status: SectionStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
