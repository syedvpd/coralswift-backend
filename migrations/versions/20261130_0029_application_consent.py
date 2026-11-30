"""add consent fields on portal_applications

Revision ID: 0029
Revises: 0028
Create Date: 2026-11-30 16:40:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("portal_applications", sa.Column("consent_accepted", sa.Boolean(), nullable=True))
    op.add_column(
        "portal_applications", sa.Column("consent_version", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "portal_applications", sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "portal_applications",
        sa.Column(
            "consent_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("portal_applications", "consent_user_id")
    op.drop_column("portal_applications", "consent_at")
    op.drop_column("portal_applications", "consent_version")
    op.drop_column("portal_applications", "consent_accepted")
