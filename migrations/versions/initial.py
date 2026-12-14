from alembic import op

revision="001"
down_revision=None

def upgrade():
    for sql in [
        "CREATE TABLE users (id SERIAL PRIMARY KEY, username VARCHAR UNIQUE NOT NULL, digest VARCHAR NOT NULL, role VARCHAR NOT NULL CHECK(role IN ('student','coordinator')))",
        "CREATE TABLE opportunities (id SERIAL PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users, title VARCHAR NOT NULL, deadline DATE NOT NULL, description VARCHAR NOT NULL)",
        "CREATE TABLE checklist_items (id SERIAL PRIMARY KEY, opportunity INTEGER NOT NULL REFERENCES opportunities ON DELETE CASCADE, label VARCHAR NOT NULL, mandatory BOOLEAN NOT NULL, UNIQUE(opportunity,label))",
        "CREATE TABLE applications (id SERIAL PRIMARY KEY, student INTEGER NOT NULL REFERENCES users, opportunity INTEGER NOT NULL REFERENCES opportunities ON DELETE CASCADE, UNIQUE(student,opportunity))",
        "CREATE TABLE completed (application INTEGER REFERENCES applications ON DELETE CASCADE, item INTEGER REFERENCES checklist_items ON DELETE CASCADE, PRIMARY KEY(application,item))"
    ]:
        op.execute(sql)

def downgrade():
    for name in ["completed","applications","checklist_items","opportunities","users"]:
        op.drop_table(name)
