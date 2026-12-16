from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"


def upgrade():
    op.add_column("applications", sa.Column("started", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("applications", "started")
