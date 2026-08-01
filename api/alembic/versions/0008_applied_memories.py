"""record which memories generated an artifact

Day 5 retrieves active memories into the tailor and draft prompts. Which memories shaped a given
artifact has to live on the artifact itself: memories can be deactivated later, and both the review
UI and the demo need to say "these are the learned rules that produced this text" long after the
ledger has moved on.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

TABLES = ("drafts", "resume_versions")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "applied_memory_ids",
                JSONB(),
                nullable=False,
                server_default="[]",
            ),
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "applied_memory_ids")
