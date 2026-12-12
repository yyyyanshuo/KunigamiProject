#!/usr/bin/env python3
"""Offline checks for inventory.py with synthetic old/new sites and a fake COS.

Run from the repository root:  .venv/bin/python -I deploy/migrations/user-262/selftest.py
"""
import hashlib
import json
import os
import pwd
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet

HERE = Path(__file__).resolve().parent
EMAIL = 'Synthetic.Person@example.test'
SECRET_API_KEY = 'sk-synthetic-secret-0001'
NICK = '合成昵称'


def db(path, *statements):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    for statement in statements:
        conn.execute(*statement) if isinstance(statement, tuple) else conn.execute(statement)
    conn.commit()
    conn.close()


def build(root):
    old, code, new = root / 'old', root / 'code', root / 'new'
    old_key, new_key = Fernet.generate_key(), Fernet.generate_key()
    host_old = 'oldbucket-1.cos.ap-test.myqcloud.com'
    host_new = 'newbucket-2.cos.ap-test.myqcloud.com'
    (old).mkdir(parents=True)
    code.mkdir()
    (old / '.env').write_text('COS_SECRET_ID=id-old\nCOS_SECRET_KEY=key-old\nCOS_REGION=ap-test\n'
                              f'COS_BUCKET=oldbucket-1\nCREDENTIAL_ENCRYPTION_KEYS={old_key.decode()}\n')
    (code / '.env').write_text('COS_SECRET_ID=id-new\nCOS_SECRET_KEY=key-new\nCOS_REGION=ap-test\n'
                               f'COS_BUCKET=newbucket-2\nCREDENTIAL_ENCRYPTION_KEYS={new_key.decode()}\n'
                               f'SAKI_DATA_ROOT={new}\n')
    users_sql = 'CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, password_hash TEXT, display_name TEXT, created_at TEXT)'
    db(old / 'configs/users.db', users_sql,
       ("INSERT INTO users VALUES (262, ?, 'HASHSECRET', ?, 't')", (EMAIL, NICK)),
       "INSERT INTO users VALUES (2620, 'other@example.test', 'H', 'x', 't')")
    db(new / 'configs/users.db', users_sql,
       "INSERT INTO users VALUES (1, 'admin@example.test', 'H', 'a', 't')",
       ("INSERT INTO users VALUES (9, ?, 'H2', ?, 't')", ('  ' + EMAIL.lower() + ' ', NICK)),
       'CREATE TABLE legal_consents (id INTEGER PRIMARY KEY, user_id INT, document_type TEXT, document_version TEXT, accepted_at TEXT)')
    home = old / 'users/262'
    for d in ('configs', 'characters/c1', 'groups/g1/x'):
        (home / d).mkdir(parents=True)
    (home / 'configs/characters.json').write_text(json.dumps({'c1': {'name': NICK, 'avatar': f'https://{host_old}/users/262/avatar.png', 'square_published_id': 'sq1'}}))
    (home / 'configs/groups.json').write_text(json.dumps({'g1': {}}))
    (home / 'configs/user_settings.json').write_text(json.dumps({'current_user_name': NICK, 'password': 'plain'}))
    token = Fernet(old_key).encrypt(SECRET_API_KEY.encode()).decode()
    (home / 'configs/credentials.json').write_text(json.dumps({'version': 1, 'providers': {'gemini': {'ciphertext': token, 'last_four': '0001'}}}))
    (home / 'configs/api_settings.json').write_text(json.dumps({'route': 'x'}))
    (home / 'notes.md').write_text(f'see https:\\/\\/{host_old}\\/users\\/262\\/gone.png and /static/uploads/a.png')
    db(home / 'characters/c1/chat.db', 'CREATE TABLE messages (id INTEGER, content TEXT, img BLOB)',
       ("INSERT INTO messages VALUES (1, ?, NULL)", (f'图 https://{host_old}/users/262/p/1.png 和 https://{host_old}/stickers/cat/1.gif',)),
       ("INSERT INTO messages VALUES (2, ?, x'00')", (f'https://{host_new}/users/9/z.png //other.cos.x.myqcloud.com/a.png',)))
    (old / 'static/uploads').mkdir(parents=True)
    (old / 'static/uploads/a.png').write_bytes(b'x')
    db(old / 'configs/forums.db', 'CREATE TABLE forums (id INTEGER PRIMARY KEY, user_id INT, title TEXT, posts_json TEXT, created_at TEXT)',
       "INSERT INTO forums VALUES (1, 262, 't', '[]', 't')", "INSERT INTO forums VALUES (2, 9, 't', '[]', 't')")
    db(new / 'configs/forums.db', 'CREATE TABLE forums (id INTEGER PRIMARY KEY, user_id INT, title TEXT, posts_json TEXT, created_at TEXT, background_config_json TEXT)',
       'CREATE TABLE forum_backgrounds (id INTEGER PRIMARY KEY, user_id INT, name TEXT, snapshot_json TEXT, created_at TEXT)')
    db(old / 'configs/square.db', 'CREATE TABLE characters (id TEXT PRIMARY KEY, name TEXT, avatar TEXT, author_email TEXT, author_user_id INTEGER)',
       ("INSERT INTO characters VALUES ('sq1', 'n', ?, NULL, 262)", (f'https://{host_old}/users/262/avatar.png',)),
       ("INSERT INTO characters VALUES ('sq2', 'n', '/static/square_avatars/b.png', ?, NULL)", (EMAIL.upper(),)),
       ("INSERT INTO characters VALUES ('sq3', 'n', 'x', ?, 77)", (EMAIL,)),
       'CREATE TABLE likes (user_id INT, character_id TEXT)', "INSERT INTO likes VALUES (262, 'zz')")
    db(new / 'configs/square.db', 'CREATE TABLE characters (id TEXT PRIMARY KEY, name TEXT, avatar TEXT, author_email TEXT, author_user_id INTEGER, aliases TEXT)',
       "INSERT INTO characters VALUES ('sq2', 'other', 'x', 'o@example.test', 1, '[]')")
    for d in ('characters', 'groups', 'configs', 'logs'):
        (new / 'users/9' / d).mkdir(parents=True)
    for name in ('characters.json', 'groups.json', 'user_settings.json', 'read_status.json'):
        (new / 'users/9/configs' / name).write_text('{}\n')
    (new / 'users/9/configs/api_settings.json').write_text('{}\n')
    (new / 'users/9/configs/global_user_persona.md').write_text('')
    fake = root / 'cos.json'
    fake.write_text(json.dumps({
        'oldbucket-1': {'users/262/avatar.png': 10, 'users/262/p/1.png': 20, 'users/262/p/2.png': 30,
                        'users/2620/x.png': 5, 'stickers/cat/1.gif': 1},
        'newbucket-2': {},
    }))
    return old, code, new, fake


