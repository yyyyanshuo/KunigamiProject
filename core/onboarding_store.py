"""No row means legacy account. Only explicit opt-in or creation enrolls users."""
import sqlite3
from contextlib import closing, contextmanager

import core.config


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS onboarding_progress(
        user_id INTEGER PRIMARY KEY, version INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'pending', welcome_shown_at TEXT,
        started_at TEXT, target_character_id TEXT, password_changed_at TEXT,
        first_reply_at TEXT, completed_at TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS onboarding_cleanup AFTER DELETE ON users
        BEGIN DELETE FROM onboarding_progress WHERE user_id=OLD.id; END""")


@contextmanager
def connection():
    with closing(sqlite3.connect(core.config.USERS_DB, timeout=2)) as db, db:
        db.row_factory = sqlite3.Row
        yield db


def read(uid):
    with connection() as db:
        db.execute('PRAGMA busy_timeout=100')
        row = db.execute("SELECT * FROM onboarding_progress WHERE user_id=?", (uid,)).fetchone()
        return dict(row) if row else {'status': 'existing_user'}


def password_changed(db, uid):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='onboarding_progress'").fetchone():
        db.execute("""UPDATE onboarding_progress SET password_changed_at=CURRENT_TIMESTAMP,
                      updated_at=CURRENT_TIMESTAMP WHERE user_id=?""", (uid,))


def transition(uid, action, target=None):
    with connection() as db:
        if action in ('start', 'restart'):
            # Legacy accounts opting in have no initial password requirement.
            db.execute("""INSERT OR IGNORE INTO onboarding_progress
                (user_id,password_changed_at) SELECT id,CURRENT_TIMESTAMP FROM users WHERE id=?""", (uid,))
            allowed = "status IN ('pending','deferred')" if action == 'start' else "status IN ('completed','skipped','deferred','pending')"
            return db.execute(f"""UPDATE onboarding_progress SET status='active',
                started_at=CURRENT_TIMESTAMP, completed_at=NULL, first_reply_at=NULL,
                updated_at=CURRENT_TIMESTAMP WHERE user_id=? AND {allowed}""", (uid,)).rowcount
        updates = {
            'welcome': ("status='deferred',welcome_shown_at=CURRENT_TIMESTAMP", "status='pending'"),
            'defer': ("status='deferred'", "status IN ('pending','deferred','active')"),
            'skip': ("status='skipped'", "status IN ('pending','deferred','active')"),
            'target': ("target_character_id=?", "status='active'"),
            'finish': ("status='completed',first_reply_at=CURRENT_TIMESTAMP,completed_at=CURRENT_TIMESTAMP",
                       "status='active' AND target_character_id=?"),
        }
        fields, condition = updates[action]
        args = (target, uid) if action == 'target' else (uid, target) if action == 'finish' else (uid,)
        return db.execute(f"""UPDATE onboarding_progress SET {fields},updated_at=CURRENT_TIMESTAMP
                              WHERE user_id=? AND {condition}""", args).rowcount

