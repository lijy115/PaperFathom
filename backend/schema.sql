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
CREATE INDEX IF NOT EXISTS thread ON posts(parent,visibility,id);
CREATE INDEX IF NOT EXISTS queue ON posts(visibility,id);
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
-- A consistent multi-page export must see the same revision throughout.
CREATE TABLE IF NOT EXISTS board_revision(singleton INTEGER PRIMARY KEY CHECK(singleton=1), revision INTEGER NOT NULL);
INSERT OR IGNORE INTO board_revision VALUES(1,0);
CREATE TRIGGER IF NOT EXISTS version_post AFTER INSERT ON posts
 BEGIN UPDATE board_revision SET revision=revision+1; END;
CREATE TRIGGER IF NOT EXISTS version_edit AFTER UPDATE ON posts
 BEGIN UPDATE board_revision SET revision=revision+1; END;
CREATE TRIGGER IF NOT EXISTS version_remove AFTER DELETE ON posts
 BEGIN UPDATE board_revision SET revision=revision+1; END;
CREATE TRIGGER IF NOT EXISTS version_vote AFTER INSERT ON likes
 BEGIN UPDATE board_revision SET revision=revision+1; END;
CREATE TRIGGER IF NOT EXISTS version_unvote AFTER DELETE ON likes
 BEGIN UPDATE board_revision SET revision=revision+1; END;
CREATE INDEX IF NOT EXISTS expiry ON throttle(expiry);
CREATE TRIGGER IF NOT EXISTS issue_created AFTER INSERT ON posts WHEN NEW.type='issue'
 BEGIN UPDATE numbering SET value=NEW.issue_number; END;
CREATE TRIGGER IF NOT EXISTS touch_parent AFTER INSERT ON posts WHEN NEW.type='reply' AND NEW.visibility='public'
 BEGIN UPDATE posts SET updated_at=NEW.created_at WHERE id=NEW.parent; END;
-- Record moderation and the mutation in the same transaction, without reply text.
CREATE TRIGGER IF NOT EXISTS audit_state AFTER UPDATE OF status ON posts WHEN OLD.status IS NOT NEW.status
 BEGIN INSERT INTO actions(post,action,value,created_at) VALUES(NEW.id,'status',NEW.status,NEW.updated_at); END;
CREATE TRIGGER IF NOT EXISTS audit_visibility AFTER UPDATE OF visibility ON posts WHEN OLD.visibility IS NOT NEW.visibility
 BEGIN INSERT INTO actions(post,action,value,created_at) VALUES(NEW.id,'visibility',NEW.visibility,NEW.updated_at); END;
CREATE TRIGGER IF NOT EXISTS audit_answer AFTER INSERT ON posts WHEN NEW.official=1 AND NEW.type='reply'
 BEGIN INSERT INTO actions(post,action,value,created_at) VALUES(NEW.parent,'reply','official',NEW.created_at); END;
CREATE TRIGGER IF NOT EXISTS audit_removal AFTER DELETE ON posts
 BEGIN INSERT INTO actions(post,action,value,created_at) VALUES(OLD.id,'delete','removed',strftime('%Y-%m-%dT%H:%M:%fZ','now')); END;
