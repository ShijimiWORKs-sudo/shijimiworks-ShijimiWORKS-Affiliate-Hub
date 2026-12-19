"""Private exports and manual publication ledger."""
from alembic import op

revision = "0004_publications"
down_revision = "0003_content"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE site_settings (
        id INTEGER PRIMARY KEY CHECK(id=1), site_name TEXT NOT NULL, contact_url TEXT NOT NULL,
        privacy_url TEXT NOT NULL, advertising_url TEXT NOT NULL, public_url TEXT NOT NULL, version INTEGER NOT NULL)""")
    op.execute("INSERT INTO site_settings VALUES (1,'','','','','',1)")
    op.execute("""CREATE TABLE exports (
        id TEXT PRIMARY KEY, job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id), manifest_hash TEXT,
        relative_dir TEXT, kind TEXT NOT NULL CHECK(kind IN ('preview','site')),
        status TEXT NOT NULL CHECK(status IN ('running','ready','failed','stale')),
        created_at TEXT NOT NULL, request_hash TEXT NOT NULL, policy_hash TEXT, error_code TEXT)""")
    op.execute("""CREATE TABLE export_revisions (
        export_id TEXT NOT NULL REFERENCES exports(id), revision_id TEXT NOT NULL REFERENCES revisions(id),
        path TEXT NOT NULL, content_hash TEXT NOT NULL, PRIMARY KEY(export_id,revision_id))""")
    op.execute("""CREATE TABLE sns_copies (
        id TEXT PRIMARY KEY, revision_id TEXT NOT NULL REFERENCES revisions(id), text_hash TEXT NOT NULL UNIQUE,
        policy_hash TEXT NOT NULL, created_at TEXT NOT NULL)""")
    op.execute("""CREATE TABLE publications (
        id TEXT PRIMARY KEY, revision_id TEXT NOT NULL REFERENCES revisions(id), export_id TEXT REFERENCES exports(id),
        channel_id TEXT NOT NULL REFERENCES channels(id), url TEXT NOT NULL, published_at TEXT NOT NULL,
        checked_at TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('published','withdrawal_pending','withdrawn','superseded')),
        withdrawn_at TEXT, notes TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
        UNIQUE(channel_id,url,revision_id))""")
    op.execute("""CREATE UNIQUE INDEX ix_publications_current ON publications(channel_id,url)
        WHERE status IN ('published','withdrawal_pending')""")
    op.execute("""CREATE TABLE publication_events (
        id TEXT PRIMARY KEY, publication_id TEXT NOT NULL REFERENCES publications(id),
        action TEXT NOT NULL, reason TEXT NOT NULL, confirmed BOOLEAN NOT NULL, created_at TEXT NOT NULL)""")
    op.execute("""CREATE TABLE revision_delivery (
        revision_id TEXT PRIMARY KEY REFERENCES revisions(id), state TEXT NOT NULL
        CHECK(state IN ('exported','published','withdrawn')))""")


def downgrade():
    for table in ("revision_delivery","publication_events","publications","sns_copies","export_revisions","exports","site_settings"):
        op.drop_table(table)
