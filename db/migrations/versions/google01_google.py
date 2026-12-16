from alembic import op
import sqlalchemy as sa

revision = "google01"
down_revision = "scout01"


def upgrade():
    op.add_column("users", sa.Column("email", sa.String()))
    op.add_column("users", sa.Column("google_sub", sa.String()))
    op.create_unique_constraint("uq_users_google_sub", "users", ["google_sub"])
    op.create_table(
        "google_tokens",
        sa.Column("student", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("refresh_token", sa.String()),
        sa.Column("scopes", sa.String(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["student"], ["users.id"], name="fk_google_tokens_student", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("student", name="pk_google_tokens"),
    )
    op.create_table(
        "calendar_events",
        sa.Column("student", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("synced", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["student"], ["users.id"], name="fk_calendar_events_student", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("student", "key", name="pk_calendar_events"),
    )


def downgrade():
    op.drop_table("calendar_events")
    op.drop_table("google_tokens")
    op.drop_constraint("uq_users_google_sub", "users", type_="unique")
    op.drop_column("users", "google_sub")
    op.drop_column("users", "email")
