"""monotonic edit ordering

`edits.id` is a random UUID and `created_at` is transaction time, so ordering an append-only edit
log by (created_at, id) has no reliable tiebreaker. The current answer a reviewer sees depends on
picking the true newest edit, so edits get the same monotonic sequence `events` already relies on.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "edits",
        sa.Column(
            "seq",
            sa.BigInteger(),
            sa.Identity(always=False),
            nullable=False,
        ),
    )
    op.drop_index("ix_edits_draft_created_at", table_name="edits")
    op.create_index("ix_edits_draft_seq", "edits", ["draft_id", "seq"])


def downgrade() -> None:
    op.drop_index("ix_edits_draft_seq", table_name="edits")
    op.create_index("ix_edits_draft_created_at", "edits", ["draft_id", "created_at"])
    op.drop_column("edits", "seq")
