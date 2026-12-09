"""add document attachment columns to site_certifications

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-09 13:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "site_certifications", sa.Column("document_url", sa.String(length=500), nullable=True)
    )
    op.add_column(
        "site_certifications", sa.Column("document_key", sa.String(length=200), nullable=True)
    )
    op.add_column(
        "site_certifications", sa.Column("document_filename", sa.String(length=150), nullable=True)
    )
    op.add_column(
        "site_certifications",
        sa.Column("document_content_type", sa.String(length=120), nullable=True),
    )
    op.add_column("site_certifications", sa.Column("document_size", sa.BigInteger(), nullable=True))
    op.add_column(
        "site_certifications", sa.Column("document_checksum", sa.String(length=64), nullable=True)
    )
    op.create_unique_constraint(
        op.f("uq_site_certifications_document_key"), "site_certifications", ["document_key"]
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("uq_site_certifications_document_key"), "site_certifications", type_="unique"
    )
    op.drop_column("site_certifications", "document_checksum")
    op.drop_column("site_certifications", "document_size")
    op.drop_column("site_certifications", "document_content_type")
    op.drop_column("site_certifications", "document_filename")
    op.drop_column("site_certifications", "document_key")
    op.drop_column("site_certifications", "document_url")
