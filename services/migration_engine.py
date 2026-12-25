#!/usr/bin/env python3
"""Move one old-site (kunigami) account's private data into its SakiGlobal account.

Server side. The migration worker runs independently under the service user,
with the new site's venv, so a dropped SSH connection cannot stop it halfway:

    migrate.py stage    <old_uid> <new_uid>
    migrate.py apply    <old_uid> <new_uid> <batch>
    migrate.py verify   <old_uid> <new_uid> <batch>
    migrate.py rollback <old_uid> <new_uid> <batch>

stage     Copies users/<old>/ from the old site while proving nothing wrote to it
          (fingerprint before == after; SQLite through the backup API). In a private
          batch directory it then re-encrypts API keys in memory with the new site's
          key, copies the private COS objects users/<old>/... to the new bucket as
          users/<new>/... (additive, read back and hashed), and rewrites the links
          to them. The old site is only read; nothing the new site reads changes.
apply     Rechecks source, target and objects, stops the new site's three services,
          moves the fresh default users/<new>/ into the batch, moves the staged tree
          in, bumps the account's auth_version, verifies, and restarts the services
          that were running. On failure it puts the default directory back.
verify    Read-only comparison of the live directory with the staged result.
rollback  Puts the default directory back (copied objects stay).

Output is limited to counts, sizes and states: no email, nickname, key, ciphertext,
object key, file name inside the account, or content.
"""
import fcntl
import hashlib
import io
import ipaddress
import json
import mimetypes
import os
import pwd
import re
import shlex
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import time
import traceback
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

from dotenv import dotenv_values

OLD_ROOT = Path(os.environ.get('MIGRATION_OLD_ROOT', '/var/www/kunigami'))
NEW_CODE = Path(os.environ.get('MIGRATION_NEW_CODE', '/var/www/sakiglobal'))
NEW_ROOT = Path(os.environ.get('MIGRATION_NEW_ROOT', '/var/lib/sakiglobal'))
TEST = os.environ.get('MIGRATION_TEST_DIR')  # selftest only: fake COS, systemctl and service user
OLD_SERVICES = ('kunigami.service', 'kunigami-task.service', 'kunigami-agent.service')
NEW_SERVICES = ('sakiglobal.service', 'sakiglobal-task.service', 'sakiglobal-agent.service')
LOGIN_URL = 'https://hellosaki.com/login'
PAUSE = 0.05 if TEST else 20
SQLITE_MAGIC = b'SQLite format 3\x00'
SIDE_SUFFIXES = ('-wal', '-shm', '-journal')
TEXT_SUFFIXES = {'.json', '.jsonl', '.md', '.txt', '.csv', '.html', '.htm', '.log', '.yaml', '.yml'}
# Runtime state the new site recreates by itself: web-agent job state and lock files.
SKIP_NAMES = {'agent_state.json', 'agent_input.json'}
# Journals of interrupted writes. They are bound to the old account and must be
# resolved on the old site (by using it once) before the move.
REFUSE_NAMES = {'.model-credential-commit.json', 'characters.pending.json'}
DEFAULT_DIRS = ('characters', 'groups', 'configs', 'logs')
DEFAULT_FILES = ('characters.json', 'groups.json', 'user_settings.json', 'read_status.json',
                 'api_settings.json', 'global_user_persona.md')
EMPTY_JSON = {'characters.json': {}, 'groups.json': {}, 'user_settings.json': {}, 'read_status.json': {}}
PROVIDERS = {'gemini', 'openrouter', 'openai', 'anthropic', 'xai', 'deepseek', 'elevenlabs'}
PLAINTEXT_KEY_FIELDS = ('gemini_api_key', 'openrouter_api_key', 'elevenlabs_api_key',
                        'openai_api_key', 'anthropic_api_key', 'xai_api_key', 'deepseek_api_key')
MEDIA_SUFFIXES = {  # core/private_media.py
    '.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif', '.bmp', '.ico', '.svg',
    '.mp3', '.wav', '.ogg', '.oga', '.opus', '.webm', '.m4a', '.mp4', '.aac', '.flac',
}
RESOURCE_ID = re.compile(r'[A-Za-z0-9_-]{1,128}')  # core/user_resources.py
TAIL = r'[^\s"\'<>?#)\]\\]+'
TRAILING = '.,;:!，。！、；：）」』】”’》〉'


class Stop(Exception):
    pass


def out(text=''):
    print(text, flush=True)


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def qident(name):
    return '"' + name.replace('"', '""') + '"'


def ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)


def is_sqlite(path):
    with open(path, 'rb') as handle:
        return handle.read(16) == SQLITE_MAGIC


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except Exception:
        return None


def write_private_json(path, data):
    tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def table_names(conn):
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def row_count(path):
    conn = ro(path)
    try:
        return sum(conn.execute(f'SELECT COUNT(*) FROM {qident(t)}').fetchone()[0] for t in table_names(conn))
    finally:
        conn.close()


def logical_digest(path):
    conn = ro(path)
    try:
        result = {}
        for t in [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]:
            rows = sorted(repr(r) for r in conn.execute(f'SELECT * FROM {qident(t)}'))
            result[t] = (len(rows), sha_bytes('\n'.join(rows).encode('utf-8', 'surrogatepass')))
        return result
    finally:
        conn.close()


# ---------------------------------------------------------------- services

def fake_states():
    path = Path(TEST) / 'services.json'
    return json.loads(path.read_text()) if path.exists() else {}


def show(unit, *props):
    if TEST:
        return {'User': os.environ.get('MIGRATION_TEST_SYSTEMD_USER', ''), 'Group': '',
                'ActiveState': fake_states().get(unit, 'active')}
    args = ['systemctl', 'show', unit, '--no-pager']
    for prop in props:
        args += ['-p', prop]
    text = subprocess.run(args, capture_output=True, text=True, check=True, timeout=30).stdout
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def systemctl(verb, units):
    if not units:
        return
    if TEST:
        states = fake_states()
        for unit in units:
            states[unit] = 'active' if verb == 'start' else 'inactive'
        (Path(TEST) / 'services.json').write_text(json.dumps(states))
        with open(Path(TEST) / 'systemctl.log', 'a') as handle:
            handle.write(f'{verb} {" ".join(units)}\n')
        return
    subprocess.run(['sudo', '-n', 'systemctl', verb, *units], check=True, timeout=300)


def related_timers():
    """Timers of either site: name -> next run (epoch seconds, 0 if none), whether its job runs now,
    and the job's program names (no arguments, no paths)."""
    if TEST:
        path = Path(TEST) / 'timers.json'
        return json.loads(path.read_text()) if path.exists() else {}
    text = subprocess.run(['systemctl', 'list-units', '--all', '--type=timer', '--no-legend', '--plain'],
                          capture_output=True, text=True, timeout=30).stdout
    names = sorted(n for n in (line.split()[0] for line in text.splitlines() if line.strip())
                   if 'saki' in n or 'kunigami' in n)
    timers = {}
    for name in names:
        info = show(name, 'NextElapseUSecRealtime', 'Unit')
        job = show(info.get('Unit') or name[:-len('.timer')] + '.service', 'ActiveState', 'ExecStart')
        argv = re.search(r'argv\[\]=([^;]*)', job.get('ExecStart') or '')
        program = [Path(a).name for a in (argv.group(1).split() if argv else []) if not a.startswith('-')][:2]
        timers[name] = {'next': next_epoch(info.get('NextElapseUSecRealtime')),
                        'running': job.get('ActiveState') in ('active', 'activating', 'deactivating'),
                        'program': program}
    return timers


