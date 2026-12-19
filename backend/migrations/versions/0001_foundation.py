"""Base configuration, provider/channel/category registry, jobs and audit."""
from alembic import op

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE settings (
      id INTEGER PRIMARY KEY CHECK(id=1), timezone TEXT NOT NULL DEFAULT 'Asia/Tokyo',
      budget_jpy INTEGER NOT NULL CHECK(budget_jpy=0), external_paused BOOLEAN NOT NULL,
      provider TEXT NOT NULL CHECK(provider IN ('mock','template')), version INTEGER NOT NULL
    )""")
    op.execute("INSERT INTO settings VALUES (1,'Asia/Tokyo',0,1,'mock',1)")
    op.execute("""CREATE TABLE providers (
      id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('not_registered','pending','suspended')),
      policy_url TEXT, checked_at TEXT, valid_until TEXT, version INTEGER NOT NULL DEFAULT 1
    )""")
    op.execute("""CREATE TABLE channels (
      id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('web','x')),
      label TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('draft','suspended')),
      public_url TEXT, checked_at TEXT, valid_until TEXT, version INTEGER NOT NULL DEFAULT 1
    )""")
    op.execute("""CREATE TABLE provider_channels (
      provider_id TEXT NOT NULL REFERENCES providers(id), channel_id TEXT NOT NULL REFERENCES channels(id),
      status TEXT NOT NULL CHECK(status IN ('pending','blocked')), checked_at TEXT, valid_until TEXT,
      disclosure TEXT, PRIMARY KEY(provider_id,channel_id)
    )""")
    op.execute("""CREATE TABLE categories (
      id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
      enabled BOOLEAN NOT NULL, prohibited BOOLEAN NOT NULL, version INTEGER NOT NULL DEFAULT 1
    )""")
    op.execute("""CREATE TABLE jobs (
      id TEXT PRIMARY KEY, type TEXT NOT NULL, idempotency_key TEXT NOT NULL,
      state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed','interrupted')),
      attempts INTEGER NOT NULL, created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
      error_code TEXT, UNIQUE(type,idempotency_key)
    )""")
    op.execute("""CREATE TABLE audit_events (
      id TEXT PRIMARY KEY, action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id TEXT,
      actor TEXT NOT NULL, request_id TEXT NOT NULL, before_state TEXT, after_state TEXT,
      result TEXT NOT NULL, timestamp TEXT NOT NULL
    )""")
    op.execute("CREATE INDEX ix_audit_timestamp ON audit_events(timestamp)")
    op.execute("CREATE INDEX ix_jobs_state ON jobs(state)")


def downgrade():
    for table in ("audit_events", "jobs", "categories", "provider_channels", "channels", "providers", "settings"):
        op.drop_table(table)
