#!/usr/bin/env python3
"""Read-only inventory before moving one old-site (kunigami) account to SakiGlobal.

Runs on the production server as the service user, with the new site's venv:
    /var/www/sakiglobal/venv/bin/python -I -B - <old_user_id> < inventory.py

The target account is found server-side by the old account's email, so the
email never leaves the server. Output is limited to IDs, counts, sizes, schema
names and states: no email, nickname, password hash, key, ciphertext or
content. Nothing is written; SQLite files are opened with mode=ro and refused
when the effective user differs from the services' user.
"""
import json
import os
import pwd
import re
import shlex
import sqlite3
import subprocess
import sys
from collections import Counter
from pathlib import Path

from dotenv import dotenv_values

OLD_ROOT = Path(os.environ.get('MIGRATION_OLD_ROOT', '/var/www/kunigami'))
NEW_CODE = Path(os.environ.get('MIGRATION_NEW_CODE', '/var/www/sakiglobal'))
NEW_ROOT = Path(os.environ.get('MIGRATION_NEW_ROOT', '/var/lib/sakiglobal'))
BACKUPS = Path(os.environ.get('MIGRATION_BACKUPS', '/var/backups/sakiglobal'))
FAKE_COS = os.environ.get('MIGRATION_TEST_FAKE_COS')  # selftest only
OLD_SERVICES = ['kunigami.service', 'kunigami-task.service', 'kunigami-agent.service']
NEW_SERVICES = ['sakiglobal.service', 'sakiglobal-task.service', 'sakiglobal-agent.service']
SQLITE_MAGIC = b'SQLite format 3\x00'
TEXT_SUFFIXES = {'.json', '.jsonl', '.md', '.txt', '.csv', '.html', '.htm', '.log', '.yaml', '.yml'}
LEGACY_FIELDS = ('password', 'gemini_api_key', 'openrouter_api_key', 'elevenlabs_api_key',
                 'openai_api_key', 'anthropic_api_key', 'xai_api_key')
URL_TAIL = r'[^\s"\'<>?#)\]\\]+'


def out(text=''):
    print(text, flush=True)


def ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)


def tables(conn):
    return sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"))