def next_epoch(text):
    """systemd prints e.g. 'Sun 2026-12-20 03:00:00 UTC'; empty or 'n/a' when nothing is due."""
    match = re.search(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\S+)', text or '')
    if not match:
        return 0
    from datetime import datetime, timezone
    when = datetime.strptime(match.group(1), '%Y-%m-%d %H:%M:%S')
    if match.group(2) == 'UTC':
        return when.replace(tzinfo=timezone.utc).timestamp()
    return time.mktime(when.timetuple())  # the server's local zone


def describe_timers(timers):
    if not timers:
        return '无'
    parts = []
    for name, info in sorted(timers.items()):
        when = time.strftime('%m-%d %H:%M', time.gmtime(info['next'] + 8 * 3600)) + ' 北京' if info['next'] else '无'
        parts.append(f'{name}（下次 {when}；{"正在运行" if info["running"] else "未在运行"}；'
                     f'程序 {" ".join(info["program"]) or "未知"}）')
    return '；'.join(parts)


def timers_in_the_way(margin=600):
    """Refuse a commit while a job of either site runs or is due within `margin` seconds."""
    now_s = time.time()
    return sorted(name for name, info in related_timers().items()
                  if info['running'] or (info['next'] and info['next'] - now_s < margin))


def wait_state(units, wanted, seconds=60):
    deadline = time.time() + seconds
    while True:
        states = {u: show(u, 'ActiveState').get('ActiveState') for u in units}
        if all(s in wanted for s in states.values()):
            return states
        if time.time() > deadline:
            raise RuntimeError('services did not reach the expected state')
        time.sleep(1)


# ---------------------------------------------------------------- config and COS

def effective_env(code_root, unit):
    """What the app sees: .env (loaded without override) < Environment= < EnvironmentFile= (files win in systemd)."""
    values = {k: v for k, v in dotenv_values(code_root / '.env').items() if v is not None}
    if TEST is None:
        text = subprocess.run(['systemctl', 'show', unit, '--no-pager', '-p', 'Environment', '-p', 'EnvironmentFiles'],
                              capture_output=True, text=True, check=True, timeout=30).stdout
        environment, files = '', []
        for line in text.splitlines():  # one EnvironmentFiles= line per file
            if line.startswith('Environment='):
                environment = line[len('Environment='):]
            elif line.startswith('EnvironmentFiles='):
                files.append(Path(line[len('EnvironmentFiles='):].split(' (')[0].lstrip('-')))
        for token in shlex.split(environment):
            if '=' in token:
                key, value = token.split('=', 1)
                values[key] = value
        for path in files:
            if path.is_file():
                values.update({k: v for k, v in dotenv_values(path).items() if v is not None})
    return values


def fernet(raw):
    from cryptography.fernet import Fernet, MultiFernet
    keys = [part.strip() for part in (raw or '').split(',') if part.strip()]
    if not keys:
        raise Stop('有一站没有配置 CREDENTIAL_ENCRYPTION_KEYS')
    return MultiFernet([Fernet(k.encode('ascii')) for k in keys])


class FakeCos:  # selftest only: objects are files under <TEST>/cos/<bucket>/<key>
    def __init__(self, root):
        self.root = Path(root)

    def list_objects(self, Bucket, Prefix, Marker='', MaxKeys=1000):
        base = self.root / Bucket
        keys = sorted(p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()) if base.is_dir() else []
        keys = [k for k in keys if k.startswith(Prefix) and k > Marker]
        page = keys[:2]  # tiny pages exercise pagination
        result = {'Contents': [{'Key': k, 'Size': str((base / k).stat().st_size)} for k in page],
                  'IsTruncated': 'true' if len(keys) > 2 else 'false'}
        if len(keys) > 2:
            result['NextMarker'] = page[-1]
        return result

    def get_object(self, Bucket, Key):
        data = (self.root / Bucket / Key).read_bytes()
        body = SimpleNamespace(get_raw_stream=lambda: io.BytesIO(data))
        return {'Body': body, 'Content-Type': mimetypes.guess_type(Key)[0] or 'application/octet-stream'}

    def put_object(self, Bucket, Body, Key, ContentType=None):
        if os.environ.get('MIGRATION_TEST_CORRUPT_PUT'):
            Body = Body + b'!'
        path = self.root / Bucket / Key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Body)
        return {}


def cos_client(env):
    if not all(env.get(k) for k in ('COS_SECRET_ID', 'COS_SECRET_KEY', 'COS_REGION', 'COS_BUCKET')):
        raise Stop('有一站的 COS 配置不完整')
    if TEST:
        return FakeCos(Path(TEST) / 'cos')
    from qcloud_cos import CosConfig, CosS3Client
    return CosS3Client(CosConfig(Region=env['COS_REGION'], SecretId=env['COS_SECRET_ID'],
                                 SecretKey=env['COS_SECRET_KEY']))


def list_prefix(client, bucket, prefix):
    marker, keys = '', {}
    while True:
        page = client.list_objects(Bucket=bucket, Prefix=prefix, Marker=marker, MaxKeys=1000)
        contents = page.get('Contents') or []
        for item in contents:
            if not item['Key'].startswith(prefix):
                raise Stop('COS 列表超出了指定前缀')
            keys[item['Key']] = int(item.get('Size') or 0)
        if str(page.get('IsTruncated', 'false')).lower() != 'true':
            return keys
        nxt = page.get('NextMarker') or (contents[-1]['Key'] if contents else '')
        if not nxt or nxt == marker:
            raise Stop('COS 列表翻页没有前进')
        marker = nxt


def get_object(client, bucket, key):
    obj = client.get_object(Bucket=bucket, Key=key)
    return obj['Body'].get_raw_stream().read(), obj.get('Content-Type')


# ---------------------------------------------------------------- context

