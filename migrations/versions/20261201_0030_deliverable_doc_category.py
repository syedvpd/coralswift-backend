"""add deliverable value to partner_doc_category check constraint

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-01 09:15:00
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

_OLD = (
    "category::text = ANY (ARRAY["
    "'registration_proof'::character varying, "
    "'operating_history'::character varying, "
    "'employee_strength'::character varying, "
    "'financial_statements'::character varying, "
    "'service_portfolio'::character varying, "
    "'infrastructure_summary'::character varying, "
    "'client_references'::character varying, "
    "'authorized_contact'::character varying]::text[])"
)
_NEW = (
    "category::text = ANY (ARRAY["
    "'registration_proof'::character varying, "
    "'operating_history'::character varying, "
    "'employee_strength'::character varying, "
    "'financial_statements'::character varying, "
    "'service_portfolio'::character varying, "
    "'infrastructure_summary'::character varying, "
    "'client_references'::character varying, "
    "'authorized_contact'::character varying, "
    "'deliverable'::character varying]::text[])"
)


def upgrade() -> None:
    op.drop_constraint("partner_doc_category", "partner_documents", type_="check")
    op.create_check_constraint("partner_doc_category", "partner_documents", _NEW)


def downgrade() -> None:
    op.drop_constraint("partner_doc_category", "partner_documents", type_="check")
    op.create_check_constraint("partner_doc_category", "partner_documents", _OLD)
