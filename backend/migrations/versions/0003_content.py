"""Content generation, immutable revisions and human review."""
from alembic import op

revision = "0003_content"
down_revision = "0002_products"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE prompt_templates (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL, instructions TEXT NOT NULL,
        created_at TEXT NOT NULL, UNIQUE(name,version))""")
    op.execute("""INSERT INTO prompt_templates VALUES ('default-v1','標準',1,
        '確認済み事実のみ。使用体験を推測せず、広告関係を明示する。','2026-12-20T00:00:00+00:00')""")
    op.execute("""CREATE TABLE ideas (
        id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id), generation_id TEXT NOT NULL,
        ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 3), angle TEXT NOT NULL, audience TEXT NOT NULL,
        rationale TEXT NOT NULL, evidence_ids TEXT NOT NULL, template_id TEXT NOT NULL REFERENCES prompt_templates(id),
        generation_json TEXT NOT NULL, UNIQUE(generation_id,ordinal))""")
    op.execute("""CREATE TABLE drafts (
        id TEXT PRIMARY KEY, product_id TEXT NOT NULL REFERENCES products(id), idea_id TEXT REFERENCES ideas(id),
        channel_id TEXT NOT NULL REFERENCES channels(id), article_type TEXT NOT NULL CHECK(article_type IN ('editorial','affiliate')),
        current_revision_id TEXT REFERENCES revisions(id), stable_slug TEXT NOT NULL UNIQUE)""")
    op.execute("""CREATE TABLE revisions (
        id TEXT PRIMARY KEY, draft_id TEXT NOT NULL REFERENCES drafts(id), revision_no INTEGER NOT NULL,
        title TEXT NOT NULL, body TEXT NOT NULL, claims TEXT NOT NULL, unknowns TEXT NOT NULL,
        risk_flags TEXT NOT NULL, disclosure TEXT NOT NULL, content_hash TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('draft','review','approved','withdrawn')),
        supersedes_id TEXT REFERENCES revisions(id), template_version TEXT NOT NULL REFERENCES prompt_templates(id),
        generation_json TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(draft_id,revision_no))""")
    for name, target, key in (("revision_evidence","evidence","evidence_id"),("revision_links","affiliate_links","link_id")):
        op.execute(f"""CREATE TABLE {name} (revision_id TEXT NOT NULL REFERENCES revisions(id),
            {key} TEXT NOT NULL REFERENCES {target}(id), snapshot_hash TEXT NOT NULL,
            PRIMARY KEY(revision_id,{key}))""")
    op.execute("""CREATE TABLE validations (
        id TEXT PRIMARY KEY, revision_id TEXT NOT NULL REFERENCES revisions(id), input_hash TEXT NOT NULL,
        policy_hash TEXT NOT NULL, result TEXT NOT NULL, issues TEXT NOT NULL, checked_at TEXT NOT NULL)""")
    op.execute("""CREATE TABLE reviews (
        id TEXT PRIMARY KEY, revision_id TEXT NOT NULL REFERENCES revisions(id), validation_id TEXT NOT NULL REFERENCES validations(id),
        decision TEXT NOT NULL CHECK(decision IN ('approved','returned')), checklist TEXT NOT NULL, reason TEXT,
        reviewer TEXT NOT NULL, decided_at TEXT NOT NULL, content_hash TEXT NOT NULL, policy_hash TEXT NOT NULL)""")
    op.execute("""CREATE TABLE approval_invalidations (
        review_id TEXT PRIMARY KEY REFERENCES reviews(id), reason TEXT NOT NULL, invalidated_at TEXT NOT NULL, note TEXT)""")
    # Permanent invalidation even if policy later reverts; DB triggers are atomic with the underlying change.
    for table, predicate in (
        ("evidence","d.product_id=NEW.product_id"), ("affiliate_links","d.product_id=NEW.product_id"),
        ("products","d.product_id=NEW.id"), ("categories","p.category_id=NEW.id"),
        ("providers","p.provider_id=NEW.id"), ("channels","d.channel_id=NEW.id"),
        ("provider_channels","p.provider_id=NEW.provider_id AND d.channel_id=NEW.channel_id"),
        ("settings","1=1"),
    ):
        for event in (("UPDATE","INSERT") if table in ("evidence","affiliate_links","provider_channels") else ("UPDATE",)):
            op.execute(f"""CREATE TRIGGER invalidate_{table}_{event.lower()} AFTER {event} ON {table}
                BEGIN INSERT OR IGNORE INTO approval_invalidations(review_id,reason,invalidated_at)
                SELECT rv.id,'{table.upper()}_CHANGED',strftime('%Y-%m-%dT%H:%M:%fZ','now')
                FROM reviews rv JOIN revisions r ON r.id=rv.revision_id JOIN drafts d ON d.id=r.draft_id
                JOIN products p ON p.id=d.product_id WHERE rv.decision='approved' AND ({predicate}); END""")
    op.execute("CREATE INDEX ix_drafts_product ON drafts(product_id)")
    op.execute("CREATE INDEX ix_reviews_revision ON reviews(revision_id,decided_at)")
    op.execute("CREATE INDEX ix_validations_revision ON validations(revision_id,checked_at)")


def downgrade():
    for table in ("evidence","affiliate_links","products","categories","providers","channels","provider_channels","settings"):
        for event in ("update","insert"):
            op.execute(f"DROP TRIGGER IF EXISTS invalidate_{table}_{event}")
    for table in ("approval_invalidations","reviews","validations","revision_links","revision_evidence",
                  "revisions","drafts","ideas","prompt_templates"):
        op.execute(f"DROP TABLE {table}")
