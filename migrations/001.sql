BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS experiments(id INTEGER PRIMARY KEY, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, run INTEGER REFERENCES experiments(id), utc TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), t INTEGER, actor TEXT, kind TEXT, payload TEXT);
CREATE INDEX IF NOT EXISTS timeline ON events(run,id);
CREATE UNIQUE INDEX IF NOT EXISTS once_per_tick ON events(run,t,actor,kind) WHERE kind IN ('entrada','resultado','tick');
PRAGMA user_version=1;
COMMIT;
