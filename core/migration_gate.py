"""Persistent migration queue. Web handlers never import the privileged executor."""
import re
import sqlite3
import time
from contextlib import contextmanager

ACTIVE = ("checking", "staging", "installing", "verifying")


@contextmanager
def database(root):
    folder = root / "migration-backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    db = sqlite3.connect(folder / "queue.sqlite", timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY, email TEXT NOT NULL, actor INTEGER NOT NULL,
            state TEXT NOT NULL, message TEXT NOT NULL, updated INTEGER NOT NULL,
            revision INTEGER DEFAULT 1, old_id INTEGER, new_id INTEGER,
            fingerprint TEXT, approval TEXT, batch TEXT, creator INTEGER NOT NULL)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS single_open ON tasks(email)
                      WHERE state NOT IN ('cancelled','done')""")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()


def save(db, task_id, state, message, **fields):
    fields.update(state=state, message=message, updated=int(time.time()))
    assignments = ", ".join(f"{field}=?" for field in fields)
    db.execute(f"UPDATE tasks SET revision=revision+1, {assignments} WHERE id=?",
               (*fields.values(), task_id))


def request_job(db, data, actor):
    action = data.get("action")
    email = data.get("email")
    if action == "start":
        if not isinstance(email, str) or len(email) > 254:
            raise ValueError("请输入有效邮箱")
        email = email.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or data.get("ownership") is not True:
            raise ValueError("请核实账号归属并填写有效邮箱")
        if db.execute("SELECT 1 FROM tasks WHERE email=? AND state!='cancelled'", (email,)).fetchone():
            raise ValueError("该邮箱已有任务，请查看记录，勿重复迁移")
        db.execute("""INSERT INTO tasks(email,actor,creator,state,message,updated)
                      VALUES (?,?,?,'queued','已排队，等待后台检查',?)""", (email, actor, actor, int(time.time())))
        return
    if type(data.get("id")) is not int or type(data.get("revision")) is not int:
        raise ValueError("请刷新任务")
    job = db.execute("SELECT * FROM tasks WHERE id=? AND revision=?",
                     (data["id"], data["revision"])).fetchone()
    if not job:
        raise ValueError("任务状态已变化，请刷新核对")
    state = job["state"]
    if action == "cancel" and state in ("queued", "conflict", "identity", "blocked"):
        save(db, job["id"], "cancelled", "已取消，暂存和备份保留", actor=actor, approval=None)
    elif action == "retry" and state in ("blocked", "identity", "conflict"):
        save(db, job["id"], "queued", "等待重新检查", actor=actor, approval=None, batch=None)
    elif (action, state) in (("replace", "conflict"), ("confirm", "identity")):
        if email != job["email"] or not job["fingerprint"]:
            raise ValueError("请重新输入完整的目标邮箱确认")
        save(db, job["id"], "queued", "已确认，等待复核", actor=actor,
             approval=job["fingerprint"], batch=None)
    else:
        raise ValueError("当前状态不支持此操作")


def dashboard(root, data, actor):
    with database(root) as db:
        if data is not None:
            request_job(db, data, actor)
        rows = db.execute("""SELECT id,email,old_id,new_id,state,revision,message,updated,batch
            FROM tasks WHERE state NOT IN ('done','cancelled') OR id IN
            (SELECT id FROM tasks ORDER BY id DESC LIMIT 20) ORDER BY id DESC""")
        return [dict(row) for row in rows]


def claim(root):
    with database(root) as db:
        if db.execute("SELECT 1 FROM tasks WHERE state='review'").fetchone():
            return None
        row = db.execute("SELECT * FROM tasks WHERE state='queued' ORDER BY updated,id LIMIT 1").fetchone()
        if row:
            save(db, row["id"], "checking", "核对两站账号与数据")
            return dict(row)


def recover(root):
    # Called only under the exclusive worker lock. Never replay an uncertain swap.
    with database(root) as db:
        for job in db.execute("SELECT id,state FROM tasks").fetchall():
            if job["state"] in ACTIVE:
                if job["state"] in ("installing", "verifying"):
                    save(db, job["id"], "review", "切换或验收被中断，队列已暂停。请核对备份和服务，勿重复迁移")
                else:
                    save(db, job["id"], "blocked", "检查或暂存中断，可重新检查", approval=None)
