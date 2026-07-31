"""review workflow and memories"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

from app.config import settings

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

MEMORY_TYPES = ("voice_rule", "fact", "preference")
MEMORY_STATES = ("pending", "processing", "complete", "skipped", "failed")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("run_status", sa.Text(), nullable=False, server_default="idle"),
    )
    op.add_column("jobs", sa.Column("current_stage", sa.Text(), nullable=True))

    # Keep the old status untouched until Task 2 changes every runtime writer and test in one green
    # boundary. Backfill the new lifecycle for visibility without enforcing its final values yet.
    op.execute(
        """
        UPDATE jobs
        SET run_status = CASE
            WHEN status = 'drafted' THEN 'completed'
            WHEN status IN ('failed', 'running', 'researching', 'tailoring', 'drafting') THEN 'failed'
            ELSE 'idle'
        END
        """
    )

    op.add_column(
        "resume_versions",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.execute(
        """
        WITH ranked AS (
            SELECT id, row_number() OVER (
                PARTITION BY job_id ORDER BY created_at, id
            ) AS n
            FROM resume_versions
        )
        UPDATE resume_versions
        SET version = ranked.n
        FROM ranked
        WHERE resume_versions.id = ranked.id
        """
    )
    op.execute(
        """
        WITH ranked AS (
            SELECT id, row_number() OVER (
                PARTITION BY job_id, question ORDER BY created_at, id
            ) AS n
            FROM drafts
        )
        UPDATE drafts
        SET version = ranked.n
        FROM ranked
        WHERE drafts.id = ranked.id
        """
    )
    op.create_unique_constraint(
        "uq_resume_versions_job_version",
        "resume_versions",
        ["job_id", "version"],
    )
    op.create_unique_constraint(
        "uq_drafts_job_question_version",
        "drafts",
        ["job_id", "question", "version"],
    )

    op.create_table(
        "memories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False, server_default="global"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(settings.embed_dim), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            f"type IN ({_quoted(MEMORY_TYPES)})",
            name="ck_memories_type",
        ),
    )
    op.create_index(
        "ix_memories_active_created_at",
        "memories",
        ["active", "created_at"],
    )

    op.create_table(
        "edits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "draft_id",
            sa.Uuid(),
            sa.ForeignKey("drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("before_text", sa.Text(), nullable=False),
        sa.Column("after_text", sa.Text(), nullable=False),
        sa.Column("edit_distance", sa.Integer(), nullable=False),
        sa.Column(
            "memory_id",
            sa.Uuid(),
            sa.ForeignKey("memories.id", ondelete="SET NULL"),
            nullable=True,
            unique=True,
        ),
        sa.Column(
            "memory_status",
            sa.Text(),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("memory_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            f"memory_status IN ({_quoted(MEMORY_STATES)})",
            name="ck_edits_memory_status",
        ),
    )
    op.create_index("ix_edits_draft_created_at", "edits", ["draft_id", "created_at"])


def downgrade() -> None:
    op.drop_table("edits")
    op.drop_table("memories")
    op.drop_constraint(
        "uq_drafts_job_question_version",
        "drafts",
        type_="unique",
    )
    op.drop_constraint(
        "uq_resume_versions_job_version",
        "resume_versions",
        type_="unique",
    )
    op.drop_column("resume_versions", "version")
    op.drop_column("jobs", "current_stage")
    op.drop_column("jobs", "run_status")
