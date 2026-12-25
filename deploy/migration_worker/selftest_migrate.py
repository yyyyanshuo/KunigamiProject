#!/usr/bin/env python3
"""Offline checks for migrate.py: synthetic old/new sites, a fake COS and a fake systemctl.

Run from the repository root:  .venv/bin/python -I deploy/migration_worker/selftest_migrate.py
"""
import hashlib
import json
import os
import pwd
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cryptography.fernet import Fernet

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EMAIL = 'Synthetic.Person@example.test'
SECRET = 'sk-synthetic-secret-0001'
NICK = '合成昵称'
OLD_HOST = 'oldbucket-1.cos.ap-test.myqcloud.com'
NEW_HOST = 'newbucket-2.cos.ap-test.myqcloud.com'
SERVICES = ['sakiglobal.service', 'sakiglobal-task.service', 'sakiglobal-agent.service']


def db(path, *statements):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    for statement in statements:
        conn.execute(*statement) if isinstance(statement, tuple) else conn.execute(statement)
    conn.commit()
    conn.close()


def build(root):
    old, code, new, test = root / 'old', root / 'code', root / 'new', root / 'test'
    keys = Fernet.generate_key(), Fernet.generate_key()
    for d in (old, code, test):
        d.mkdir(parents=True)
    (old / '.env').write_text('COS_SECRET_ID=id-old\nCOS_SECRET_KEY=key-old\nCOS_REGION=ap-test\n'
                              f'COS_BUCKET=oldbucket-1\nCREDENTIAL_ENCRYPTION_KEYS={keys[0].decode()}\n'
                              'OPENROUTER_BASE_URL_OLD=https://relay.example.com/v1/\n')
    (code / '.env').write_text('COS_SECRET_ID=id-new\nCOS_SECRET_KEY=key-new\nCOS_REGION=ap-test\n'
                               f'COS_BUCKET=newbucket-2\nCREDENTIAL_ENCRYPTION_KEYS={keys[1].decode()}\n'
                               f'SAKI_DATA_ROOT={new}\n')
    db(old / 'configs/users.db', 'CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, password_hash TEXT, display_name TEXT)',
       ("INSERT INTO users VALUES (262, ?, 'HASHSECRET', ?)", (EMAIL, NICK)),
       "INSERT INTO users VALUES (2620, 'other@example.test', 'H', 'x')")
    db(new / 'configs/users.db',
       'CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, password_hash TEXT, display_name TEXT, auth_version INTEGER, is_frozen INTEGER)',
       "INSERT INTO users VALUES (1, 'admin@example.test', 'H', 'a', 1, 0)",
       ("INSERT INTO users VALUES (19, ?, 'H2', ?, 3, 0)", (' ' + EMAIL.lower(), NICK)),
       'CREATE TABLE legal_consents (id INTEGER PRIMARY KEY, user_id INT)')

    home = old / 'users/262'
    for d in ('configs', 'characters/c1/prompts', 'voice_calls', 'logs'):
        (home / d).mkdir(parents=True)
    (home / 'configs/characters.json').write_text(json.dumps(
        {'c1': {'name': NICK, 'avatar': f'https://{OLD_HOST}/users/262/avatar.png'}}, ensure_ascii=False, indent=2))
    # ensure_ascii JSON with escaped slashes and sentence punctuation right after the URL
    (home / 'configs/notes.json').write_text(
        '{"x": "\\u770b https:\\/\\/' + OLD_HOST.replace('/', '\\/') + '\\/users\\/262\\/p\\/1.png\\u3002"}')
    (home / 'configs/user_settings.json').write_text(json.dumps({'current_user_name': NICK, 'password': 'plain'}))
    token = Fernet(keys[0]).encrypt(SECRET.encode()).decode()
    (home / 'configs/credentials.json').write_text(json.dumps(
        {'version': 1, 'providers': {'gemini': {'ciphertext': token, 'last_four': '0001', 'updated_at': 't'}}}))
    (home / 'configs/api_settings.json').write_text(json.dumps(
        {'active_route': 'relay', 'routes': {'relay': {'relay_provider': 'old'}}}))
    (home / 'configs/characters.json.state.lock').write_text('')
    (home / 'agent_state.json').write_text('{"running": true}')
    persona = home / 'characters/c1/prompts/persona.md'
    persona.write_bytes(f'第一行\r\n头像 ![a](https://{OLD_HOST}/users/262/avatar.png)\r\n'.encode())
    persona.chmod(0o640)
    (home / 'configs/.save-x.tmp').write_text('half-written')
    escaped = json.dumps({'img': f'https://{OLD_HOST}/users/262/p/2.png'}).replace('/', '\\/')
    db(home / 'characters/c1/chat.db',
       'CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, content TEXT NOT NULL, timestamp DATETIME)',
       ("INSERT INTO messages (role, content) VALUES ('user', ?)", (f'图 https://{OLD_HOST}/users/262/p/2.png',)),
       ("INSERT INTO messages (role, content) VALUES ('assistant', ?)", (escaped,)),
       ("INSERT INTO messages (role, content) VALUES ('assistant', ?)", ('普通消息',)))
    db(home / 'voice_calls/calls.db', 'CREATE TABLE voice_calls (call_id TEXT PRIMARY KEY)')
    (home / 'logs/api.log').write_text('ok\n')
    (old / 'users/2620').mkdir(parents=True)
    (old / 'users/2620/keep.txt').write_text(f'https://{OLD_HOST}/users/2620/x.png')

    target = new / 'users/19'
    for d in ('characters', 'groups', 'configs', 'logs', 'voice_calls'):
        (target / d).mkdir(parents=True)
    for name in ('characters.json', 'groups.json', 'user_settings.json', 'read_status.json'):
        (target / 'configs' / name).write_text('{}\n')
    (target / 'configs/api_settings.json').write_text('{"version": 2}\n')
    (target / 'configs/global_user_persona.md').write_text('')
    (target / 'configs/characters.json.state.lock').write_text('')
    db(target / 'voice_calls/calls.db', 'CREATE TABLE voice_calls (call_id TEXT PRIMARY KEY)')
    (target / 'annual_report').mkdir()
    (target / 'annual_report/2026.json').write_text('{"meta": {"version": 1, "year": 2026}}')
    (new / 'users/1').mkdir(parents=True)
    (new / 'users/1/mine.txt').write_text('other user')

    for key, data in (('users/262/avatar.png', b'A' * 10), ('users/262/p/1.png', b'B' * 20),
                      ('users/262/p/2.png', b'C' * 30), ('users/262/extra.png', b'D' * 5),
                      ('users/2620/x.png', b'E')):
        path = test / 'cos/oldbucket-1' / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (test / 'cos/newbucket-2').mkdir(parents=True)
    (test / 'services.json').write_text(json.dumps({u: 'active' for u in SERVICES}))
    return old, code, new, test, keys


def hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file()}


def main():
    me = pwd.getpwuid(os.geteuid()).pw_name
    failures = []

    def check(cond, label):
        print(('PASS ' if cond else 'FAIL ') + label)
        if not cond:
            failures.append(label)

    with tempfile.TemporaryDirectory(prefix='saki-migrate-selftest-') as tmp:
        root = Path(tmp)
        old, code, new, test, keys = build(root)
        target = new / 'users/19'
        old_before, target_before, other_before = hashes(old), hashes(target), hashes(new / 'users/1')
        log = test / 'systemctl.log'
        outputs = []

        def run(*args, user=me, **extra):
            env = dict(os.environ, MIGRATION_OLD_ROOT=str(old), MIGRATION_NEW_CODE=str(code),
                       MIGRATION_NEW_ROOT=str(new), MIGRATION_TEST_DIR=str(test),
                       MIGRATION_TEST_SYSTEMD_USER=user, **extra)
            result = subprocess.run([sys.executable, '-I', '-B', str(REPO / 'services/migration_engine.py'), *args],
                                    capture_output=True, text=True, env=env, timeout=120)
            text = result.stdout + result.stderr
            outputs.append(text)
            return result.returncode, text

        def stage(**extra):
            time.sleep(1.1)  # batch names carry seconds
            code_, text = run('stage', '262', '19', **extra)
            batch = text.split('STAGE_OK batch=')[1].split('；')[0] if 'STAGE_OK' in text else None
            return code_, text, batch

        def refused(label, text, needle):
            check('STOP' in text and needle in text, label)
            if needle not in text:
                print(text)

        code_, text = run('stage', '262', '19', user='someone-else')
        refused('refuses a different service user', text, '须用同一身份执行')

        journal = old / 'users/262/configs/.model-credential-commit.json'
        journal.write_text('{}')
        _, text, _ = stage()
        refused('refuses interrupted-write journals bound to the old account', text, '未完成写入')
        journal.unlink()

        busy = old / 'users/262/characters/c1/chat.db-journal'
        busy.write_bytes(b'x')
        _, text, _ = stage()
        refused('refuses a source that has an open SQLite journal (not quiet)', text, '一直在变化')
        busy.unlink()

        stray = old / 'users/262/configs/stray.md'
        stray.write_text(f'https://{OLD_HOST}/users/262/missing.png')
        _, text, _ = stage()
        refused('refuses links to objects missing from the old bucket', text, '不在旧桶里')
        check(not any((test / 'cos/newbucket-2').rglob('*')), 'a refused link check wrote nothing to the new bucket')
        stray.unlink()

        extra = target / 'configs/credentials.json'
        extra.write_text('{}')
        _, text, _ = stage()
        refused('refuses a target account that already has content', text, '非默认文件')
        extra.unlink()

        _, text, _ = stage(MIGRATION_TEST_CORRUPT_PUT='1')
        refused('refuses when the uploaded object reads back differently', text, '读回的内容不一致')
        for p in (test / 'cos/newbucket-2').rglob('*'):
            if p.is_file():
                p.unlink()

        clash = test / 'cos/newbucket-2/users/19/avatar.png'
        clash.parent.mkdir(parents=True, exist_ok=True)
        clash.write_bytes(b'different')
        _, text, _ = stage()
        refused('never overwrites a different object in the new bucket', text, '内容不同')
        clash.unlink()

        check(not log.exists(), 'no stage attempt touched the services')
        code_, text, batch = stage()
        check(code_ == 0 and batch is not None, 'stage succeeds')
        if batch is None:
            print(text)
            return 1
        bdir = new / 'migration-backups' / batch
        stage_dir = bdir / 'stage'
        newcos = test / 'cos/newbucket-2'
        check(sorted(p.relative_to(newcos).as_posix() for p in newcos.rglob('*') if p.is_file())
              == ['users/19/avatar.png', 'users/19/extra.png', 'users/19/p/1.png', 'users/19/p/2.png'],
              'all own objects copied to users/19/, nothing from users/2620/')
        check((newcos / 'users/19/p/2.png').read_bytes() == b'C' * 30, 'object bytes preserved')
        chars = json.loads((stage_dir / 'configs/characters.json').read_text())
        check(chars['c1']['avatar'] == f'https://{NEW_HOST}/users/19/avatar.png', 'JSON link rewritten (host and uid)')
        check(chars['c1']['name'] == NICK, 'other JSON content untouched')
        notes = json.loads((stage_dir / 'configs/notes.json').read_text())
        check(notes['x'] == f'看 https://{NEW_HOST}/users/19/p/1.png。', 'escaped JSON link rewritten, punctuation kept')
        check('\\u770b' in (stage_dir / 'configs/notes.json').read_text(), 'original JSON escaping style kept')
        check((stage_dir / 'characters/c1/prompts/persona.md').read_bytes()
              == f'第一行\r\n头像 ![a](https://{NEW_HOST}/users/19/avatar.png)\r\n'.encode(),
              'Markdown link rewritten, CRLF line endings kept')
        check(not (stage_dir / 'configs/.save-x.tmp').exists(), 'leftover temp files left behind')
        conn = sqlite3.connect(stage_dir / 'characters/c1/chat.db')
        rows = [r[0] for r in conn.execute('SELECT content FROM messages ORDER BY id')]
        conn.close()
        check(rows[0] == f'图 https://{NEW_HOST}/users/19/p/2.png', 'SQLite text cell rewritten')
        check(json.loads(rows[1].replace('\\/', '/'))['img'] == f'https://{NEW_HOST}/users/19/p/2.png',
              'JSON-escaped link inside SQLite rewritten')
        check(rows[2] == '普通消息', 'other messages untouched')
        cred = json.loads((stage_dir / 'configs/credentials.json').read_text())['providers']['gemini']
        check(Fernet(keys[1]).decrypt(cred['ciphertext'].encode()).decode() == SECRET, 'API key re-encrypted with the new key')
        try:
            Fernet(keys[0]).decrypt(cred['ciphertext'].encode())
            check(False, 'old key no longer opens the staged credential')
        except Exception:
            check(True, 'old key no longer opens the staged credential')
        check(cred['last_four'] == '0001' and cred['updated_at'] == 't', 'credential metadata kept')
        check('password' not in json.loads((stage_dir / 'configs/user_settings.json').read_text()),
              'plaintext login password removed from settings')
        check(not (stage_dir / 'agent_state.json').exists() and not list(stage_dir.rglob('*.lock')),
              'runtime state and lock files left behind')
        check(json.loads((stage_dir / 'configs/groups.json').read_text()) == {}
              and (stage_dir / 'configs/global_user_persona.md').exists(), 'missing defaults filled from the target')
        check(hashes(old) == old_before and hashes(target) == target_before, 'stage changed neither site')
        check(not log.exists(), 'stage did not touch the services')
        check('当前线路=relay；relay_provider=old' in text, 'route summary reported for the relay decision')
        check('主机 relay.example.com' in text, 'old relay address pinned and reported by host only')
        resolved = subprocess.run(
            [sys.executable, '-I', '-c',
             'import json, sys, types; sys.path.insert(0, sys.argv[1]); '
             'sys.modules["core.runtime"] = types.SimpleNamespace(DATA_ROOT="."); '  # skip its env checks
             'from core.model_settings import normalize_config; '
             'c = normalize_config(json.load(open(sys.argv[2]))); print(c["active_route"], c["routes"]["custom"]["base_url"])',
             str(REPO), str(stage_dir / 'configs/api_settings.json')],
            capture_output=True, text=True, env=dict(os.environ, SAKI_DATA_ROOT=str(test)), cwd=str(test))
        check(resolved.stdout.split() == ['custom', 'https://relay.example.com/v1'],
              'new site code resolves her route to the same address')
        check('年度报告：1 份' in text and not (stage_dir / 'annual_report').exists(),
              'nightly annual report of the empty account is accepted, not carried over')

        timers = test / 'timers.json'
        timers.write_text(json.dumps({'saki-weekly-backup.timer': {'next': time.time() + 120, 'running': False,
                                                                     'program': ['backup.sh']}}))
        _, text = run('apply', '262', '19', batch)
        refused('apply refuses when a backup is due within 10 minutes', text, '10 分钟内要运行')
        timers.write_text(json.dumps({'saki-weekly-backup.timer': {'next': 0, 'running': True, 'program': []}}))
        _, text = run('apply', '262', '19', batch)
        refused('apply refuses while a backup job runs', text, '正在运行')
        check(not log.exists() and not (new / 'migration-backups' / batch / 'APPLYING').exists(),
              'timer refusals did not stop the site or start the commit')
        timers.write_text(json.dumps({'saki-weekly-backup.timer': {'next': time.time() + 86400, 'running': False,
                                                                     'program': ['backup.sh']}}))

        state = old / 'users/262/logs/api.log'
        st = state.stat()
        state.write_text('changed\n')
        _, text = run('apply', '262', '19', batch)
        refused('apply refuses when the old account changed after stage', text, '暂存后有变化')
        check(not log.exists(), 'refused apply did not stop the site')
        state.write_text('ok\n')
        os.utime(state, ns=(st.st_atime_ns, st.st_mtime_ns))

        code_, text = run('apply', '262', '19', batch)
        check(code_ == 0 and 'APPLY_OK' in text, 'apply succeeds')
        if 'APPLY_OK' not in text:
            print(text)
        calls = log.read_text().splitlines() if log.exists() else []
        check(calls == ['stop sakiglobal-agent.service sakiglobal-task.service sakiglobal.service',
                        'start sakiglobal.service sakiglobal-task.service sakiglobal-agent.service'],
              'services stopped in reverse order and restarted')
        check(hashes(target) == hashes(stage_dir), 'live account equals the staged tree')
        check(hashes(bdir / 'target-before/19') == target_before, 'fresh default directory kept in the batch')
        check(not (target / 'annual_report').exists(), 'stale annual report not live after apply')
        check((target / 'characters/c1/prompts/persona.md').stat().st_mode & 0o777 == 0o640, 'source file modes kept')
        check(all(p.stat().st_gid == target.stat().st_gid for p in target.rglob('*')), 'group matches the account directory')
        conn = sqlite3.connect(new / 'configs/users.db')
        version = conn.execute('SELECT auth_version FROM users WHERE id=19').fetchone()[0]
        others = conn.execute('SELECT auth_version FROM users WHERE id=1').fetchone()[0]
        conn.close()
        check(version == 4 and others == 1, 'auth_version bumped for this account only')
        check(hashes(old) == old_before and hashes(new / 'users/1') == other_before, 'old site and other accounts unchanged')

        code_, text = run('verify', '262', '19', batch)
        check(code_ == 0 and 'VERIFY_OK' in text, 'verify passes after apply')
        check('指向新桶本人对象的引用 5 处，对象都在：True' in text, 'verify resolves every new link')
        _, text = run('apply', '262', '19', batch)
        refused('the same batch is never applied twice', text, '不重复提交')

        log.unlink()
        code_, text = run('rollback', '262', '19', batch)
        check(code_ == 0 and 'ROLLBACK_OK' in text, 'rollback succeeds')
        check(hashes(target) == target_before, 'rollback restores the default directory')
        check(log.read_text().count('start ') == 1, 'rollback restarts the services')

        for point, expect_version in (('after_move', 5), ('after_install', 5), ('after_auth', 6)):
            _, text, batch2 = stage()
            check(batch2 is not None and '新桶已有且一致的对象：4' in text, f'restage reuses identical objects ({point})')
            code_, text = run('apply', '262', '19', batch2, MIGRATION_TEST_FAIL_AT=point)
            check(code_ != 0 and '已放回原样' in text, f'failure {point}: reports restore')
            check(hashes(target) == target_before, f'failure {point}: default directory back in place')
            states = json.loads((test / 'services.json').read_text())
            check(all(states[u] == 'active' for u in SERVICES), f'failure {point}: services running again')
            check((new / 'migration-backups' / batch2 / 'FAILED').exists(), f'failure {point}: FAILED record written')
            conn = sqlite3.connect(new / 'configs/users.db')
            version = conn.execute('SELECT auth_version FROM users WHERE id=19').fetchone()[0]
            conn.close()
            check(version == expect_version, f'failure {point}: auth_version never goes down')
            code_, text = run('verify', '262', '19', batch2)
            check(code_ != 0 and 'VERIFY_FAILED' in text, f'failure {point}: verify does not pass a reverted batch')

        # A stop request in the middle of the swap is held until the account and services are consistent.
        _, text, batch3 = stage()
        code_, text = run('apply', '262', '19', batch3, MIGRATION_TEST_FAIL_AT='sigterm_after_move')
        bdir3 = new / 'migration-backups' / batch3
        states = json.loads((test / 'services.json').read_text())
        check(code_ == -15, 'SIGTERM mid-swap is delivered only afterwards')
        check(hashes(target) == hashes(bdir3 / 'stage') and (bdir3 / 'APPLIED').exists()
              and not (bdir3 / 'APPLYING').exists(), 'SIGTERM mid-swap: the swap completed consistently')
        check(all(states[u] == 'active' for u in SERVICES), 'SIGTERM mid-swap: services restarted before exit')
        code_, text = run('rollback', '262', '19', batch3)
        check(code_ == 0 and hashes(target) == target_before, 'rollback after the interrupted run restores defaults')

        check(hashes(old) == old_before, 'old site byte-identical after every step')
        check((test / 'cos/oldbucket-1/users/2620/x.png').read_bytes() == b'E', 'other users\' objects untouched')
        joined = '\n'.join(outputs)
        for secret in (EMAIL, EMAIL.lower(), NICK, SECRET, 'HASHSECRET', 'id-old', 'key-old', 'key-new',
                       'avatar.png', 'p/1.png', 'plain', keys[0].decode(), keys[1].decode()):
            check(secret not in joined, f'output omits {secret[:8]}…')
        if failures:
            print(joined[-4000:])
    print(f'\n{"FAILED" if failures else "ALL PASS"}: {len(failures)} failure(s)')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
