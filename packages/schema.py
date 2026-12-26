from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LATEST_SCHEMA_VERSION = 6


def upgrade_schema(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > LATEST_SCHEMA_VERSION:
        raise RuntimeError("Unknown database version")
    while version < LATEST_SCHEMA_VERSION:
        next_version = version + 1
        migration = ROOT / "migrations" / f"{next_version:03d}.sql"
        db.executescript(migration.read_text(encoding="utf-8"))
        updated_version = db.execute("PRAGMA user_version").fetchone()[0]
        if updated_version != next_version:
            raise RuntimeError("Database migration did not advance one version")
        version = updated_version
