"""library entry grounding metadata"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "library_entries",
        sa.Column("category", sa.Text(), nullable=True),
    )
    op.add_column(
        "library_entries",
        sa.Column(
            "details",
            postgresql.JSONB(),
            nullable=False,
            server_default="{}",
        ),
    )
    op.execute(
        """
        WITH headings AS (
            SELECT
                id,
                trim(
                    BOTH '-' FROM regexp_replace(
                        lower(
                            regexp_replace(
                                split_part(content, E'\\n', 1),
                                '^##[[:space:]]*',
                                ''
                            )
                        ),
                        '[^a-z0-9]+',
                        '-',
                        'g'
                    )
                ) AS slug
            FROM library_entries
            WHERE split_part(content, E'\\n', 1) LIKE '## %'
        )
        UPDATE library_entries AS entry
        SET category = CASE
            WHEN headings.slug IN (
                'experience',
                'professional-experience',
                'work-experience',
                'employment',
                'employment-history',
                'work-history'
            ) THEN 'experience'
            WHEN headings.slug IN (
                'project',
                'projects',
                'personal-projects',
                'selected-projects',
                'portfolio'
            ) THEN 'projects'
            WHEN headings.slug IN (
                'skills',
                'technical-skills',
                'technologies'
            ) THEN 'skills'
            ELSE NULLIF(headings.slug, '')
        END
        FROM headings
        WHERE entry.id = headings.id
        """
    )
    op.create_index(
        "ix_library_entries_category",
        "library_entries",
        ["category"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_library_entries_category",
        table_name="library_entries",
    )
    op.drop_column("library_entries", "details")
    op.drop_column("library_entries", "category")
