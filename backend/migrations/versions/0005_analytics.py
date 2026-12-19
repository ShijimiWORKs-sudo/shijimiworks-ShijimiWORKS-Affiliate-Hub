"""Manual performance, costs, immutable weekly reports and mock reservations."""
from alembic import op

revision="0005_analytics"
down_revision="0004_publications"
branch_labels=None
depends_on=None


def upgrade():
    op.execute("""CREATE TABLE metrics (
        id TEXT PRIMARY KEY, provider_id TEXT NOT NULL REFERENCES providers(id),
        channel_id TEXT REFERENCES channels(id), scope_key TEXT NOT NULL,
        period_start TEXT NOT NULL, period_end TEXT NOT NULL CHECK(period_end>period_start),
        currency TEXT NOT NULL, impressions INTEGER CHECK(impressions>=0), clicks INTEGER CHECK(clicks>=0),
        orders INTEGER CHECK(orders>=0), approved_orders INTEGER CHECK(approved_orders>=0),
        commission_minor INTEGER, correction_reason TEXT NOT NULL, source_ref TEXT NOT NULL,
        imported_at TEXT NOT NULL, supersedes_id TEXT REFERENCES metrics(id), active BOOLEAN NOT NULL DEFAULT 1)""")
    op.execute("""CREATE UNIQUE INDEX ix_metrics_active ON metrics(provider_id,scope_key,period_start,period_end,currency) WHERE active=1""")
    op.execute("CREATE INDEX ix_metrics_period ON metrics(active,period_start,period_end)")
    op.execute("""CREATE TABLE costs (
        id TEXT PRIMARY KEY, service TEXT NOT NULL, amount_jpy INTEGER NOT NULL CHECK(amount_jpy>=0),
        incurred_on TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('estimated','reserved','actual','cancelled')),
        reference TEXT NOT NULL, created_at TEXT NOT NULL)""")
    op.execute("CREATE INDEX ix_costs_period ON costs(incurred_on,status)")
    op.execute("""CREATE TABLE work_logs (
        id TEXT PRIMARY KEY, worked_on TEXT NOT NULL, minutes INTEGER NOT NULL CHECK(minutes BETWEEN 0 AND 1440),
        task TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL)""")
    op.execute("CREATE INDEX ix_work_logs_date ON work_logs(worked_on)")
    op.execute("""CREATE TABLE weekly_reports (
        id TEXT PRIMARY KEY, week_start TEXT NOT NULL, version_no INTEGER NOT NULL,
        snapshot TEXT NOT NULL, suggestions TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('draft','accepted','rejected')),
        decided_at TEXT, decision_reason TEXT, created_at TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 1, UNIQUE(week_start,version_no))""")
    # No HTTP route exposes this mock ledger and no money is spent.
    op.execute("""CREATE TABLE mock_reservations (
        id TEXT PRIMARY KEY, idem_key TEXT NOT NULL UNIQUE, month TEXT NOT NULL,
        estimate_jpy INTEGER NOT NULL CHECK(estimate_jpy>=0), created_at TEXT NOT NULL)""")


def downgrade():
    for table in ("mock_reservations","weekly_reports","work_logs","costs","metrics"):
        op.drop_table(table)
