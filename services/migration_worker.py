"""Persistent email migration worker. Run under systemd, separately from Flask."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import migration_gate as queue
from services import migration_engine as engine


class Blocked(Exception):
    """Only fixed, administrator-safe messages may cross this boundary."""


def account(root, email, label):
    with closing(engine.ro(root / 'configs/users.db')) as db:
        rows = db.execute('SELECT id,display_name,is_frozen,auth_version FROM users '
                          'WHERE lower(trim(email))=?', (email,)).fetchall()
        if not rows:
            raise Blocked(label + ('没有账号，请先在上方新建账号，再重新检查' if label == '新站' else '没有此邮箱，请核对后重新提交'))
        if len(rows) != 1 or rows[0][2]:
            raise Blocked(label + '邮箱匹配不唯一或账号被冻结，请核对账号状态')
        return rows[0]


def identity(job):
    old = account(engine.OLD_ROOT, job['email'], '旧站')
    new = account(engine.NEW_ROOT, job['email'], '新站')
    env = engine.effective_env(engine.NEW_CODE, engine.NEW_SERVICES[0])
    admins = {int(i.strip()) for i in env.get('SAKI_ADMIN_USER_IDS', '').split(',') if i.strip().isdigit()}
    if job['actor'] not in admins or new[0] in admins or min(old[0], new[0]) <= 0:
        raise Blocked('管理员权限已变化或目标为受保护账号')
    with closing(engine.ro(engine.NEW_ROOT / 'configs/users.db')) as db:
        if db.execute('SELECT 1 FROM users WHERE id=? AND NOT coalesce(is_frozen,0)',
                      (job['actor'],)).fetchone() is None:
            raise Blocked('提交人已失效')
    return old, new


def defaults():
    if engine.TEST:
        return {'version': 2}
    from core.model_settings import defaults as model_defaults
    return model_defaults()


def initialize(stage):
    configs = stage / 'configs'
    configs.mkdir(exist_ok=True)
    for name, value in {**engine.EMPTY_JSON, 'api_settings.json': defaults()}.items():
        if not (configs / name).exists():
            engine.write_private_json(configs / name, value)
    (configs / 'global_user_persona.md').touch(exist_ok=True)


def fingerprint(ctx, accounts):
    if not ctx.target.is_dir() or not ctx.old_home.is_dir():
        raise Blocked('账号个人目录缺失，无法迁移')
    entries = engine.walk(ctx.target)
    if any(Path(key).name in engine.REFUSE_NAMES or key.endswith(engine.SIDE_SUFFIXES) for key in entries):
        raise Blocked('新站仍有未完成的写入，请退出账号后重新检查')
    content = engine.content_view(entries)
    source = engine.walk(ctx.old_home)
    body = json.dumps([accounts, content, engine.content_view(source)], sort_keys=True).encode()
    return hashlib.sha256(body).hexdigest()


def ensure_quiet(ctx, check_batches=True):
    if not engine.TEST and any(engine.show(u, 'ActiveState').get('ActiveState') != 'inactive'
                               for u in engine.OLD_SERVICES):
        raise Blocked('旧站仍有运行中的服务，无法保证备份一致')
    if any((engine.NEW_ROOT / 'configs/account-lifecycle' / str(ctx.new_uid) / flag).exists()
           for flag in ('deleting', 'deleted')):
        raise Blocked('目标账号正在注销')
    if not check_batches:
        return
    for folder in engine.batch_root().glob(f'user-*-to-{ctx.new_uid}-*'):
        if (folder / 'APPLYING').exists() or ((folder / 'APPLIED').exists()
                                             and not (folder / 'ROLLED_BACK').exists()):
            raise Blocked('该目标已有提交或未完成的切换记录，禁止重复迁入')


def process(job):
    def update(state, message, **values):
        nonlocal phase
        with queue.database(engine.NEW_ROOT) as db:
            queue.save(db, job['id'], state, message, **values)
        phase = state

    phase = 'checking'
    folder = None
    try:
        old, new = identity(job)
        ctx = engine.context(old[0], new[0])
        ensure_quiet(ctx)
        stamp = fingerprint(ctx, (old, new))
        fields = dict(old_id=old[0], new_id=new[0], fingerprint=stamp, approval=None)
        if not (ctx.old_home / 'configs/characters.json').is_file():
            raise Blocked('旧站个人资料不完整，无法迁入')
        extra = set(engine.target_extras(ctx))
        api = ctx.target / 'configs/api_settings.json'
        if api.exists() and engine.load_json(api) != defaults():
            extra.add('configs/api_settings.json')
        mismatch = not old[1] or old[1] != new[1] or old[1].lower() == job['email']
        if job['approval'] != stamp:
            if extra:
                warning = '两站昵称不一致或不可核实。' if mismatch else ''
                return update('conflict', warning + f'新站有 {len(extra)} 个非默认文件。'
                              '替换将移走全部新站个人资料，包括聊天、角色、设置及密钥。原目录保留在备份中。', **fields)
            if mismatch:
                return update('identity', '昵称不一致或不可核实，请另行确认两站账号属于同一人。', **fields)
        if job['approval'] and job['approval'] != stamp:
            raise Blocked('确认后资料已变化，请重新检查')

        def validate():
            ensure_quiet(ctx, check_batches=False)
            if fingerprint(ctx, identity(job)) != stamp:
                raise Blocked('账号或新站资料已变化，需要再次确认')
            if not (ctx.old_home / 'configs/characters.json').is_file():
                raise Blocked('源资料已变化')

        ctx.validate = validate
        ctx.replace = bool(extra)
        ctx.keep_cloud = True
        ctx.initialize_defaults = initialize
        ctx.record_batch = lambda name: update('staging', '备份、复制云文件并核验数据', batch=name)
        update('staging', '正在准备备份', **fields)
        name = engine.stage_action(ctx)
        folder = engine.batch_root() / name
        manifest = engine.load_json(folder / 'manifest.json')
        validate()
        ensure_quiet(ctx)
        if any(engine.show(unit, 'ActiveState').get('ActiveState') != 'active' for unit in engine.NEW_SERVICES):
            raise Blocked('新站服务未全部运行，请稍后重新检查')
        update('installing', '复核并切换个人目录，网站可能短暂中断')
        engine.apply_action(ctx, name)
        update('verifying', '检查迁入结果和服务')
        if engine.verify_action(ctx, name) or any(
                engine.show(u, 'ActiveState').get('ActiveState') != 'active' for u in engine.NEW_SERVICES):
            raise Blocked('迁移后验收异常')
        if not engine.TEST:
            import sqlite3
            with closing(sqlite3.connect(engine.NEW_ROOT / 'configs/users.db')) as users, users:
                if users.execute("SELECT 1 FROM sqlite_master WHERE name='onboarding_progress'").fetchone():
                    users.execute("DELETE FROM onboarding_progress WHERE user_id=?", (new[0],))
        report = manifest['report']
        update('done', f"迁移通过，角色 {report['角色索引']}，群聊 {report['群聊索引']}，"
               f"云文件 {len(manifest['objects'])}。请用新站密码重新登录。")
    except Exception as exc:
        if phase == 'verifying' or (phase == 'installing' and
                any((folder / flag).exists() for flag in ('APPLYING', 'APPLIED', 'FAILED'))):
            update('review', '切换或验收异常，队列已暂停。请核对服务与备份，勿重复提交')
            return
        reason = '检查未通过，请检查服务、存储空间和配置后重试'
        if isinstance(exc, Blocked):
            reason = str(exc)
        elif isinstance(exc, engine.Stop):
            for key, text in [('JSON', '旧站 JSON 文件无法解析，请检查来源数据'), ('定时任务', '临近定时备份，请稍后重试'), ('同名对象', '云文件同名且内容不同，未覆盖'),
                              ('凭证', '凭证校验失败'), ('链接', '媒体引用缺失或不兼容'),
                              ('旧引用', '仍有未映射的旧链接'), ('未完成', '存在未完成写入'),
                              ('变化', '资料发生变化，请重新检查'), ('媒体不完整', '角色、群聊或媒体不完整')]:
                if key in str(exc):
                    reason = text
                    break
        update('blocked', reason, approval=None)


def main():
    os.umask(0o077)
    if engine.TEST or engine.NEW_ROOT != Path('/var/lib/sakiglobal'):
        raise SystemExit('Unexpected migration environment')
    engine.out = lambda *args: None
    with (engine.batch_root() / '.worker.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        queue.recover(engine.NEW_ROOT)
        while True:
            job = queue.claim(engine.NEW_ROOT)
            if job:
                process(job)
            else:
                time.sleep(3)


if __name__ == '__main__':
    main()