def columns(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception:
        return None


def show(unit, *props):
    if os.environ.get('MIGRATION_TEST_SYSTEMD_USER') is not None:  # selftest only
        return {'User': os.environ['MIGRATION_TEST_SYSTEMD_USER'], 'LoadState': 'loaded',
                'ActiveState': 'active', 'SubState': 'running'}
    args = ['systemctl', 'show', unit, '--no-pager']
    for prop in props:
        args += ['-p', prop]
    text = subprocess.run(args, capture_output=True, text=True).stdout
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def effective_env(code_root, unit):
    """What the app sees: .env (loaded without override) < Environment= < EnvironmentFile= (files win in systemd)."""
    values = {k: v for k, v in dotenv_values(code_root / '.env').items() if v is not None}
    sources = {k: '.env' for k in values}
    if os.environ.get('MIGRATION_TEST_SYSTEMD_USER') is None:
        text = subprocess.run(['systemctl', 'show', unit, '--no-pager', '-p', 'Environment', '-p', 'EnvironmentFiles'],
                              capture_output=True, text=True).stdout
        environment, files = '', []
        for line in text.splitlines():  # one EnvironmentFiles= line per file
            if line.startswith('Environment='):
                environment = line[len('Environment='):]
            elif line.startswith('EnvironmentFiles='):
                files.append(Path(line[len('EnvironmentFiles='):].split(' (')[0].lstrip('-')))
        for token in shlex.split(environment):
            if '=' in token:
                k, v = token.split('=', 1)
                values[k], sources[k] = v, 'systemd Environment'
        for path in files:
            if path.is_file():
                for k, v in dotenv_values(path).items():
                    if v is not None:
                        values[k], sources[k] = v, 'EnvironmentFile'
    return values, sources


def fernet_keys(raw):
    from cryptography.fernet import Fernet, MultiFernet
    keys = [part.strip() for part in (raw or '').split(',') if part.strip()]
    if not keys:
        return None, []
    return MultiFernet([Fernet(k.encode('ascii')) for k in keys]), keys


class FakeCos:  # selftest only: {bucket: {key: size}}
    def __init__(self, path):
        self.data = json.loads(Path(path).read_text())

    def list_objects(self, Bucket, Prefix, Marker='', MaxKeys=1000):
        keys = sorted(k for k in self.data.get(Bucket, {}) if k.startswith(Prefix) and k > Marker)
        page = keys[:2]  # tiny pages to exercise pagination
        result = {'Contents': [{'Key': k, 'Size': str(self.data[Bucket][k])} for k in page],
                  'IsTruncated': 'true' if len(keys) > 2 else 'false'}
        if len(keys) > 2:
            result['NextMarker'] = page[-1]
        return result

    def get_bucket_versioning(self, Bucket):
        return {}


def cos_client(env):
    needed = ('COS_SECRET_ID', 'COS_SECRET_KEY', 'COS_REGION', 'COS_BUCKET')
    if not all(env.get(k) for k in needed):
        return None
    if FAKE_COS:
        return FakeCos(FAKE_COS)
    from qcloud_cos import CosConfig, CosS3Client
    return CosS3Client(CosConfig(Region=env['COS_REGION'], SecretId=env['COS_SECRET_ID'],
                                 SecretKey=env['COS_SECRET_KEY']))


def list_prefix(client, bucket, prefix):
    marker, keys, size = '', {}, 0
    while True:
        page = client.list_objects(Bucket=bucket, Prefix=prefix, Marker=marker, MaxKeys=1000)
        contents = page.get('Contents') or []
        for item in contents:
            if not item['Key'].startswith(prefix):
                raise RuntimeError('listing escaped the prefix')
            keys[item['Key']] = int(item.get('Size') or 0)
        if str(page.get('IsTruncated', 'false')).lower() != 'true':
            return keys
        nxt = page.get('NextMarker') or (contents[-1]['Key'] if contents else '')
        if not nxt or nxt == marker:
            raise RuntimeError('listing did not advance')
        marker = nxt


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) <= 0:
        raise SystemExit('usage: inventory.py <old_user_id>')
    old_uid = int(sys.argv[1])

    me = pwd.getpwuid(os.geteuid()).pw_name
    out(f'== 0. 运行身份：{me} ==')
    for unit in (OLD_SERVICES[0], NEW_SERVICES[0]):
        owner = show(unit, 'User').get('User') or 'root'
        if owner != me:
            raise SystemExit(f'STOP: {unit} 以 {owner} 运行，须用同一身份执行；未打开任何数据库。')
    for label, root in (('旧站', OLD_ROOT), ('新站', NEW_ROOT)):
        for suffix in ('-wal', '-shm', '-journal'):
            side = root / 'configs' / ('users.db' + suffix)
            if side.exists():
                out(f'  [{label}] 存在 users.db{suffix}，属主 {pwd.getpwuid(side.stat().st_uid).pw_name}')
    out('  账号库附属文件检查完成')

    out('\n== 1. 服务与资源 ==')
    for unit in OLD_SERVICES + NEW_SERVICES:
        st = show(unit, 'LoadState', 'ActiveState', 'SubState', 'User', 'WorkingDirectory')
        out(f'  {unit}: {st.get("LoadState")} {st.get("ActiveState")} {st.get("SubState")} '
            f'用户={st.get("User") or "root"} 目录={st.get("WorkingDirectory") or "-"}')
    for path in (NEW_ROOT, OLD_ROOT, BACKUPS):
        if path.exists():
            st = os.statvfs(path)
            out(f'  {path} 所在分区可用：{st.f_bavail * st.f_frsize / 2**30:.1f} GiB')
    try:
        mem = dict(line.split(':', 1) for line in open('/proc/meminfo'))
        out(f'  可用内存：{int(mem["MemAvailable"].split()[0]) / 2**20:.1f} GiB')
    except Exception:
        pass

    out('\n== 2. 有效配置（只显示是否存在与来源，不显示值） ==')
    env_old, src_old = effective_env(OLD_ROOT, OLD_SERVICES[0])
    env_new, src_new = effective_env(NEW_CODE, NEW_SERVICES[0])
    for label, env, src in (('旧站', env_old, src_old), ('新站', env_new, src_new)):
        names = ('COS_SECRET_ID', 'COS_SECRET_KEY', 'COS_REGION', 'COS_BUCKET',
                 'CREDENTIAL_ENCRYPTION_KEYS', 'SAKI_DATA_ROOT', 'SAKI_LOCAL_TEST')
        out(f'  [{label}] ' + '；'.join(f'{n}={"有(" + src[n] + ")" if env.get(n) else "无"}' for n in names))
    if env_new.get('SAKI_DATA_ROOT'):
        effective = (NEW_CODE / env_new['SAKI_DATA_ROOT']).resolve()
        out(f'  新站有效数据根与 {NEW_ROOT} 一致：{effective == NEW_ROOT.resolve()}')
    out(f'  旧站声明了 SAKI_DATA_ROOT：{bool(env_old.get("SAKI_DATA_ROOT"))}（无则数据在代码目录）')
    same_bucket = (env_old.get('COS_BUCKET'), env_old.get('COS_REGION')) == (env_new.get('COS_BUCKET'), env_new.get('COS_REGION'))
    out(f'  新旧 COS 是同一个桶：{same_bucket}；同一地域：{env_old.get("COS_REGION") == env_new.get("COS_REGION")}；'
        f'同一组密钥：{env_old.get("COS_SECRET_ID") == env_new.get("COS_SECRET_ID")}')
    f_old, k_old = fernet_keys(env_old.get('CREDENTIAL_ENCRYPTION_KEYS'))
    f_new, k_new = fernet_keys(env_new.get('CREDENTIAL_ENCRYPTION_KEYS'))
    out(f'  凭证加密钥匙数：旧站 {len(k_old)}，新站 {len(k_new)}；两站共用钥匙：{bool(set(k_old) & set(k_new))}')

    out('\n== 3. 账号 ==')
    conn = ro(OLD_ROOT / 'configs' / 'users.db')
    try:
        row = conn.execute('SELECT email FROM users WHERE id=?', (old_uid,)).fetchone()
        out(f'  [旧站] users 表字段：{", ".join(columns(conn, "users"))}')
        if row is None:
            raise SystemExit(f'STOP: 旧站没有用户 {old_uid}')
        email = (row[0] or '').strip().lower()
        if not email:
            raise SystemExit('STOP: 旧站账号没有邮箱，无法对应新站账号')
        dup = conn.execute('SELECT COUNT(*) FROM users WHERE lower(trim(email))=?', (email,)).fetchone()[0]
        out(f'  [旧站] 用户 {old_uid} 存在；同邮箱账号数 {dup}')
        if 'legal_consents' in tables(conn):
            n = conn.execute('SELECT COUNT(*) FROM legal_consents WHERE user_id=?', (old_uid,)).fetchone()[0]
            out(f'  [旧站] 法律确认记录 {n} 条（不迁移）')
    finally:
        conn.close()
    conn = ro(NEW_ROOT / 'configs' / 'users.db')
    try:
        rows = conn.execute('SELECT id FROM users WHERE lower(trim(email))=?', (email,)).fetchall()
        out(f'  [新站] users 表字段：{", ".join(columns(conn, "users"))}')
        out(f'  [新站] 同邮箱账号数 {len(rows)}' + (f'，用户 ID：{rows[0][0]}' if len(rows) == 1 else ''))
        if len(rows) != 1:
            raise SystemExit('STOP: 新站同邮箱账号不是恰好 1 个')
        new_uid = rows[0][0]
        if 'legal_consents' in tables(conn):
            n = conn.execute('SELECT COUNT(*) FROM legal_consents WHERE user_id=?', (new_uid,)).fetchone()[0]
            out(f'  [新站] 法律确认记录 {n} 条（为 0 表示她还没登录确认）')
        total = conn.execute('SELECT COUNT(*), MAX(id) FROM users').fetchone()
        out(f'  [新站] 账号总数 {total[0]}，最大 ID {total[1]}')
    finally:
        conn.close()

    out('\n== 4. 个人目录 ==')
    homes = {'旧站': OLD_ROOT / 'users' / str(old_uid), '新站': NEW_ROOT / 'users' / str(new_uid)}
    sqlite_files = {}
    text_files = {}
    for label, home in homes.items():
        out(f'  [{label}] users/{old_uid if label == "旧站" else new_uid}')
        sqlite_files[label], text_files[label] = [], []
        if not home.is_dir():
            out('    目录不存在')
            continue
        files = size = links = special = 0
        suffix, top, side = Counter(), Counter(), 0
        for dirpath, dirnames, filenames in os.walk(home, followlinks=False):
            links += sum(1 for d in dirnames if os.path.islink(os.path.join(dirpath, d)))
            for name in filenames:
                p = Path(dirpath) / name
                if p.is_symlink():
                    links += 1
                    continue
                if not p.is_file():
                    special += 1
                    continue
                files += 1
                size += p.stat().st_size
                rel = p.relative_to(home)
                top[rel.parts[0] if len(rel.parts) > 1 else '(根)'] += 1
                suffix[p.suffix.lower() or '(无)'] += 1
                if name.endswith(('-wal', '-journal', '-shm')):
                    side += 1
                    continue
                with p.open('rb') as fh:
                    if fh.read(16) == SQLITE_MAGIC:
                        sqlite_files[label].append(p)
                        continue
                if p.suffix.lower() in TEXT_SUFFIXES:
                    text_files[label].append(p)
        out(f'    普通文件 {files} 个，{size / 2**20:.1f} MiB；符号链接 {links}；特殊文件 {special}')
        out(f'    顶层目录：{dict(top.most_common())}')
        out(f'    后缀：{dict(suffix.most_common(15))}')
        out(f'    SQLite {len(sqlite_files[label])} 个；附属日志文件 {side} 个；文本文件 {len(text_files[label])} 个')
        chars, groups = load_json(home / 'configs' / 'characters.json'), load_json(home / 'configs' / 'groups.json')
        cdirs = sum(1 for x in (home / 'characters').iterdir() if x.is_dir()) if (home / 'characters').is_dir() else 0
        gdirs = sum(1 for x in (home / 'groups').iterdir() if x.is_dir()) if (home / 'groups').is_dir() else 0
        out(f'    角色索引 {len(chars) if isinstance(chars, dict) else "无法解析"}，角色目录 {cdirs}；'
            f'群聊索引 {len(groups) if isinstance(groups, dict) else "无法解析"}，群聊目录 {gdirs}')
        if isinstance(chars, dict):
            out(f'    角色索引中已发布到广场的：{sum(1 for v in chars.values() if isinstance(v, dict) and v.get("square_published_id"))}')
        bad_json = sum(1 for p in text_files[label] if p.suffix.lower() == '.json' and load_json(p) is None)
        out(f'    无法解析的 JSON：{bad_json}')
        table_dbs, table_rows, bad = Counter(), Counter(), 0
        for p in sqlite_files[label]:
            try:
                c = ro(p)
                try:
                    for t in tables(c):
                        table_dbs[t] += 1
                        table_rows[t] += c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                finally:
                    c.close()
            except Exception:
                bad += 1
        if sqlite_files[label]:
            out('    SQLite 表（库数/总行数）：' + '; '.join(f'{t} {table_dbs[t]}/{table_rows[t]}' for t in sorted(table_dbs)))
            out(f'    无法只读打开的库：{bad}')

    new_home = homes['新站']
    defaults = {'characters.json': {}, 'groups.json': {}, 'user_settings.json': {}, 'read_status.json': {}}
    extra = []
    if new_home.is_dir():
        for p in sorted(new_home.rglob('*')):
            if not p.is_file():
                continue
            rel = p.relative_to(new_home).as_posix()
            if rel.startswith('configs/') and p.name in defaults and load_json(p) == defaults[p.name]:
                continue
            if rel == 'configs/api_settings.json' or (rel == 'configs/global_user_persona.md' and p.stat().st_size == 0):
                continue
            extra.append(rel)
    out(f'  [新站] 非初始默认文件 {len(extra)} 个' + (f'：{extra[:40]}' if extra else '（仍是刚建号的状态）'))

    out('\n== 5. 凭证（只统计） ==')
    for label, home, uid in (('旧站', homes['旧站'], old_uid), ('新站', new_home, new_uid)):
        cred = load_json(home / 'configs' / 'credentials.json')
        providers = cred.get('providers') if isinstance(cred, dict) else None
        if not isinstance(providers, dict):
            out(f'  [{label}] 加密凭证：{"格式不明" if cred is not None else "无"}')
        else:
            ok_old = ok_new = 0
            for entry in providers.values():
                token = (entry or {}).get('ciphertext', '').encode() if isinstance(entry, dict) else b''
                for fernet, name in ((f_old, 'old'), (f_new, 'new')):
                    if fernet is None or not token:
                        continue
                    try:
                        fernet.decrypt(token)
                        if name == 'old':
                            ok_old += 1
                        else:
                            ok_new += 1
                    except Exception:
                        pass
            out(f'  [{label}] 加密凭证提供商 {len(providers)} 个：{sorted(providers)}；'
                f'旧站钥匙可解 {ok_old}，新站钥匙可解 {ok_new}')
        us = load_json(home / 'configs' / 'user_settings.json')
        if isinstance(us, dict):
            out(f'  [{label}] user_settings 中的明文旧字段：{[k for k in LEGACY_FIELDS if us.get(k)] or "无"}')
        api = load_json(home / 'configs' / 'api_settings.json')
        if isinstance(api, dict):
            out(f'  [{label}] api_settings 顶层键：{sorted(api)[:30]}')

    out('\n== 6. COS 云端对象 ==')
    old_bucket, new_bucket = env_old.get('COS_BUCKET'), env_new.get('COS_BUCKET')
    client_old, client_new = cos_client(env_old), cos_client(env_new)
    old_keys = {}
    if client_old is None or client_new is None:
        out(f'  STOP-COS: COS 配置不完整（旧站 {client_old is not None}，新站 {client_new is not None}）')
    else:
        for label, client, bucket in (('旧站', client_old, old_bucket), ('新站', client_new, new_bucket)):
            try:
                status = (client.get_bucket_versioning(Bucket=bucket) or {}).get('Status') or '未开启'
            except Exception as exc:
                status = f'读取失败 {type(exc).__name__}'
            out(f'  [{label}] 桶版本控制：{status}')
        try:
            old_keys = list_prefix(client_old, old_bucket, f'users/{old_uid}/')
            out(f'  [旧站] users/{old_uid}/ 对象 {len(old_keys)} 个，{sum(old_keys.values()) / 2**20:.1f} MiB；'
                f'按第三段：{dict(Counter(k.split("/")[2] if k.count("/") >= 3 else "(根)" for k in old_keys).most_common(10))}')
        except Exception as exc:
            out(f'  [旧站] 列举失败：{type(exc).__name__}')
        try:
            new_keys = list_prefix(client_new, new_bucket, f'users/{new_uid}/')
            out(f'  [新站] users/{new_uid}/ 对象 {len(new_keys)} 个')
        except Exception as exc:
            out(f'  [新站] 列举失败：{type(exc).__name__}')

    out('\n== 7. 旧站个人数据中的链接（只计数） ==')
    old_host = f'{old_bucket}.cos.{env_old.get("COS_REGION")}.myqcloud.com' if old_bucket else None
    new_host = f'{new_bucket}.cos.{env_new.get("COS_REGION")}.myqcloud.com' if new_bucket else None
    host_re = re.compile(r'(?:https?:)?//([A-Za-z0-9.-]+\.myqcloud\.com)/(' + URL_TAIL + ')')
    static_re = re.compile(r'(?<![A-Za-z0-9_])/static/([A-Za-z0-9_.-]+)/(' + URL_TAIL + ')')
    counts, key_class, other_hosts, static_cls = Counter(), Counter(), set(), Counter()
    own_keys = set()

    def scan(text):
        text = text.replace('\\/', '/')
        for host, key in host_re.findall(text):
            if host == old_host:
                counts['旧桶链接'] += 1
                parts = key.split('/')
                if parts[0] == 'users' and len(parts) > 1:
                    cls = 'users/本人/' if parts[1] == str(old_uid) else 'users/其他人/'
                    if parts[1] == str(old_uid):
                        own_keys.add(key)
                else:
                    cls = parts[0] + '/'
                key_class[cls] += 1
            elif host == new_host:
                counts['新桶链接'] += 1
            else:
                counts['其他 myqcloud 链接'] += 1
                other_hosts.add(host)
        for seg, rest in static_re.findall(text):
            exists = (OLD_ROOT / 'static' / seg / rest).is_file()
            static_cls[f'/static/{seg}/ ({"旧代码目录有文件" if exists else "找不到文件"})'] += 1
        counts['/api/media/cos/'] += text.count('/api/media/cos/')
        counts['/local_uploads/'] += text.count('/local_uploads/')
        counts[f'users/{old_uid}/ 总出现'] += text.count(f'users/{old_uid}/')

    for p in text_files['旧站']:
        try:
            scan(p.read_text(encoding='utf-8', errors='replace'))
        except OSError:
            counts['文本读取失败'] += 1
    blob_cells = 0
    for p in sqlite_files['旧站']:
        try:
            c = ro(p)
            try:
                for t in tables(c):
                    for row in c.execute(f'SELECT * FROM "{t}"'):
                        for value in row:
                            if isinstance(value, str):
                                scan(value)
                            elif isinstance(value, bytes):
                                blob_cells += 1
            finally:
                c.close()
        except Exception:
            counts['SQLite 扫描失败'] += 1
    for k, v in sorted(counts.items()):
        out(f'  {k}：{v}')
    out(f'  旧桶链接按前缀：{dict(key_class.most_common())}')
    out(f'  其他 myqcloud 主机数：{len(other_hosts)}')
    out(f'  本地 /static/ 路径：{dict(static_cls.most_common(10)) or "无"}')
    out(f'  SQLite 中非空 BLOB 单元：{blob_cells}')
    if old_keys or own_keys:
        missing = sum(1 for k in own_keys if k not in old_keys)
        out(f'  引用到的本人私有对象 {len(own_keys)} 个，其中旧桶里找不到 {missing} 个；'
            f'旧桶中没被引用的本人对象 {sum(1 for k in old_keys if k not in own_keys)} 个')

    out('\n== 8. 全局库 ==')
    for label, root, uid in (('旧站', OLD_ROOT, old_uid), ('新站', NEW_ROOT, new_uid)):
        db = root / 'configs' / 'forums.db'
        if not db.is_file():
            out(f'  [{label}] forums.db：未建库')
            continue
        c = ro(db)
        try:
            for t in ('forums', 'forum_backgrounds'):
                if t in tables(c):
                    n = c.execute(f'SELECT COUNT(*) FROM "{t}" WHERE user_id=?', (uid,)).fetchone()[0]
                    out(f'  [{label}] {t}：本人 {n} 条；字段 {", ".join(columns(c, t))}')
                else:
                    out(f'  [{label}] {t}：无此表')
        finally:
            c.close()

    authored = {}
    for label, root, uid in (('旧站', OLD_ROOT, old_uid), ('新站', NEW_ROOT, new_uid)):
        db = root / 'configs' / 'square.db'
        if not db.is_file():
            out(f'  [{label}] square.db：未建库')
            continue
        c = ro(db)
        try:
            ts = tables(c)
            if 'characters' in ts:
                cols = columns(c, 'characters')
                where = ('author_user_id=? OR (author_user_id IS NULL AND lower(trim(author_email))=?)'
                         if 'author_user_id' in cols else '? IS NOT NULL AND lower(trim(author_email))=?')
                rows = c.execute(f'SELECT id, avatar FROM characters WHERE {where}', (uid, email)).fetchall()
                authored[label] = {r[0] for r in rows}
                avatar_cls = Counter()
                for _, avatar in rows:
                    a = (avatar or '').replace('\\/', '/')
                    if not a:
                        avatar_cls['空'] += 1
                    elif old_host and old_host in a:
                        avatar_cls['旧桶 ' + ('本人私有' if f'/users/{uid}/' in a else a.split(old_host + '/', 1)[-1].split('/', 1)[0] + '/')] += 1
                    elif new_host and new_host in a:
                        avatar_cls['新桶'] += 1
                    elif a.startswith('/static/'):
                        avatar_cls['本地 /static/'] += 1
                    else:
                        avatar_cls['其他'] += 1
                out(f'  [{label}] 广场本人投稿 {len(rows)} 个，头像来源 {dict(avatar_cls)}；字段 {", ".join(cols)}')
                if label == '新站' and authored.get('旧站'):
                    taken = {r[0] for r in c.execute('SELECT id FROM characters')}
                    out(f'  [新站] 旧投稿 ID 已被占用：{len(authored["旧站"] & taken)} 个')
            for t, col in (('likes', 'user_id'), ('favorites', 'user_id'), ('comments', 'author_user_id'),
                           ('square_trial_sessions', 'user_id'), ('square_trial_requests', 'user_id')):
                if t in ts and col in columns(c, t):
                    n = c.execute(f'SELECT COUNT(*) FROM "{t}" WHERE "{col}"=?', (uid,)).fetchone()[0]
                    out(f'  [{label}] 广场 {t}：本人 {n} 条')
        finally:
            c.close()

    packs = {}
    for label, root, uid in (('旧站', OLD_ROOT, old_uid), ('新站', NEW_ROOT, new_uid)):
        base, mine, images = root / 'stickers', set(), 0
        if base.is_dir():
            for meta in base.glob('*/meta.json'):
                m = load_json(meta)
                if isinstance(m, dict) and str(m.get('uploaded_by')) == str(uid):
                    mine.add(meta.parent.name)
                    images += sum(1 for x in meta.parent.iterdir()
                                  if x.suffix.lower() in ('.png', '.jpg', '.jpeg', '.gif', '.webp'))
        packs[label] = mine
        out(f'  [{label}] 本人上传表情包 {len(mine)} 套，本地图片 {images} 张')
    if packs['旧站']:
        out(f'  [新站] 旧表情包 ID 已被占用：{sum(1 for p in packs["旧站"] if (NEW_ROOT / "stickers" / p).exists())} 套')

    for label, root, uid in (('旧站', OLD_ROOT, old_uid), ('新站', NEW_ROOT, new_uid)):
        db = root / 'configs' / 'image_usage.db'
        if db.is_file():
            c = ro(db)
            try:
                for t in ('image_days', 'image_reservations'):
                    if t in tables(c):
                        n = c.execute(f'SELECT COUNT(*) FROM "{t}" WHERE user_id=?', (uid,)).fetchone()[0]
                        out(f'  [{label}] {t}：{n} 行')
            finally:
                c.close()

    out(f'\nINVENTORY_OK old={old_uid} new={new_uid}；只读，未修改任何数据，未输出邮箱、昵称、密钥或内容。')


if __name__ == '__main__':
    main()
