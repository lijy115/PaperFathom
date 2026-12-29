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

-- Additive ownership migration. Legacy posts retain their IDs without assigning owners.
CREATE TABLE IF NOT EXISTS ownership(
 post INTEGER PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
 owner TEXT, tag TEXT,
 edit_count INTEGER NOT NULL DEFAULT 0 CHECK(edit_count IN (0,1)),
 edited_at TEXT, deleted_at TEXT,
 pending_edit TEXT, pending_key TEXT, pending_at TEXT,
 CHECK((owner IS NULL)=(tag IS NULL)),
 CHECK(owner IS NULL OR (length(owner)=64 AND length(tag)=8)),
 CHECK((edited_at IS NOT NULL)=edit_count),
 CHECK((pending_edit IS NULL)=(pending_key IS NULL) AND (pending_key IS NULL)=(pending_at IS NULL)),
 CHECK(pending_edit IS NULL OR (edit_count=0 AND owner IS NOT NULL AND length(pending_edit)>0)),
 CHECK(deleted_at IS NULL OR (owner IS NULL AND pending_edit IS NULL))
);
CREATE INDEX IF NOT EXISTS by_author ON ownership(owner,post);
CREATE INDEX IF NOT EXISTS proposals ON ownership(pending_key) WHERE pending_key IS NOT NULL;
CREATE TRIGGER IF NOT EXISTS owner_added AFTER INSERT ON ownership
 BEGIN UPDATE board_revision SET revision=revision+1; END;
CREATE TRIGGER IF NOT EXISTS owner_updated AFTER UPDATE ON ownership
 BEGIN UPDATE board_revision SET revision=revision+1; END;
CREATE TRIGGER IF NOT EXISTS owner_immutable BEFORE UPDATE ON ownership
 WHEN OLD.deleted_at IS NOT NULL OR NEW.edit_count<OLD.edit_count
 OR (OLD.edited_at IS NOT NULL AND OLD.edited_at IS NOT NEW.edited_at)
 OR (NEW.deleted_at IS NULL AND (OLD.owner IS NOT NEW.owner OR OLD.tag IS NOT NEW.tag))
 BEGIN SELECT RAISE(ABORT,'invalid authorship transition'); END;
CREATE TRIGGER IF NOT EXISTS change_once BEFORE UPDATE OF content ON posts
 WHEN NEW.content IS NOT OLD.content AND NOT EXISTS(
  SELECT 1 FROM ownership WHERE post=OLD.id AND
  ((deleted_at IS NOT NULL AND NEW.content='') OR
   (deleted_at IS NULL AND edit_count=0 AND NEW.content<>'' AND (owner IS NOT NULL OR OLD.official=1))))
 BEGIN SELECT RAISE(ABORT,'edit unavailable'); END;
CREATE TRIGGER IF NOT EXISTS changed_body AFTER UPDATE OF content ON posts
 WHEN NEW.content IS NOT OLD.content AND NEW.content<>''
 BEGIN
  INSERT INTO actions(post,action,value,created_at)
   SELECT post,CASE WHEN NEW.official=1 THEN 'edit_official' WHEN pending_edit IS NULL THEN 'edit' ELSE 'approve_edit' END,
    'edited',NEW.updated_at FROM ownership WHERE post=NEW.id;
  UPDATE ownership SET edit_count=1,edited_at=NEW.updated_at,pending_edit=NULL,pending_key=NULL,pending_at=NULL WHERE post=NEW.id;
 END;
CREATE TRIGGER IF NOT EXISTS proposal_log AFTER UPDATE OF pending_edit ON ownership
 WHEN NEW.pending_edit IS NOT OLD.pending_edit AND NEW.edit_count=0 AND NEW.deleted_at IS NULL
 BEGIN
  INSERT INTO actions(post,action,value,created_at) VALUES(NEW.post,
   CASE WHEN NEW.pending_edit IS NULL THEN 'reject_edit' ELSE 'edit_pending' END,
   CASE WHEN NEW.pending_edit IS NULL THEN 'rejected' ELSE 'review' END,
   coalesce(NEW.pending_at,strftime('%Y-%m-%dT%H:%M:%fZ','now')));
 END;
-- Redact in the same statement as the ownership check. A thread with even one
-- hidden or queued reply can never enter the cascading delete branch.
CREATE TRIGGER IF NOT EXISTS author_removal AFTER UPDATE OF deleted_at ON ownership
 WHEN OLD.deleted_at IS NULL AND NEW.deleted_at IS NOT NULL
 BEGIN
  DELETE FROM likes WHERE post=NEW.post;
  UPDATE posts SET nickname='',title='',content='',fingerprint='',updated_at=NEW.deleted_at WHERE id=NEW.post;
  INSERT INTO actions(post,action,value,created_at) VALUES(NEW.post,'author_delete','removed',NEW.deleted_at);
  DELETE FROM posts WHERE id=NEW.post AND NOT EXISTS(SELECT 1 FROM posts WHERE parent=NEW.post);
 END;
-- Older official replies already have a server-verified identity.
CREATE TRIGGER IF NOT EXISTS official_owner AFTER INSERT ON posts WHEN NEW.official=1
 BEGIN INSERT INTO ownership(post) VALUES(NEW.id); END;
INSERT OR IGNORE INTO ownership(post) SELECT id FROM posts WHERE official=1 AND type='reply';
