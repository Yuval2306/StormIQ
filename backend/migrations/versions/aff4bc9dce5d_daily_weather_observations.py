"""daily weather observations

Revision ID: aff4bc9dce5d
Revises: f332e38d75d4
Create Date: 2026-12-06 17:21:03.801150

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'aff4bc9dce5d'
down_revision: str | Sequence[str] | None = 'f332e38d75d4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Daily GHCN observations per station (decision D-46)."""
    op.create_table('daily_obs',
    sa.Column('station_id', sa.String(length=16), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('tmax_f', sa.Float(), nullable=True),
    sa.Column('tmin_f', sa.Float(), nullable=True),
    sa.Column('prcp_in', sa.Float(), nullable=True),
    sa.Column('snow_in', sa.Float(), nullable=True),
    sa.Column('snwd_in', sa.Float(), nullable=True),
    sa.Column('prcp_trace', sa.Boolean(), nullable=False),
    sa.Column('snow_trace', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('station_id', 'date')
    )


def downgrade() -> None:
        op.drop_table('daily_obs')