def context(old_uid, new_uid):
    me = pwd.getpwuid(os.geteuid()).pw_name
    for unit in (OLD_SERVICES[0], NEW_SERVICES[0]):
        owner = show(unit, 'User').get('User') or 'root'
        if owner != me:
            raise Stop(f'{unit} 以 {owner} 运行，须用同一身份执行')
    env_old = effective_env(OLD_ROOT, OLD_SERVICES[0])
    env_new = effective_env(NEW_CODE, NEW_SERVICES[0])
    # core/runtime.py: unset means the code directory.
    if (NEW_CODE / (env_new.get('SAKI_DATA_ROOT') or '.')).resolve() != NEW_ROOT.resolve():
        raise Stop('新站有效数据根不是预期目录')
    if env_old.get('SAKI_DATA_ROOT'):
        raise Stop('旧站声明了 SAKI_DATA_ROOT，与盘点结果不符')
    conn = ro(OLD_ROOT / 'configs' / 'users.db')
    try:
        row = conn.execute('SELECT email FROM users WHERE id=?', (old_uid,)).fetchone()
    finally:
        conn.close()
    email = (row[0] or '').strip().lower() if row else ''
    if not email:
        raise Stop(f'旧站没有带邮箱的用户 {old_uid}')
    conn = ro(NEW_ROOT / 'configs' / 'users.db')
    try:
        ids = [r[0] for r in conn.execute('SELECT id FROM users WHERE lower(trim(email))=?', (email,))]
        consents = 0
        if 'legal_consents' in table_names(conn):
            consents = conn.execute('SELECT COUNT(*) FROM legal_consents WHERE user_id=?', (new_uid,)).fetchone()[0]
    finally:
        conn.close()
    if ids != [new_uid]:
        raise Stop(f'新站同邮箱账号不是恰好 {new_uid} 这一个')
    if (NEW_ROOT / 'configs' / 'account-lifecycle' / str(new_uid) / 'deleting').exists():
        raise Stop('新站账号正在注销流程中')
    ctx = SimpleNamespace(
        old_uid=old_uid, new_uid=new_uid, consents=consents,
        old_home=OLD_ROOT / 'users' / str(old_uid), target=NEW_ROOT / 'users' / str(new_uid),
        old_bucket=env_old['COS_BUCKET'] if env_old.get('COS_BUCKET') else None,
        new_bucket=env_new['COS_BUCKET'] if env_new.get('COS_BUCKET') else None,
        f_old=fernet(env_old.get('CREDENTIAL_ENCRYPTION_KEYS')),
        f_new=fernet(env_new.get('CREDENTIAL_ENCRYPTION_KEYS')),
        cos_old=cos_client(env_old), cos_new=cos_client(env_new),
        relay_env={k: bool(env_new.get(k)) for k in ('OPENROUTER_BASE_URL', 'OPENROUTER_BASE_URL_OLD')},
        relay_old={k: (env_old.get(k) or '').strip() for k in ('OPENROUTER_BASE_URL', 'OPENROUTER_BASE_URL_OLD')},
    )
    ctx.old_host = f'{ctx.old_bucket}.cos.{env_old["COS_REGION"]}.myqcloud.com'
    ctx.new_host = f'{ctx.new_bucket}.cos.{env_new["COS_REGION"]}.myqcloud.com'
    ctx.old_prefix, ctx.new_prefix = f'users/{old_uid}/', f'users/{new_uid}/'
    if ctx.old_host == ctx.new_host:
        raise Stop('新旧站是同一个桶，本执行器按不同桶编写')
    return ctx


def batch_root():
    base = NEW_ROOT / 'migration-backups'
    base.mkdir(mode=0o700, exist_ok=True)
    if base.stat().st_uid != os.geteuid():
        raise Stop('迁移暂存目录不归运行用户所有')
    return base


def take_lock(base, old_uid):
    handle = open(base / f'.user-{old_uid}.lock', 'a')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise Stop('另一个迁移步骤正在运行') from None
    return handle


def marker(batch, name, **data):
    write_private_json(batch / name, {'at': now(), **data})


# ---------------------------------------------------------------- trees

def walk(root):
    """{rel: ['d', mode] | ['f', mode, size, mtime_ns, sha256]}; refuses links, hard links and special files."""
    entries = {}
    if root.is_symlink():
        raise Stop('账号根目录不能为符号链接')
    def fail(error):
        raise error
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False, onerror=fail):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            st = path.lstat()
            rel = path.relative_to(root).as_posix()
            if stat.S_ISDIR(st.st_mode):
                entries[rel] = ['d', stat.S_IMODE(st.st_mode)]
            elif stat.S_ISREG(st.st_mode):
                if st.st_nlink > 1:
                    raise Stop('目录里有硬链接文件')
                entries[rel] = ['f', stat.S_IMODE(st.st_mode), st.st_size, st.st_mtime_ns, sha_file(path)]
            elif stat.S_ISLNK(st.st_mode):
                raise Stop('目录里有符号链接')
            else:
                raise Stop('目录里有特殊文件')
    return entries


def content_view(entries):
    return {rel: ('d',) if e[0] == 'd' else ('f', e[2], e[4]) for rel, e in entries.items()}


def diff_counts(before, after):
    a, b = content_view(before), content_view(after)
    return {'改动': sum(1 for k in a if k in b and a[k] != b[k]),
            '新增': sum(1 for k in b if k not in a), '删除': sum(1 for k in a if k not in b)}


def target_extras(ctx):
    """Files that are not what the new site writes for a fresh account."""
    extras = []
    for rel, e in walk(ctx.target).items():
        if e[0] == 'd':
            continue
        path, name = ctx.target / rel, rel.rsplit('/', 1)[-1]
        if rel.startswith('configs/') and rel.count('/') == 1:
            if name in EMPTY_JSON and load_json(path) == EMPTY_JSON[name]:
                continue
            if name == 'api_settings.json' and isinstance(load_json(path), dict):
                continue
            if name == 'global_user_persona.md' and e[2] == 0:
                continue
            if name.endswith('.lock'):
                continue
        if rel == 'voice_calls/calls.db' and is_sqlite(path) and row_count(path) == 0:
            continue
        if is_derived(rel):
            continue
        extras.append(rel)
    return extras


def is_derived(rel):
    """Recomputed nightly from the account's own data (services/annual_report.py): stays with
    the default directory in the batch, and the next nightly run rebuilds it from the moved data."""
    return re.fullmatch(r'annual_report/\d{4}\.json', rel) is not None


def check_target(ctx):
    if not ctx.target.is_dir():
        raise Stop('新站账号目录不存在；请先登录一次新站后台确认账号已生成工作区')
    if ctx.target.stat().st_uid != os.geteuid():
        raise Stop('新站账号目录不归运行用户所有')
    if hasattr(ctx, "validate"):
        ctx.validate()
        return
    extras = target_extras(ctx)
    if extras:
        tops = Counter(r.split('/', 1)[0] if '/' in r else '(根目录文件)' for r in extras)
        raise Stop(f'新站账号已有 {len(extras)} 个非默认文件（按目录：{dict(tops)}），不覆盖；先核对')


def copy_entry(src, dest, rel, entry):
    s, d = src / rel, dest / rel
    if entry[0] == 'd':
        d.mkdir(parents=True, exist_ok=True)
        return 'dir'
    d.parent.mkdir(parents=True, exist_ok=True)
    if is_sqlite(s):
        source, target = ro(s), sqlite3.connect(d)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        check = sqlite3.connect(d)
        try:
            if check.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise Stop('快照数据库完整性检查未通过')
        finally:
            check.close()
        return 'sqlite' if logical_digest(d) == logical_digest(s) else 'changed'
    data = s.read_bytes()
    if sha_bytes(data) != entry[4]:
        return 'changed'
    d.write_bytes(data)
    return 'file'


def take_snapshot(src, dest):
    for attempt in range(1, 4):
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(mode=0o700)
        try:
            before = walk(src)
            refused = [r for r in before if r.rsplit('/', 1)[-1] in REFUSE_NAMES]
            if refused:
                raise Stop(f'旧站目录里有 {len(refused)} 个未完成写入留下的日志文件（与旧账号绑定）；先核对，不迁')
            if not any(r.endswith(SIDE_SUFFIXES) for r in before):
                kinds = Counter(copy_entry(src, dest, rel, e) for rel, e in sorted(before.items()))
                if 'changed' not in kinds and walk(src) == before:
                    return before, kinds
        except FileNotFoundError:
            pass  # an entry vanished mid-walk: the directory is not quiet
        out(f'  旧站目录在复制时有变化或有未结束的数据库日志（第 {attempt} 次），{PAUSE:g} 秒后重试')
        time.sleep(PAUSE)
    raise Stop('旧站个人目录一直在变化：用户可能正在用旧站，或旧站后台正在写入。稍后重跑 stage')


