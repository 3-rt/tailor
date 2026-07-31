"""separate board and run status"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

BOARD_STATUSES = (
    "saved",
    "researched",
    "drafted",
    "in_review",
    "ready",
    "submitted",
    "replied",
)
RUN_STATUSES = ("idle", "queued", "running", "completed", "failed")
STAGES = ("ingest", "research", "tailor", "draft")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    # Convert every old mixed status from the last valid checkpoint. An interrupted worker becomes
    # failed and retryable; application progress never advances past the data actually stored.
    op.execute(
        """
        UPDATE jobs
        SET run_status = CASE
            WHEN status = 'drafted' THEN 'completed'
            WHEN status IN (
                'failed',
                'running',
                'researching',
                'tailoring',
                'drafting'
            ) THEN 'failed'
            ELSE run_status
        END
        """
    )
    op.execute(
        """
        UPDATE jobs
        SET status = CASE
            WHEN state ? 'answers'
                AND state->'answers' <> 'null'::jsonb
                THEN 'drafted'
            WHEN state ? 'brief'
                AND state->'brief' <> 'null'::jsonb
                THEN 'researched'
            ELSE 'saved'
        END
        """
    )
    op.create_check_constraint(
        "ck_jobs_status",
        "jobs",
        f"status IN ({_quoted(BOARD_STATUSES)})",
    )
    op.create_check_constraint(
        "ck_jobs_run_status",
        "jobs",
        f"run_status IN ({_quoted(RUN_STATUSES)})",
    )
    op.create_check_constraint(
        "ck_jobs_current_stage",
        "jobs",
        f"current_stage IS NULL OR current_stage IN ({_quoted(STAGES)})",
    )


def downgrade() -> None:
    op.drop_constraint("ck_jobs_current_stage", "jobs", type_="check")
    op.drop_constraint("ck_jobs_run_status", "jobs", type_="check")
    op.drop_constraint("ck_jobs_status", "jobs", type_="check")
