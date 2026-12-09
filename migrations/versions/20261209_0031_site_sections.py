"""site sections (available projects, certifications, statistics, case studies, leadership, company info, security)

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-09 10:00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

_SECTION_STATUS = sa.Enum("draft", "published", name="section_status", native_enum=False, length=40)


def _common_audit_columns() -> list[sa.Column[object]]:
    return [
        sa.Column("status", _SECTION_STATUS, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "site_available_projects",
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column("location", sa.String(length=120), nullable=True),
        sa.Column("timeline", sa.String(length=120), nullable=True),
        sa.Column("budget_range", sa.String(length=120), nullable=True),
        sa.Column("required_capabilities", postgresql.ARRAY(sa.String(length=80)), nullable=False),
        sa.Column("engagement_type", sa.String(length=80), nullable=True),
        sa.Column("application_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("cta_label", sa.String(length=80), nullable=True),
        sa.Column("cta_url", sa.String(length=500), nullable=True),
        sa.Column("is_featured", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        *_common_audit_columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_site_available_projects_slug_format")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_site_available_projects_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_site_available_projects_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_available_projects")),
        sa.UniqueConstraint("slug", name=op.f("uq_site_available_projects_slug")),
    )
    op.create_index(
        op.f("ix_site_available_projects_category"),
        "site_available_projects",
        ["category"],
        unique=False,
    )
    op.create_index(
        "ix_site_available_projects_status_order",
        "site_available_projects",
        ["status", "display_order"],
        unique=False,
    )

    op.create_table(
        "site_certifications",
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=True),
        sa.Column("issuing_body", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("certificate_number", sa.String(length=120), nullable=True),
        sa.Column("issued_date", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("badge_image_url", sa.String(length=500), nullable=True),
        sa.Column("verification_url", sa.String(length=500), nullable=True),
        sa.Column("scope", sa.String(length=500), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        *_common_audit_columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_site_certifications_slug_format")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_site_certifications_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_site_certifications_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_certifications")),
        sa.UniqueConstraint("slug", name=op.f("uq_site_certifications_slug")),
    )
    op.create_index(
        op.f("ix_site_certifications_category"), "site_certifications", ["category"], unique=False
    )
    op.create_index(
        "ix_site_certifications_status_order",
        "site_certifications",
        ["status", "display_order"],
        unique=False,
    )

    op.create_table(
        "site_company_statistics",
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("label", sa.String(length=150), nullable=False),
        sa.Column("value", sa.String(length=80), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column("icon", sa.String(length=80), nullable=True),
        sa.Column("source_note", sa.String(length=300), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        *_common_audit_columns(),
        sa.CheckConstraint(
            "key ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_site_company_statistics_key_format")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_site_company_statistics_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_site_company_statistics_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_company_statistics")),
        sa.UniqueConstraint("key", name=op.f("uq_site_company_statistics_key")),
    )
    op.create_index(
        op.f("ix_site_company_statistics_category"),
        "site_company_statistics",
        ["category"],
        unique=False,
    )
    op.create_index(
        "ix_site_company_statistics_status_order",
        "site_company_statistics",
        ["status", "display_order"],
        unique=False,
    )

    op.create_table(
        "site_case_studies",
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("subtitle", sa.String(length=300), nullable=True),
        sa.Column("client_name", sa.String(length=150), nullable=True),
        sa.Column("is_client_anonymized", sa.Boolean(), nullable=False),
        sa.Column("industry", sa.String(length=80), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=True),
        sa.Column("challenge", sa.Text(), nullable=False),
        sa.Column("solution", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tags", postgresql.ARRAY(sa.String(length=40)), nullable=False),
        sa.Column("cover_image_url", sa.String(length=500), nullable=True),
        sa.Column("testimonial_quote", sa.String(length=1000), nullable=True),
        sa.Column("testimonial_author", sa.String(length=150), nullable=True),
        sa.Column("testimonial_role", sa.String(length=150), nullable=True),
        sa.Column("is_featured", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        *_common_audit_columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_site_case_studies_slug_format")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_site_case_studies_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_site_case_studies_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_case_studies")),
        sa.UniqueConstraint("slug", name=op.f("uq_site_case_studies_slug")),
    )
    op.create_index(
        op.f("ix_site_case_studies_category"), "site_case_studies", ["category"], unique=False
    )
    op.create_index(
        op.f("ix_site_case_studies_industry"), "site_case_studies", ["industry"], unique=False
    )
    op.create_index(
        "ix_site_case_studies_status_order",
        "site_case_studies",
        ["status", "display_order"],
        unique=False,
    )

    op.create_table(
        "site_leadership_members",
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("role_title", sa.String(length=150), nullable=False),
        sa.Column("department", sa.String(length=100), nullable=True),
        sa.Column("bio", sa.Text(), nullable=False),
        sa.Column("short_bio", sa.String(length=500), nullable=True),
        sa.Column("photo_url", sa.String(length=500), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("linkedin_url", sa.String(length=500), nullable=True),
        sa.Column("is_featured", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        *_common_audit_columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_site_leadership_members_slug_format")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_site_leadership_members_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_site_leadership_members_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_leadership_members")),
        sa.UniqueConstraint("slug", name=op.f("uq_site_leadership_members_slug")),
    )
    op.create_index(
        "ix_site_leadership_members_status_order",
        "site_leadership_members",
        ["status", "display_order"],
        unique=False,
    )

    op.create_table(
        "site_company_info",
        sa.Column("singleton_key", sa.String(length=40), nullable=False),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("tagline", sa.String(length=300), nullable=True),
        sa.Column("overview", sa.Text(), nullable=False),
        sa.Column("mission", sa.Text(), nullable=True),
        sa.Column("vision", sa.Text(), nullable=True),
        sa.Column("values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("founded_year", sa.Integer(), nullable=True),
        sa.Column("headquarters", sa.String(length=200), nullable=True),
        sa.Column("registration_number", sa.String(length=120), nullable=True),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("contact_email", sa.String(length=254), nullable=True),
        sa.Column("contact_phone", sa.String(length=30), nullable=True),
        sa.Column("extra", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        *_common_audit_columns(),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_site_company_info_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_site_company_info_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_company_info")),
        sa.UniqueConstraint("singleton_key", name=op.f("uq_site_company_info_singleton_key")),
    )

    op.create_table(
        "site_security_items",
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("controls", postgresql.ARRAY(sa.String(length=200)), nullable=False),
        sa.Column("compliance_frameworks", postgresql.ARRAY(sa.String(length=80)), nullable=False),
        sa.Column("icon", sa.String(length=80), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        *_common_audit_columns(),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_site_security_items_slug_format")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_site_security_items_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_site_security_items_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_security_items")),
        sa.UniqueConstraint("slug", name=op.f("uq_site_security_items_slug")),
    )
    op.create_index(
        op.f("ix_site_security_items_category"), "site_security_items", ["category"], unique=False
    )
    op.create_index(
        "ix_site_security_items_status_order",
        "site_security_items",
        ["status", "display_order"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_site_security_items_status_order", table_name="site_security_items")
    op.drop_index(op.f("ix_site_security_items_category"), table_name="site_security_items")
    op.drop_table("site_security_items")

    op.drop_table("site_company_info")

    op.drop_index("ix_site_leadership_members_status_order", table_name="site_leadership_members")
    op.drop_table("site_leadership_members")

    op.drop_index("ix_site_case_studies_status_order", table_name="site_case_studies")
    op.drop_index(op.f("ix_site_case_studies_industry"), table_name="site_case_studies")
    op.drop_index(op.f("ix_site_case_studies_category"), table_name="site_case_studies")
    op.drop_table("site_case_studies")

    op.drop_index("ix_site_company_statistics_status_order", table_name="site_company_statistics")
    op.drop_index(op.f("ix_site_company_statistics_category"), table_name="site_company_statistics")
    op.drop_table("site_company_statistics")

    op.drop_index("ix_site_certifications_status_order", table_name="site_certifications")
    op.drop_index(op.f("ix_site_certifications_category"), table_name="site_certifications")
    op.drop_table("site_certifications")

    op.drop_index("ix_site_available_projects_status_order", table_name="site_available_projects")
    op.drop_index(op.f("ix_site_available_projects_category"), table_name="site_available_projects")
    op.drop_table("site_available_projects")
