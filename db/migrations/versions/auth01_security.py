from alembic import op
import sqlalchemy as sa

revision = "auth01"
down_revision = "name01"


def upgrade():
    # Bumped on password change so older JWTs stop working.
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    # Keyed by username, not user id, so unknown usernames lock exactly like real ones.
    op.create_table("login_attempts",
        sa.Column("username", sa.String(), primary_key=True),
        sa.Column("failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True)))
    # Soft delete: a withdrawn application keeps its checklist rows.
    op.add_column("applications", sa.Column("withdrawn_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("applications", "withdrawn_at")
    op.drop_table("login_attempts")
    op.drop_column("users", "token_version")
