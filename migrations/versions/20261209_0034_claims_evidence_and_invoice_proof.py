"""add evidence file columns to content_claims and proof file columns to project_invoices

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-09 16:40:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("content_claims", sa.Column("evidence_key", sa.String(length=200), nullable=True))
    op.add_column(
        "content_claims", sa.Column("evidence_filename", sa.String(length=150), nullable=True)
    )
    op.add_column(
        "content_claims", sa.Column("evidence_content_type", sa.String(length=120), nullable=True)
    )
    op.add_column("content_claims", sa.Column("evidence_size", sa.BigInteger(), nullable=True))
    op.add_column(
        "content_claims", sa.Column("evidence_checksum", sa.String(length=64), nullable=True)
    )
    op.create_unique_constraint(
        op.f("uq_content_claims_evidence_key"), "content_claims", ["evidence_key"]
    )

    op.add_column("project_invoices", sa.Column("proof_key", sa.String(length=200), nullable=True))
    op.add_column(
        "project_invoices", sa.Column("proof_filename", sa.String(length=150), nullable=True)
    )
    op.add_column(
        "project_invoices", sa.Column("proof_content_type", sa.String(length=120), nullable=True)
    )
    op.add_column("project_invoices", sa.Column("proof_size", sa.BigInteger(), nullable=True))
    op.add_column(
        "project_invoices", sa.Column("proof_checksum", sa.String(length=64), nullable=True)
    )
    op.create_unique_constraint(
        op.f("uq_project_invoices_proof_key"), "project_invoices", ["proof_key"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_project_invoices_proof_key"), "project_invoices", type_="unique")
    op.drop_column("project_invoices", "proof_checksum")
    op.drop_column("project_invoices", "proof_size")
    op.drop_column("project_invoices", "proof_content_type")
    op.drop_column("project_invoices", "proof_filename")
    op.drop_column("project_invoices", "proof_key")

    op.drop_constraint(op.f("uq_content_claims_evidence_key"), "content_claims", type_="unique")
    op.drop_column("content_claims", "evidence_checksum")
    op.drop_column("content_claims", "evidence_size")
    op.drop_column("content_claims", "evidence_content_type")
    op.drop_column("content_claims", "evidence_filename")
    op.drop_column("content_claims", "evidence_key")
