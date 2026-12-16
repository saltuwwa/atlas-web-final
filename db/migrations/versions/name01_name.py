from alembic import op
import sqlalchemy as sa

revision = "name01"
down_revision = "google01"


def upgrade():
    op.add_column("users", sa.Column("name", sa.String()))


def downgrade():
    op.drop_column("users", "name")