# ---------------------------------------------------------------- links

class Links:
    """Find (and optionally rewrite) private object URLs of one bucket and one account prefix."""

    def __init__(self, host, uid, objects, to_host=None, to_uid=None):
        h = re.escape(host)
        self.plain = re.compile(r'((?:https?:)?//)' + h + r'/users/' + str(uid) + r'/(' + TAIL + ')')
        self.escaped = re.compile(r'((?:https?:)?\\/\\/)' + h + r'\\/users\\/' + str(uid)
                                  + r'\\/((?:[^\s"\'<>?#)\]\\]|\\/)+)')
        self.host, self.prefix, self.objects = host, f'users/{uid}/', objects
        self.to_plain = f'{to_host}/users/{to_uid}/' if to_host else None
        self.to_escaped = f'{to_host}\\/users\\/{to_uid}\\/' if to_host else None
        self.count, self.unresolved, self.referenced = Counter(), 0, set()

    def _resolve(self, suffix):
        # Sentence punctuation may directly follow a URL in chat text.
        candidate = suffix
        while candidate:
            key = self.prefix + unquote(candidate)
            if key in self.objects:
                return candidate, key
            if candidate[-1] not in TRAILING:
                break
            candidate = candidate[:-1]
        return None, None

    def rewrite(self, text, where):
        if self.host not in text:
            return text

        def plain(m):
            part, key = self._resolve(m.group(2))
            if part is None:
                self.unresolved += 1
                return m.group(0)
            self.count[where] += 1
            self.referenced.add(key)
            if not self.to_plain:
                return m.group(0)
            return m.group(1) + self.to_plain + m.group(2)

        def escaped(m):
            raw = m.group(2)
            part, key = self._resolve(raw.replace('\\/', '/'))
            if part is None or not raw.startswith(part.replace('/', '\\/')):
                self.unresolved += 1
                return m.group(0)
            self.count[where] += 1
            self.referenced.add(key)
            if not self.to_escaped:
                return m.group(0)
            return m.group(1) + self.to_escaped + raw

        return self.escaped.sub(escaped, self.plain.sub(plain, text))


def encodings(old, new):
    pairs = []
    for ascii_only in (False, True):
        a, b = json.dumps(old, ensure_ascii=ascii_only)[1:-1], json.dumps(new, ensure_ascii=ascii_only)[1:-1]
        for pair in ((a, b), (a.replace('/', '\\/'), b.replace('/', '\\/'))):
            if pair not in pairs:
                pairs.append(pair)
    return pairs


def rewrite_json(path, links, report):
    raw = path.read_bytes()
    bom = raw.startswith(b'\xef\xbb\xbf')
    text = raw.decode('utf-8-sig')
    data = json.loads(text)
    changed = {}

    def visit(value):
        if isinstance(value, str):
            new = links.rewrite(value, 'JSON 文件')
            if new != value:
                changed[value] = new
            return new
        if isinstance(value, list):
            return [visit(v) for v in value]
        if isinstance(value, dict):
            return {visit(k): visit(v) for k, v in value.items()}
        return value

    new_data = visit(data)
    if not changed:
        return
    new_text = text
    for old, new in sorted(changed.items(), key=lambda kv: -len(kv[0])):
        for a, b in encodings(old, new):
            new_text = new_text.replace(a, b)
    if json.loads(new_text) != new_data:
        # Unusual escaping: write the same data in the app's own JSON style instead.
        new_text = json.dumps(new_data, ensure_ascii=False, indent=2) + '\n'
        report['重新排版的 JSON 文件'] += 1
    if json.loads(new_text) != new_data:
        raise Stop('JSON 文件里的链接改写校验失败')
    path.write_bytes((b'\xef\xbb\xbf' if bom else b'') + new_text.encode('utf-8'))


def rewrite_sqlite(path, links):
    conn = sqlite3.connect(path)
    try:
        for table in table_names(conn):
            cols = [r[1] for r in conn.execute(f'PRAGMA table_info({qident(table)})')]
            try:
                rows = conn.execute(f'SELECT rowid, * FROM {qident(table)}').fetchall()
            except sqlite3.OperationalError:
                rows = [(None, *r) for r in conn.execute(f'SELECT * FROM {qident(table)}')]
            for row in rows:
                for col, value in zip(cols, row[1:]):
                    if isinstance(value, str) and links.host in value:
                        new = links.rewrite(value, 'SQLite 单元格')
                        if new != value:
                            if row[0] is None:
                                raise Stop('无 rowid 的表里有旧链接，需另行处理')
                            conn.execute(f'UPDATE {qident(table)} SET {qident(col)}=? WHERE rowid=?', (new, row[0]))
                    elif isinstance(value, bytes) and links.host.encode() in value:
                        raise Stop('SQLite 二进制单元里有旧链接，需另行处理')
        conn.commit()
        if conn.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise Stop('改写后的数据库完整性检查未通过')
    finally:
        conn.close()


def iter_strings(root):
    """Every string a user file holds (JSON decoded, SQLite cells) plus raw bytes of other files."""
    for rel, e in sorted(walk(root).items()):
        if e[0] != 'f':
            continue
        path = root / rel
        if is_sqlite(path):
            conn = ro(path)
            try:
                for table in table_names(conn):
                    for row in conn.execute(f'SELECT * FROM {qident(table)}'):
                        for value in row:
                            if isinstance(value, str):
                                yield value
                            elif isinstance(value, bytes):
                                yield value.decode('latin-1')
            finally:
                conn.close()
            continue
        raw = path.read_bytes()
        if path.suffix.lower() == '.json':
            data = load_json(path)
            if data is not None:
                stack = [data]
                while stack:
                    value = stack.pop()
                    if isinstance(value, str):
                        yield value
                    elif isinstance(value, list):
                        stack.extend(value)
                    elif isinstance(value, dict):
                        stack.extend(value.keys())
                        stack.extend(value.values())
                continue
        yield raw.decode('utf-8', 'replace') if path.suffix.lower() in TEXT_SUFFIXES else raw.decode('latin-1')


def leftovers(root, ctx):
    needles = (ctx.old_host, ctx.old_prefix, ctx.old_prefix.replace('/', '\\/'))
    found = Counter()
    for text in iter_strings(root):
        for needle in needles:
            found[needle] += text.count(needle)
    old_paths = 0 if ctx.old_uid == ctx.new_uid else found[needles[1]] + found[needles[2]]
    return {'旧桶地址': found[ctx.old_host], f'users/{ctx.old_uid}/': old_paths}


def credentials_ok(home, ctx):
    data = load_json(home / 'configs' / 'credentials.json')
    if data is None:
        return 0, 0
    ok = bad = 0
    for entry in (data.get('providers') or {}).values():
        try:
            ctx.f_new.decrypt(entry['ciphertext'].encode('ascii'))
            ok += 1
        except Exception:
            bad += 1
    return ok, bad


def permitted(key, uid):  # core/private_media.permitted_key
    if len(key.encode('utf-8')) > 1024 or any(ord(c) < 32 for c in key) or any(c in key for c in '\\%?#'):
        return False
    if any(part in ('', '.', '..') for part in key.split('/')):
        return False
    return '.' in key and '.' + key.rsplit('.', 1)[-1].lower() in MEDIA_SUFFIXES and key.startswith(f'users/{uid}/')


