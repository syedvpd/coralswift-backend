import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column
from app.modules.site_sections.constants import SectionStatus

_SLUG_CHECK = "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'"


class SectionListBase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Shared columns for orderable, publishable public website section items."""

    __abstract__ = True

    display_order: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[SectionStatus] = mapped_column(
        enum_column(SectionStatus, "section_status"), default=SectionStatus.DRAFT
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )


class AvailableProject(SectionListBase):
    """Publicly showcased available projects / engagement opportunities."""

    __tablename__ = "site_available_projects"

    slug: Mapped[str] = mapped_column(String(120), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80), index=True)
    summary: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text)
    scope: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(120))
    timeline: Mapped[str | None] = mapped_column(String(120))
    budget_range: Mapped[str | None] = mapped_column(String(120))
    required_capabilities: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list)
    engagement_type: Mapped[str | None] = mapped_column(String(80))
    application_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    image_url: Mapped[str | None] = mapped_column(String(500))
    cta_label: Mapped[str | None] = mapped_column(String(80))
    cta_url: Mapped[str | None] = mapped_column(String(500))
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        CheckConstraint(_SLUG_CHECK, name="slug_format"),
        Index("ix_site_available_projects_status_order", "status", "display_order"),
    )


class CertificationCompliance(SectionListBase):
    """Certifications and compliance credentials displayed on the public website."""

    __tablename__ = "site_certifications"

    slug: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str | None] = mapped_column(String(80))
    issuing_body: Mapped[str] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    summary: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    certificate_number: Mapped[str | None] = mapped_column(String(120))
    issued_date: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    badge_image_url: Mapped[str | None] = mapped_column(String(500))
    verification_url: Mapped[str | None] = mapped_column(String(500))
    document_url: Mapped[str | None] = mapped_column(String(500))
    document_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    document_filename: Mapped[str | None] = mapped_column(String(150))
    document_content_type: Mapped[str | None] = mapped_column(String(120))
    document_size: Mapped[int | None] = mapped_column(BigInteger)
    document_checksum: Mapped[str | None] = mapped_column(String(64))
    scope: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint(_SLUG_CHECK, name="slug_format"),
        Index("ix_site_certifications_status_order", "status", "display_order"),
    )


class CompanyStatistic(SectionListBase):
    """Key company metrics and statistics shown on the public website."""

    __tablename__ = "site_company_statistics"

    key: Mapped[str] = mapped_column(String(120), unique=True)
    label: Mapped[str] = mapped_column(String(150))
    value: Mapped[str] = mapped_column(String(80))
    unit: Mapped[str | None] = mapped_column(String(40))
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    description: Mapped[str | None] = mapped_column(String(300))
    icon: Mapped[str | None] = mapped_column(String(80))
    source_note: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (
        CheckConstraint("key ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="key_format"),
        Index("ix_site_company_statistics_status_order", "status", "display_order"),
    )


class CaseStudy(SectionListBase):
    """Project success stories and case studies."""

    __tablename__ = "site_case_studies"

    slug: Mapped[str] = mapped_column(String(120), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    subtitle: Mapped[str | None] = mapped_column(String(300))
    client_name: Mapped[str | None] = mapped_column(String(150))
    is_client_anonymized: Mapped[bool] = mapped_column(Boolean, default=False)
    industry: Mapped[str | None] = mapped_column(String(80), index=True)
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    summary: Mapped[str | None] = mapped_column(String(500))
    challenge: Mapped[str] = mapped_column(Text)
    solution: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    metrics: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)
    cover_image_url: Mapped[str | None] = mapped_column(String(500))
    testimonial_quote: Mapped[str | None] = mapped_column(String(1000))
    testimonial_author: Mapped[str | None] = mapped_column(String(150))
    testimonial_role: Mapped[str | None] = mapped_column(String(150))
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        CheckConstraint(_SLUG_CHECK, name="slug_format"),
        Index("ix_site_case_studies_status_order", "status", "display_order"),
    )


class LeadershipMember(SectionListBase):
    """Executive and leadership team profiles."""

    __tablename__ = "site_leadership_members"

    slug: Mapped[str] = mapped_column(String(120), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    role_title: Mapped[str] = mapped_column(String(150))
    department: Mapped[str | None] = mapped_column(String(100))
    bio: Mapped[str] = mapped_column(Text)
    short_bio: Mapped[str | None] = mapped_column(String(500))
    photo_url: Mapped[str | None] = mapped_column(String(500))
    email: Mapped[str | None] = mapped_column(String(254))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        CheckConstraint(_SLUG_CHECK, name="slug_format"),
        Index("ix_site_leadership_members_status_order", "status", "display_order"),
    )


class CompanyInfo(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Singleton-style company overview, mission, vision, values, and corporate details."""

    __tablename__ = "site_company_info"

    singleton_key: Mapped[str] = mapped_column(String(40), unique=True, default="default")
    company_name: Mapped[str] = mapped_column(String(200))
    tagline: Mapped[str | None] = mapped_column(String(300))
    overview: Mapped[str] = mapped_column(Text)
    mission: Mapped[str | None] = mapped_column(Text)
    vision: Mapped[str | None] = mapped_column(Text)
    values: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    founded_year: Mapped[int | None] = mapped_column(Integer)
    headquarters: Mapped[str | None] = mapped_column(String(200))
    registration_number: Mapped[str | None] = mapped_column(String(120))
    website_url: Mapped[str | None] = mapped_column(String(500))
    contact_email: Mapped[str | None] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(30))
    extra: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[SectionStatus] = mapped_column(
        enum_column(SectionStatus, "section_status"), default=SectionStatus.DRAFT
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )


class SecurityHandlingItem(SectionListBase):
    """Security & data handling practices, controls, and governance statements."""

    __tablename__ = "site_security_items"

    slug: Mapped[str] = mapped_column(String(120), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    summary: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text)
    controls: Mapped[list[str]] = mapped_column(ARRAY(String(200)), default=list)
    compliance_frameworks: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list)
    icon: Mapped[str | None] = mapped_column(String(80))
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(_SLUG_CHECK, name="slug_format"),
        Index("ix_site_security_items_status_order", "status", "display_order"),
    )
