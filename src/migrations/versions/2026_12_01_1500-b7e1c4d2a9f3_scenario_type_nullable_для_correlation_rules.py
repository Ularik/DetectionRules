"""scenario_type в correlation_rules может быть null

Движок больше не принимает scenario_type при создании правила корреляции,
поэтому в версии правила оно может отсутствовать.

Revision ID: b7e1c4d2a9f3
Revises: 8d3a6f2b9c4e
Create Date: 2026-12-01 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7e1c4d2a9f3'
down_revision: Union[str, Sequence[str], None] = '8d3a6f2b9c4e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column('correlation_rules', 'scenario_type', existing_type=sa.String(length=100), nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    # версии без scenario_type не дадут вернуть NOT NULL — подставляем заглушку
    op.execute("UPDATE correlation_rules SET scenario_type = 'unknown' WHERE scenario_type IS NULL")
    op.alter_column('correlation_rules', 'scenario_type', existing_type=sa.String(length=100), nullable=False)
