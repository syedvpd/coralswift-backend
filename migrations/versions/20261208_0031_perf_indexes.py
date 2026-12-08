"""add performance indexes on activities.created_at and partner_messages.project_id

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-08 09:22:00
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_activities_created_at", "activities", ["created_at", "id"], unique=False)
    op.create_index(
        "ix_partner_messages_project_created",
        "partner_messages",
        ["project_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_partner_messages_project_created", table_name="partner_messages")
    op.drop_index("ix_activities_created_at", table_name="activities")
