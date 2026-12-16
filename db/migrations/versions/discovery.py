from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "002"
down_revision = "001"


def upgrade():
    op.add_column("opportunities", sa.Column("import_key", sa.String()))
    op.add_column("opportunities", sa.Column("discovery", JSONB()))
    op.create_unique_constraint("uq_import_key", "opportunities", ["import_key"])


def downgrade():
    op.drop_constraint("uq_import_key", "opportunities", type_="unique")
    op.drop_column("opportunities", "discovery")
    op.drop_column("opportunities", "import_key")