# ---------------------------------------------------------------- stage

def copy_objects(ctx, batch, old_objects, report):
    new_objects = list_prefix(ctx.cos_new, ctx.new_bucket, ctx.new_prefix)
    foreign = [k for k in new_objects if ctx.old_prefix + k[len(ctx.new_prefix):] not in old_objects]
    if foreign and not getattr(ctx, 'keep_cloud', False):
        raise Stop(f'新桶 {ctx.new_prefix} 下已有 {len(foreign)} 个不来自旧站的对象；不覆盖，先核对')
    store = batch / 'cos'
    store.mkdir(mode=0o700)
    mapping = {}
    for key, size in sorted(old_objects.items()):
        data, ctype = get_object(ctx.cos_old, ctx.old_bucket, key)
        if len(data) != size:
            raise Stop('旧桶对象大小与列表不一致')
        digest = sha_bytes(data)
        (store / digest).write_bytes(data)
        new_key = ctx.new_prefix + key[len(ctx.old_prefix):]
        if new_key in new_objects:
            existing, _ = get_object(ctx.cos_new, ctx.new_bucket, new_key)
            if sha_bytes(existing) != digest:
                raise Stop('新桶已有同名对象且内容不同；不覆盖')
            report['新桶已有且一致的对象'] += 1
        else:
            ctype = ctype or mimetypes.guess_type(key)[0] or 'application/octet-stream'
            ctx.cos_new.put_object(Bucket=ctx.new_bucket, Body=data, Key=new_key, ContentType=ctype)
            check, _ = get_object(ctx.cos_new, ctx.new_bucket, new_key)
            if sha_bytes(check) != digest:
                raise Stop('上传到新桶后读回的内容不一致')
            report['复制到新桶的对象'] += 1
        mapping[key] = {'new_key': new_key, 'sha256': digest, 'size': size}
    report['旧桶本人对象'] = len(old_objects)
    report['旧桶本人对象字节'] = sum(old_objects.values())
    return mapping


