"""Record how long the detector took for each prediction (spec/09).

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("prediction", sa.Column("inference_ms", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("prediction", "inference_ms")
