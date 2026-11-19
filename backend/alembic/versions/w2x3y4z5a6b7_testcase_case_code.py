"""test_cases.case_code

Revision ID: w2x3y4z5a6b7
Revises: v1w2x3y4z5a6
Create Date: 2026-11-19

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "w2x3y4z5a6b7"
down_revision: Union[str, Sequence[str], None] = "v1w2x3y4z5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("test_cases", sa.Column("case_code", sa.String(length=32), nullable=True))
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, project_id FROM test_cases ORDER BY project_id ASC, id ASC")
    ).fetchall()
    counters: dict[int, int] = {}
    for row in rows:
        project_id = int(row[1])
        number = counters.get(project_id, 0) + 1
        counters[project_id] = number
        conn.execute(
            sa.text("UPDATE test_cases SET case_code = :code WHERE id = :id"),
            {"code": f"TC-{number:04d}", "id": int(row[0])},
        )
    with op.batch_alter_table("test_cases") as batch:
        batch.alter_column(
            "case_code",
            existing_type=sa.String(length=32),
            nullable=False,
        )
        batch.create_unique_constraint(
            "uq_test_cases_project_case_code",
            ["project_id", "case_code"],
        )


def downgrade() -> None:
    with op.batch_alter_table("test_cases") as batch:
        batch.drop_constraint("uq_test_cases_project_case_code", type_="unique")
        batch.drop_column("case_code")
