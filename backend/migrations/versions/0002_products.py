"""Local research and product management."""
from alembic import op

revision = "0002_products"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""CREATE TABLE products (
        id TEXT PRIMARY KEY, provider_id TEXT REFERENCES providers(id),
        provider_product_id TEXT, title TEXT NOT NULL, normalized_title TEXT NOT NULL,
        category_id TEXT NOT NULL REFERENCES categories(id), description TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('active','inactive')), source_url TEXT, verified_at TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
        CHECK((provider_id IS NULL)=(provider_product_id IS NULL)),
        UNIQUE(provider_id,provider_product_id))""")
    op.execute("CREATE INDEX ix_product_search ON products(status,category_id,created_at,id)")
    op.execute("""CREATE TABLE evidence (
        id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id),
        kind TEXT NOT NULL, source_ref TEXT NOT NULL, fact TEXT NOT NULL, checked_at TEXT NOT NULL,
        permission TEXT NOT NULL, public_reference TEXT, valid_until TEXT, revoked BOOLEAN NOT NULL DEFAULT 0,
        version INTEGER NOT NULL DEFAULT 1)""")
    op.execute("CREATE INDEX ix_evidence_product ON evidence(product_id)")
    op.execute("""CREATE TABLE affiliate_links (
        id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id),
        provider_id TEXT NOT NULL REFERENCES providers(id), url TEXT NOT NULL, status TEXT NOT NULL,
        checked_at TEXT, valid_until TEXT, version INTEGER NOT NULL DEFAULT 1)""")
    op.execute("CREATE INDEX ix_link_product ON affiliate_links(product_id)")
    op.execute("""CREATE TABLE candidate_scores (
        id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id),
        relevance INTEGER NOT NULL CHECK(relevance BETWEEN 0 AND 2),
        evidence INTEGER NOT NULL CHECK(evidence BETWEEN 0 AND 2),
        value INTEGER NOT NULL CHECK(value BETWEEN 0 AND 2),
        novelty INTEGER NOT NULL CHECK(novelty BETWEEN 0 AND 2),
        eligibility INTEGER NOT NULL CHECK(eligibility BETWEEN 0 AND 2),
        total INTEGER NOT NULL CHECK(total=relevance+evidence+value+novelty+eligibility),
        rationale TEXT NOT NULL, blocked_reasons TEXT NOT NULL, evaluated_at TEXT NOT NULL,
        evaluator TEXT NOT NULL DEFAULT 'local-admin')""")
    op.execute("""CREATE TABLE import_batches (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, digest TEXT NOT NULL, normalized_digest TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('preview','committed','expired')),
        valid_rows TEXT NOT NULL, errors TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
        imported_count INTEGER NOT NULL DEFAULT 0)""")
    op.execute("CREATE INDEX ix_import_digest ON import_batches(kind,digest)")
    op.execute("CREATE INDEX ix_import_normalized ON import_batches(kind,normalized_digest,status)")

def downgrade():
    for table in ("import_batches","candidate_scores","affiliate_links","evidence","products"):
        op.drop_table(table)