def snapshot(root):
    return {p: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file() and p.name != 'cos.json'}


def run(root, old, code, new, fake, user, uid='262'):
    env = dict(os.environ, MIGRATION_OLD_ROOT=str(old), MIGRATION_NEW_CODE=str(code), MIGRATION_NEW_ROOT=str(new),
               MIGRATION_BACKUPS=str(root / 'nobackups'), MIGRATION_TEST_FAKE_COS=str(fake),
               MIGRATION_TEST_SYSTEMD_USER=user)
    script = (HERE / 'inventory.py').read_bytes()
    return subprocess.run([sys.executable, '-I', '-B', '-', uid], input=script, capture_output=True, env=env)


def main():
    me = pwd.getpwuid(os.geteuid()).pw_name
    failures = []

    def check(cond, label):
        print(('PASS ' if cond else 'FAIL ') + label)
        if not cond:
            failures.append(label)

    with tempfile.TemporaryDirectory(prefix='saki-migration-selftest-') as tmp:
        root = Path(tmp)
        old, code, new, fake = build(root)
        before = snapshot(root)

        refused = run(root, old, code, new, fake, 'someone-else')
        check(refused.returncode != 0 and b'STOP' in refused.stderr + refused.stdout, 'refuses a different service user')

        result = run(root, old, code, new, fake, me)
        text = result.stdout.decode()
        check(result.returncode == 0 and 'INVENTORY_OK old=262 new=9' in text, 'finds the target account by email server-side')
        for secret in (EMAIL, EMAIL.lower(), NICK, SECRET_API_KEY, 'HASHSECRET', 'id-old', 'key-old', 'key-new', 'plain'):
            check(secret not in text, f'output omits {secret[:6]}…')
        check('旧站钥匙可解 1，新站钥匙可解 0' in text, 'credential decrypt counts')
        check("user_settings 中的明文旧字段：['password']" in text, 'legacy plaintext field reported by name')
        check('users/262/ 对象 3 个' in text, 'paginated old prefix listing excludes users/2620/')
        check('旧桶链接：4' in text, 'old bucket URLs counted, JSON-escaped included')
        check("'users/本人/': 3" in text and "'stickers/': 1" in text, 'old bucket URL classes')
        check('新桶链接：1' in text and '其他 myqcloud 链接：1' in text, 'new and other hosts separated')
        check('引用到的本人私有对象 3 个，其中旧桶里找不到 1 个' in text, 'missing referenced objects')
        check('/static/uploads/ (旧代码目录有文件)' in text, 'local static paths resolved')
        check('SQLite 中非空 BLOB 单元：1' in text, 'BLOB cells counted, not rewritten')
        check('广场本人投稿 2 个' in text, 'square authorship rule excludes rows owned by another id')
        check('旧投稿 ID 已被占用：1 个' in text, 'square id conflicts')
        check('forums：本人 1 条' in text, 'forum rows by owner')
        check('非初始默认文件 0 个' in text, 'fresh target workspace recognised')
        check(snapshot(root) == before, 'no file created or changed')
        if failures:
            print(text)
            print(result.stderr.decode())
    print(f'\n{"FAILED" if failures else "ALL PASS"}: {len(failures)} failure(s)')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
