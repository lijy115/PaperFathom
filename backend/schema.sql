-- D1 migration 1. Counts are derived, including after moderation.
CREATE TABLE IF NOT EXISTS posts(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 type TEXT NOT NULL CHECK(type IN ('message','issue','reply')),
 parent INTEGER REFERENCES posts(id) ON DELETE CASCADE,
 issue_number INTEGER UNIQUE,
 nickname TEXT NOT NULL,
 title TEXT NOT NULL,
 content TEXT NOT NULL,
 status TEXT CHECK(status IN ('pending','progress','resolved','closed')),
 visibility TEXT NOT NULL CHECK(visibility IN ('public','review','hidden')),
 official INTEGER NOT NULL DEFAULT 0,
 fingerprint TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 CHECK((type='issue')=(issue_number IS NOT NULL) AND (type='issue')=(status IS NOT NULL)),
 CHECK((type='reply')=(parent IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS feed ON posts(parent,visibility,created_at);
CREATE INDEX IF NOT EXISTS repeated ON posts(fingerprint,created_at);
CREATE TABLE IF NOT EXISTS likes(
 post INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
 proof TEXT NOT NULL, PRIMARY KEY(post,proof)
);
CREATE TABLE IF NOT EXISTS actions(
 id INTEGER PRIMARY KEY, post INTEGER NOT NULL, action TEXT NOT NULL,
 value TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit ON actions(post,created_at);
CREATE TABLE IF NOT EXISTS throttle(
 bucket TEXT PRIMARY KEY, hits INTEGER NOT NULL, expiry INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS numbering(value INTEGER PRIMARY KEY);
INSERT OR IGNORE INTO numbering SELECT 0 WHERE NOT EXISTS(SELECT 1 FROM numbering);
CREATE TRIGGER IF NOT EXISTS issue_created AFTER INSERT ON posts WHEN NEW.type='issue'
 BEGIN UPDATE numbering SET value=NEW.issue_number; END;
CREATE TRIGGER IF NOT EXISTS touch_parent AFTER INSERT ON posts WHEN NEW.type='reply' AND NEW.visibility='public'
 BEGIN UPDATE posts SET updated_at=NEW.created_at WHERE id=NEW.parent; END;
