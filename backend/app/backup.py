import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

SCHEMA = "0005_analytics"
SUPPORTED_SCHEMAS = {"0001_foundation", "0002_products", "0003_content", "0004_publications", SCHEMA}


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_db(path: Path):
    with closing(sqlite3.connect(path)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Database integrity check failed")
        if conn.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Foreign key check failed")
        row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
        if not row or row[0] not in SUPPORTED_SCHEMAS:
            raise ValueError("Schema version mismatch")
        return row[0]


def reject_redirect(path: Path):
    # Do not follow a symlink or Windows directory junction, including ancestors.
    absolute=path.absolute()
    for item in (absolute,*absolute.parents):
        if item.is_symlink() or item.is_junction():
            raise ValueError("Backup path must not be redirected")


def backup(db: Path, root: Path) -> Path:
    reject_redirect(db)
    reject_redirect(root)
    if not db.is_file():
        raise ValueError("Missing database")
    root.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".backup-", dir=root))
    dest = root / ("backup-" + uuid4().hex)
    try:
        copy = stage / "app.db"
        with closing(sqlite3.connect(db)) as source, closing(sqlite3.connect(copy)) as target:
            deadline=time.monotonic()+30
            def progress(status, remaining, total):
                if time.monotonic()>deadline:
                    raise TimeoutError("Backup timeout")
            source.backup(target,pages=128,progress=progress,sleep=.1)
            target.commit()
        schema = inspect_db(copy)
        manifest = {"schema": schema, "utc": datetime.now(UTC).isoformat(),
                    "file": "app.db", "size": copy.stat().st_size, "sha256": checksum(copy)}
        (stage / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        os.replace(stage, dest)
        return dest
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def restore(source: Path, dest: Path):
    # New directory only, never mutate an active database.
    reject_redirect(source)
    reject_redirect(dest)
    reject_redirect(source / "manifest.json")
    reject_redirect(source / "app.db")
    if dest.exists():
        raise ValueError("Restore destination must not exist")
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    old = source / "app.db"
    if (manifest.get("schema") not in SUPPORTED_SCHEMAS or manifest.get("file") != "app.db" or
            old.is_symlink() or old.stat().st_size != manifest.get("size") or checksum(old) != manifest.get("sha256")):
        raise ValueError("Backup manifest mismatch")
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".restore-", dir=dest.parent))
    try:
        shutil.copyfile(old, stage / "app.db")
        if inspect_db(stage / "app.db") != manifest["schema"]:
            raise ValueError("Schema manifest mismatch")
        # Reserve the target exclusively instead of replacing an existing directory.
        dest.mkdir()
        try:
            os.replace(stage / "app.db", dest / "app.db")
        except OSError:
            dest.rmdir()
            raise
    finally:
        shutil.rmtree(stage)