def build_stage(ctx, snap, source, stage, report):
    for rel, e in sorted(source.items()):
        name = rel.rsplit('/', 1)[-1]
        if rel.startswith(('configs/forums.db', 'configs/square.db', 'configs/users.db')):
            report['excluded_shared'] += 1
            continue
        if e[0] == 'f' and (name in SKIP_NAMES or name.endswith('.lock')):
            report['不迁移的运行状态文件'] += 1
            continue
        if e[0] == 'f' and name.endswith('.tmp'):  # left behind by an interrupted atomic write
            report['不迁移的残留临时文件'] += 1
            continue
        if e[0] == 'd':
            (stage / rel).mkdir(parents=True, exist_ok=True)
        else:
            (stage / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(snap / rel, stage / rel)
    for name in DEFAULT_DIRS:
        (stage / name).mkdir(exist_ok=True)
    if getattr(ctx, 'replace', False):
        ctx.initialize_defaults(stage)
    for name in (() if getattr(ctx, 'replace', False) else DEFAULT_FILES):
        if not (stage / 'configs' / name).exists() and (ctx.target / 'configs' / name).is_file():
            shutil.copyfile(ctx.target / 'configs' / name, stage / 'configs' / name)
            report['用新站默认补齐的文件'] += 1

    path = stage / 'configs' / 'credentials.json'
    if path.exists():
        data = load_json(path)
        if not isinstance(data, dict) or data.get('version', 1) != 1 or not isinstance(data.get('providers'), dict):
            raise Stop('凭证文件格式不明')
        for name, entry in data['providers'].items():
            if name not in PROVIDERS or not isinstance(entry, dict) or not entry.get('ciphertext'):
                raise Stop('凭证里有新站不支持的提供商或空条目')
            try:
                secret = ctx.f_old.decrypt(entry['ciphertext'].encode('ascii'))
            except Exception:
                raise Stop('有一项凭证无法用旧站钥匙解密') from None
            token = ctx.f_new.encrypt(secret)
            if ctx.f_new.decrypt(token) != secret:
                raise Stop('重新加密后无法用新站钥匙解开')
            if entry.get('last_four') not in (None, '', secret.decode('utf-8', 'replace')[-4:]):
                report['尾号与内容不符的凭证'] += 1
            entry['ciphertext'] = token.decode('ascii')
            report['用新站钥匙重新加密的凭证'] += 1
            del secret
        write_private_json(path, data)

    path = stage / 'configs' / 'user_settings.json'
    settings = load_json(path)
    if isinstance(settings, dict):
        if any(settings.get(k) for k in PLAINTEXT_KEY_FIELDS):
            raise Stop('user_settings 里还有明文 API Key 字段，先确定处理方式')
        if 'password' in settings:
            del settings['password']
            write_private_json(path, settings)
            report['移除的明文密码字段'] += 1

    chars = load_json(stage / 'configs' / 'characters.json')
    groups = load_json(stage / 'configs' / 'groups.json')
    for label, index, folder in (('角色', chars, 'characters'), ('群聊', groups, 'groups')):
        if not isinstance(index, dict):
            raise Stop(f'{label}索引无法解析')
        dirs = {p.name for p in (stage / folder).iterdir() if p.is_dir()}
        report[f'{label}索引'] = len(index)
        bad = sum(1 for k in index if not RESOURCE_ID.fullmatch(str(k)))
        if bad:
            raise Stop(f'{bad} 个{label} ID 不符合新站命名规则')
        if sum(1 for k in index if k not in dirs):
            report[f'{label}索引里没有目录的'] = sum(1 for k in index if k not in dirs)
        if sum(1 for d in dirs if d not in index):
            report[f'{label}目录不在索引里的'] = sum(1 for d in dirs if d not in index)


def rewrite_links(ctx, stage, mapping, report):
    links = Links(ctx.old_host, ctx.old_uid, mapping, ctx.new_host, ctx.new_uid)
    for rel, e in sorted(walk(stage).items()):
        if e[0] != 'f':
            continue
        path = stage / rel
        if is_sqlite(path):
            rewrite_sqlite(path, links)
        elif path.suffix.lower() == '.json' and load_json(path) is not None:
            rewrite_json(path, links, report)
        elif path.suffix.lower() in TEXT_SUFFIXES:
            # Bytes in and out: no newline translation, undecodable bytes kept as they were.
            text = path.read_bytes().decode('utf-8', 'surrogateescape')
            new = links.rewrite(text, '文本文件')
            if new != text:
                path.write_bytes(new.encode('utf-8', 'surrogateescape'))
    if links.unresolved:
        raise Stop(f'{links.unresolved} 个旧桶链接指向的对象不在旧桶里；先核对')
    report.update({f'改写的链接（{k}）': v for k, v in links.count.items()})
    report['被引用的私有对象'] = len(links.referenced)
    report['新站媒体入口不会放行的引用'] = sum(
        1 for k in links.referenced if not permitted(mapping[k]['new_key'], ctx.new_uid))
    left = leftovers(stage, ctx)
    if any(left.values()):
        raise Stop(f'改写后仍有旧引用：{left}')
    return sorted(links.referenced)


def valid_base_url(value):
    """Mirror of core/model_settings.validate_base_url: public HTTPS only."""
    from urllib.parse import urlsplit
    if not isinstance(value, str):
        return False
    if '\\' in value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return False
    cleaned = value.strip()
    if not cleaned:
        return False
    try:
        parsed = urlsplit(cleaned)
        port = parsed.port
    except ValueError:
        return False
    if (parsed.scheme != 'https' or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or '%' in parsed.netloc or parsed.query or parsed.fragment or port == 0):
        return False
    host = parsed.hostname.lower().rstrip('.')
    if not host or host == 'localhost' or host.endswith(('.localhost', '.local', '.internal')):
        return False
    try:
        if not ipaddress.ip_address(host).is_global:
            return False
    except ValueError:
        pass
    return True


def pin_relay(ctx, stage):
    """The new site resolves the old relay slots ("old"/"new") from its own environment
    (core/model_settings.normalize_config). Where it leaves that slot empty, write the
    address the old site was using into her own settings as a custom relay address, so
    the same route with the same key keeps working. Returns a line for the report."""
    path = stage / 'configs' / 'api_settings.json'
    api = load_json(path)
    routes = api.get('routes') if isinstance(api, dict) and isinstance(api.get('routes'), dict) else {}
    relay = routes.get('relay')
    if not isinstance(relay, dict) or 'custom' in routes:
        return '不需要处理'
    provider = relay.get('relay_provider', 'old')
    if provider not in ('old', 'new'):
        return '不需要处理'
    var = 'OPENROUTER_BASE_URL_OLD' if provider == 'old' else 'OPENROUTER_BASE_URL'
    if ctx.relay_env[var]:
        return f'新站自己配置了 {var}，按新站地址连接'
    url = ctx.relay_old[var].rstrip('/')
    if not url:
        return f'旧站也没有配置 {var}，保持原样（用户登录后需在线路设置里自己选择或填写地址）'
    if not valid_base_url(url):
        raise Stop(f'旧站 {var} 不是新站接受的公网 HTTPS 地址；先核对')
    relay['relay_provider'], relay['relay_custom_url'] = 'custom', url
    path.write_text(json.dumps(api, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    from urllib.parse import urlsplit
    return f'已把旧站 {provider} 线路地址（主机 {urlsplit(url).hostname}）写进用户自己的设置，新站按同一地址和目标账号的 Key 连接'


def route_summary(ctx, stage):
    api = load_json(stage / 'configs' / 'api_settings.json')
    if not isinstance(api, dict):
        return '无法解析'
    route = api.get('active_route')
    routes = api.get('routes') if isinstance(api.get('routes'), dict) else {}
    relay = routes.get('relay') if isinstance(routes.get('relay'), dict) else {}
    custom = routes.get('custom') if isinstance(routes.get('custom'), dict) else {}
    known = ('gemini', 'openai', 'anthropic', 'xai', 'deepseek', 'custom', 'relay')
    provider = relay.get('relay_provider')
    return (f'当前线路={route if route in known else "其他"}；'
            f'relay_provider={provider if provider in ("old", "new", "custom") else ("无" if provider is None else "其他")}；'
            f'custom 已填地址={bool(custom.get("base_url"))}；'
            f'新站 OPENROUTER_BASE_URL={"有" if ctx.relay_env["OPENROUTER_BASE_URL"] else "无"}，'
            f'OPENROUTER_BASE_URL_OLD={"有" if ctx.relay_env["OPENROUTER_BASE_URL_OLD"] else "无"}')


def stage_action(ctx):
    base = batch_root()
    lock = take_lock(base, ctx.old_uid)
    check_target(ctx)
    if not ctx.old_home.is_dir():
        raise Stop('旧站个人目录不存在')
    if os.stat(base).st_dev != os.stat(ctx.target.parent).st_dev:
        raise Stop('暂存目录与新站 users 目录不在同一文件系统，无法原子替换')
    gid = ctx.target.stat().st_gid
    if gid != os.getegid() and gid not in os.getgroups():
        raise Stop('运行用户不能把文件交给新站目录所属的组')
    if TEST is None and subprocess.run(['sudo', '-n', 'true'], capture_output=True).returncode != 0:
        raise Stop('运行用户没有免密 sudo，提交时无法停启服务')
    name = f'user-{ctx.old_uid}-to-{ctx.new_uid}-{time.strftime("%Y%m%d-%H%M%S")}'
    batch = base / name
    batch.mkdir(mode=0o700)
    if hasattr(ctx, 'record_batch'):
        ctx.record_batch(name)
    out(f'== 暂存批次 {name} ==')
    report = Counter()

    out('  1/4 复制旧站个人目录（不停旧站，前后指纹一致才算数）')
    source, kinds = take_snapshot(ctx.old_home, batch / 'snapshot')
    if hasattr(ctx, 'validate'):
        ctx.validate()
        for rel, entry in source.items():
            if entry[0] == 'f' and rel.endswith('.json') and load_json(batch / 'snapshot' / rel) is None:
                raise Stop('旧站 JSON 文件损坏或为空')
    cutoff = now()
    out(f'      文件 {kinds["file"]} 个，SQLite {kinds["sqlite"]} 个（备份接口复制，完整性通过），目录 {kinds["dir"]} 个；快照截止 {cutoff}')

    out('  2/4 复制云端私有对象到新桶（只新增，读回核对内容）')
    old_objects = list_prefix(ctx.cos_old, ctx.old_bucket, ctx.old_prefix)
    precheck = Links(ctx.old_host, ctx.old_uid, old_objects)
    for text in iter_strings(batch / 'snapshot'):
        precheck.rewrite(text, '引用')
    if precheck.unresolved:  # refuse before anything is written to the new bucket
        raise Stop(f'{precheck.unresolved} 个旧桶链接指向的对象不在旧桶里；先核对')
    mapping = copy_objects(ctx, batch, old_objects, report)
    out(f'      旧桶 {report["旧桶本人对象"]} 个，{report["旧桶本人对象字节"] / 2**20:.1f} MiB；'
        f'新复制 {report["复制到新桶的对象"]}，已存在且一致 {report["新桶已有且一致的对象"]}')

    out('  3/4 生成新站目录：凭证换新站钥匙、补默认文件、去掉运行状态')
    stage = batch / 'stage'
    stage.mkdir(mode=0o700)
    build_stage(ctx, batch / 'snapshot', source, stage, report)
    theme_path = stage / 'configs/theme_settings.json'
    if theme_path.is_file():
        theme = load_json(theme_path)
        if theme.get('cos_base_url') == 'https://' + ctx.old_host:
            theme['cos_base_url'] = 'https://' + ctx.new_host
            write_private_json(theme_path, theme)
    route_before = route_summary(ctx, stage)
    relay_note = pin_relay(ctx, stage)

    out('  4/4 改写私有资源链接并复查')
    referenced = rewrite_links(ctx, stage, mapping, report)
    if report['新站媒体入口不会放行的引用'] or report['角色索引里没有目录的'] or report['群聊索引里没有目录的']:
        raise Stop('角色、群聊或媒体不完整')
    staged = walk(stage)
    target_now = walk(ctx.target)
    manifest = {
        'batch': name, 'old_uid': ctx.old_uid, 'new_uid': ctx.new_uid, 'created': now(), 'cutoff': cutoff,
        'source': source, 'stage': staged, 'target': target_now,
        'objects': mapping, 'referenced': referenced, 'report': dict(report),
    }
    write_private_json(batch / 'manifest.json', manifest)
    marker(batch, 'STAGED')
    for key in sorted(report):
        if not key.startswith('旧桶本人对象'):
            out(f'      {key}：{report[key]}')
    out(f'      新站目录将有文件 {sum(1 for e in staged.values() if e[0] == "f")} 个')
    out(f'      API 线路（旧站设置）：{route_before}')
    out(f'      中转线路地址：{relay_note}')
    out(f'      新站账号法律确认 {ctx.consents} 条（0 表示用户还没登录过新站）')
    derived = sum(1 for rel, e in target_now.items() if e[0] == 'f' and is_derived(rel))
    out(f'      新站账号里由后台按空账号算出的年度报告：{derived} 份（不带过去，当晚按迁入的数据重算）')
    out(f'      与两站相关的定时器：{describe_timers(related_timers())}')
    lock.close()
    out(f'\nSTAGE_OK batch={name}；旧站与新站账号目录未改动，新桶只新增了 {ctx.new_prefix} 下的对象。')


    return name


# ---------------------------------------------------------------- apply / rollback

def load_batch(base, ctx, name):
    if not re.fullmatch(rf'user-{ctx.old_uid}-to-{ctx.new_uid}-\d{{8}}-\d{{6}}', name or ''):
        raise Stop('批次名不对')
    batch = base / name
    manifest = load_json(batch / 'manifest.json')
    if not isinstance(manifest, dict) or not (batch / 'STAGED').exists():
        raise Stop('这个批次没有暂存完成')
    return batch, manifest


def install_modes(manifest):
    modes = {}
    for rel, e in manifest['stage'].items():
        origin = manifest['source'].get(rel) or manifest['target'].get(rel)
        modes[rel] = origin[1] if origin and origin[0] == e[0] else (0o755 if e[0] == 'd' else 0o644)
    return modes


def bump_auth(uid):
    conn = sqlite3.connect(NEW_ROOT / 'configs' / 'users.db', timeout=30, isolation_level=None)
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT auth_version FROM users WHERE id=?', (uid,)).fetchone()
        if row is None:
            conn.execute('ROLLBACK')
            raise Stop('新站账号不见了')
        before = int(row[0] or 1)
        conn.execute('UPDATE users SET auth_version=? WHERE id=?', (before + 1, uid))
        conn.execute('COMMIT')
        return before, before + 1
    finally:
        conn.close()


def fail_point(name):  # selftest only
    point = os.environ.get('MIGRATION_TEST_FAIL_AT')
    if point == name:
        raise RuntimeError('injected failure')
    if point == 'sigterm_' + name:
        os.kill(os.getpid(), signal.SIGTERM)


HELD_SIGNALS = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}


def swap(steps, change, recover):
    """Stop the new site, run change(); on failure recover() while still stopped; restart what was running.

    Termination signals are held for the whole window and delivered only after the
    account directory and the services are consistent again (children inherit the
    mask, so a stop request cannot kill the restart either).
    """
    states = {u: show(u, 'ActiveState').get('ActiveState') for u in NEW_SERVICES}
    running = [u for u in NEW_SERVICES if states[u] in ('active', 'activating', 'reloading')]
    out(f'  原服务状态：{states}')
    signal.pthread_sigmask(signal.SIG_BLOCK, HELD_SIGNALS)
    try:
        try:
            systemctl('stop', list(reversed(running)))
            wait_state(NEW_SERVICES, {'inactive', 'failed'})
            steps.append('services-stopped')
            out('  新站服务已停')
            try:
                change()
            except BaseException:
                recover()
                raise
        finally:
            try:
                systemctl('start', running)
                started = wait_state(running, {'active'}) if running else {}
                out(f'  已恢复原先运行的服务：{started}')
            except Exception as exc:
                out(f'  !! 恢复服务失败（{type(exc).__name__}），请立即手动检查 sakiglobal 三个服务')
                raise
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, HELD_SIGNALS)


def apply_action(ctx, name):
    base = batch_root()
    lock = take_lock(base, ctx.old_uid)
    batch, manifest = load_batch(base, ctx, name)
    for done in ('APPLYING', 'APPLIED', 'FAILED', 'ROLLED_BACK'):
        if (batch / done).exists():
            raise Stop(f'这个批次已有 {done} 记录；不重复提交，先核对或重新 stage')
    out(f'== 提交批次 {name} ==')

    out('  1/5 复核：旧站数据、新站空账号、新桶对象')
    changed = diff_counts(manifest['source'], walk(ctx.old_home))
    if any(changed.values()):
        raise Stop(f'旧站数据在暂存后有变化 {changed}；重新 stage 后立刻 apply')
    check_target(ctx)
    api_now = (walk(ctx.target).get('configs/api_settings.json') or [None] * 5)[4]
    api_then = (manifest['target'].get('configs/api_settings.json') or [None] * 5)[4]
    if api_now != api_then:
        raise Stop('新站账号的模型设置在暂存后被改过；重新 stage')
    listed = list_prefix(ctx.cos_new, ctx.new_bucket, ctx.new_prefix)
    for item in manifest['objects'].values():
        if listed.get(item['new_key']) != item['size']:
            raise Stop('新桶里缺少或变了暂存时复制的对象')
        data, _ = get_object(ctx.cos_new, ctx.new_bucket, item['new_key'])
        if sha_bytes(data) != item['sha256']:
            raise Stop('新桶对象内容与暂存时不一致')
    out(f'      通过：旧站未变，新站仍是空账号，新桶 {len(manifest["objects"])} 个对象内容一致')
    busy = timers_in_the_way()
    if busy:
        raise Stop(f'定时任务正在运行或 10 分钟内要运行：{busy}；新站未停，稍后再提交')
    out(f'      定时任务：{describe_timers(related_timers())}')

    out('  2/5 准备安装目录')
    install = batch / 'install'
    if install.exists():
        shutil.rmtree(install)
    install.mkdir(mode=0o700)
    tree = install / str(ctx.new_uid)
    shutil.copytree(batch / 'stage', tree, copy_function=shutil.copyfile)
    gid = ctx.target.stat().st_gid
    for rel, mode in install_modes(manifest).items():
        os.chown(tree / rel, -1, gid)
        os.chmod(tree / rel, mode)
    os.chown(tree, -1, gid)
    os.chmod(tree, stat.S_IMODE(ctx.target.stat().st_mode))
    if content_view(walk(tree)) != content_view(manifest['stage']):
        raise Stop('安装目录与暂存结果不一致')

    out('  3/5 停新站、换目录、使目标账号的旧登录失效')
    steps = []
    before = batch / 'target-before'
    marker(batch, 'APPLYING', steps=steps)

    def change():
        check_target(ctx)
        if any(diff_counts(manifest['source'], walk(ctx.old_home)).values()):
            raise Stop('旧站数据已变化')
        before.mkdir(mode=0o700)
        os.rename(ctx.target, before / str(ctx.new_uid))
        fail_point('after_move')
        steps.append('target-moved')
        marker(batch, 'APPLYING', steps=steps)
        os.rename(tree, ctx.target)
        steps.append('installed')
        marker(batch, 'APPLYING', steps=steps)
        fail_point('after_install')
        versions = bump_auth(ctx.new_uid)
        steps.append('auth-bumped')
        out(f'      会话版本 {versions[0]} → {versions[1]}')
        fail_point('after_auth')
        if content_view(walk(ctx.target)) != content_view(manifest['stage']):
            raise RuntimeError('installed tree differs from stage')
        ok, bad = credentials_ok(ctx.target, ctx)
        if bad:
            raise RuntimeError('credential check failed')
        (batch / 'APPLYING').unlink()
        marker(batch, 'APPLIED', steps=steps, auth_version=versions, credentials=ok)  # last: the commit point
        steps.append('applied')

    outcome = {}

    def recover():
        # Runs while the services are still stopped, and decides from what is on disk:
        # a moved-away default directory means it has to go back. auth_version stays bumped.
        original = before / str(ctx.new_uid)
        try:
            if original.exists():
                if ctx.target.exists():
                    (batch / 'failed-install').mkdir(mode=0o700, exist_ok=True)
                    os.rename(ctx.target, batch / 'failed-install' / str(ctx.new_uid))
                os.rename(original, ctx.target)
            if (batch / 'APPLIED').exists():
                os.replace(batch / 'APPLIED', batch / 'APPLIED.reverted')
            outcome['restored'] = ctx.target.is_dir() and not original.exists()
        except Exception:
            outcome['restored'] = False

    try:
        swap(steps, change, recover)
    except BaseException as exc:
        if 'applied' in steps:
            raise
        restored = outcome.get('restored', True)
        where = steps[-1] if steps else 'before-stop'
        marker(batch, 'FAILED', steps=steps, error=type(exc).__name__, restored=restored)
        raise Stop(f'提交在「{where}」之后失败（{type(exc).__name__}）；'
                   + ('新站账号目录已放回原样' if restored else f'自动放回失败，需人工核对 {batch}')) from None

    out('  4/5 复查')
    left = leftovers(ctx.target, ctx)
    out(f'      旧引用 {left}；凭证可用新站钥匙解开 {credentials_ok(ctx.target, ctx)[0]} 项')
    out('  5/5 网页')
    page = login_status()
    out(f'      登录页：{page}')
    if not TEST and page != 'HTTP 200':
        raise Stop('登录页未恢复')
    lock.close()
    out(f'\nAPPLY_OK batch={name}；原新站空目录保存在 {before}，旧站未改动。')


def login_status():
    if TEST:
        return '跳过（测试）'
    for _ in range(10):
        try:
            with urllib.request.urlopen(LOGIN_URL, timeout=20) as response:
                return f'HTTP {response.status}'
        except Exception as exc:
            last = type(exc).__name__
            time.sleep(3)
    return f'失败 {last}'


def rollback_action(ctx, name):
    base = batch_root()
    lock = take_lock(base, ctx.old_uid)
    batch, manifest = load_batch(base, ctx, name)
    original = batch / 'target-before' / str(ctx.new_uid)
    if not (batch / 'APPLIED').exists() or (batch / 'ROLLED_BACK').exists() or not original.is_dir():
        raise Stop('这个批次不是“已提交且可回退”的状态')
    out(f'== 回退批次 {name} ==')
    aside = batch / f'rolled-back-{time.strftime("%Y%m%d-%H%M%S")}'
    steps = []

    def change():
        aside.mkdir(mode=0o700)
        os.rename(ctx.target, aside / str(ctx.new_uid))
        steps.append('migrated-moved')
        try:
            os.rename(original, ctx.target)
        except BaseException:
            os.rename(aside / str(ctx.new_uid), ctx.target)
            raise
        steps.append('original-restored')
        marker(batch, 'ROLLED_BACK', steps=steps, kept=str(aside))  # the directory is what counts
        versions = bump_auth(ctx.new_uid)
        marker(batch, 'ROLLED_BACK', steps=steps, auth_version=versions, kept=str(aside))
        out(f'      会话版本 {versions[0]} → {versions[1]}')

    swap(steps, change, lambda: None)
    lock.close()
    out(f'\nROLLBACK_OK batch={name}；迁入的目录保存在 {aside}，新桶对象保留。')


def verify_action(ctx, name):
    base = batch_root()
    batch, manifest = load_batch(base, ctx, name)
    marks = [m for m in ('STAGED', 'APPLYING', 'APPLIED', 'APPLIED.reverted', 'FAILED', 'ROLLED_BACK')
             if (batch / m).exists()]
    out(f'== 复核批次 {name}（只读）==')
    out(f'  记录：{marks}')
    states = {u: show(u, 'ActiveState').get('ActiveState') for u in NEW_SERVICES}
    out(f'  新站服务：{states}')
    live = walk(ctx.target)
    out(f'  账号目录与暂存结果相比：{diff_counts(manifest["stage"], live)}（用户用过新站后有改动属正常）')
    ok, bad = credentials_ok(ctx.target, ctx)
    out(f'  凭证：新站钥匙可解 {ok}，不可解 {bad}')
    left = leftovers(ctx.target, ctx)
    out(f'  旧引用：{left}')
    listed = list_prefix(ctx.cos_new, ctx.new_bucket, ctx.new_prefix)
    links = Links(ctx.new_host, ctx.new_uid, listed)
    for text in iter_strings(ctx.target):
        links.rewrite(text, '引用')
    out(f'  指向新桶本人对象的引用 {sum(links.count.values())} 处，对象都在：{links.unresolved == 0}；'
        f'新桶本人对象共 {len(listed)} 个')
    conn = ro(NEW_ROOT / 'configs' / 'users.db')
    try:
        version = conn.execute('SELECT auth_version FROM users WHERE id=?', (ctx.new_uid,)).fetchone()[0]
    finally:
        conn.close()
    out(f'  会话版本：{version}；法律确认 {ctx.consents} 条')
    staged_chars = load_json(batch / 'stage' / 'configs' / 'characters.json') or {}
    live_chars = load_json(ctx.target / 'configs' / 'characters.json') or {}
    kept = sum(1 for k in staged_chars if k in live_chars and (ctx.target / 'characters' / k).is_dir())
    out(f'  暂存时的角色在线上仍有 {kept}/{len(staged_chars)} 个（用户自己删过的不算问题）')
    expected = manifest['report'].get('用新站钥匙重新加密的凭证', 0)
    problems = (bad or ok != expected or kept != len(staged_chars) or any(left.values()) or links.unresolved or 'APPLIED' not in marks
                or {'FAILED', 'ROLLED_BACK', 'APPLIED.reverted'} & set(marks) or (staged_chars and not kept))
    out(f'\n{"VERIFY_FAILED" if problems else "VERIFY_OK"} batch={name}')
    return 1 if problems else 0


def main():
    os.umask(0o077)
    action = sys.argv[1] if len(sys.argv) > 1 else ''
    args = sys.argv[2:]
    if action not in ('stage', 'apply', 'verify', 'rollback') or len(args) != (2 if action == 'stage' else 3) \
            or not all(a.isdigit() and int(a) > 0 for a in args[:2]):
        raise SystemExit('usage: migrate.py stage <old> <new> | apply|verify|rollback <old> <new> <batch>')
    try:
        ctx = context(int(args[0]), int(args[1]))
        if action == 'stage':
            stage_action(ctx)
        elif action == 'apply':
            apply_action(ctx, args[2])
        elif action == 'rollback':
            rollback_action(ctx, args[2])
        else:
            return verify_action(ctx, args[2])
    except Stop as exc:
        out(f'STOP: {exc}')
        return 2
    except BaseException as exc:
        frame = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
        out(f'STOP: 意外错误 {type(exc).__name__}' + (f'（第 {frame.lineno} 行）' if frame else ''))
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
