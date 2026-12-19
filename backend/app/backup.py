import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

SCHEMA = "0001_foundation"


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_db(path: Path):
    with closing(sqlite3.connect(path)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Database integrity check failed")
        if conn.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Foreign key check failed")
        if conn.execute("SELECT version_num FROM alembic_version").fetchone() != (SCHEMA,):
            raise ValueError("Schema version mismatch")


def backup(db: Path, root: Path) -> Path:
    if not db.is_file():
        raise ValueError("Missing database")
    root.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".backup-", dir=root))
    dest = root / ("backup-" + uuid4().hex)
    try:
        copy = stage / "app.db"
        with closing(sqlite3.connect(db)) as source, closing(sqlite3.connect(copy)) as target:
            source.backup(target)
            target.commit()
        inspect_db(copy)
        manifest = {"schema": SCHEMA, "utc": datetime.now(UTC).isoformat(),
                    "file": "app.db", "size": copy.stat().st_size, "sha256": checksum(copy)}
        (stage / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        os.replace(stage, dest)
        return dest
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def restore(source: Path, dest: Path):
    # New directory only, never mutate an active database.
    if dest.exists():
        raise ValueError("Restore destination must not exist")
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    old = source / "app.db"
    if (manifest.get("schema") != SCHEMA or manifest.get("file") != "app.db" or
            old.is_symlink() or old.stat().st_size != manifest.get("size") or checksum(old) != manifest.get("sha256")):
        raise ValueError("Backup manifest mismatch")
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".restore-", dir=dest.parent))
    try:
        shutil.copyfile(old, stage / "app.db")
        inspect_db(stage / "app.db")
        # Reserve the target exclusively instead of replacing an existing directory.
        dest.mkdir()
        try:
            os.replace(stage / "app.db", dest / "app.db")
        except OSError:
            dest.rmdir()
            raise
    finally:
        shutil.rmtree(stage)
