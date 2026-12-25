"""Atomic installer and post-install verifier for saki-route-url-models-20261225."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path('/var/www/sakiglobal')
PACKAGE = Path(__file__).resolve().parent
SERVICES = ['sakiglobal.service', 'sakiglobal-task.service', 'sakiglobal-migration.service']
ALL_SERVICES = SERVICES + ['sakiglobal-agent.service']
BACKUP = Path('/var/backups/sakiglobal') / PACKAGE.name
SERVICE_USER = ['sudo', '-n', '-u', 'ubuntu', '-g', 'www-data']
SITE = 'https://hellosaki.com'
MARKERS = {
    'zh-CN': ('会自动补 <code>/v1</code>', '跳过 <code>/v1beta</code>', '获取模型列表'),
    'ja': ('自動で <code>/v1</code>', '<code>/v1beta</code> を追加しない', 'モデル一覧を取得'),
    'en': ('automatically add <code>/v1</code>', 'skips <code>/v1beta</code>', 'Fetch model list'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot():
    users = Path('/var/lib/sakiglobal/users')
    result = {}
    for u in users.iterdir():
        if u.name.isdigit() and u.is_dir() and not u.is_symlink():
            for name in ('api_settings.json', 'credentials.json'):
                p = u / 'configs' / name
                assert p.resolve() == p
                result[p] = digest(p.read_bytes()) if p.exists() else None
    assert any(result.values())
    return result


def ready():
    queue_path = Path('/var/lib/sakiglobal/migration-backups/queue.sqlite')
    if not queue_path.exists():
        return
    with sqlite3.connect(f'file:{queue_path}?mode=ro', uri=True) as db:
        count = db.execute(
            "SELECT count(*) FROM tasks WHERE state in ('queued','checking','staging','installing','verifying')"
        ).fetchone()[0]
        assert not count, 'migration busy'


def write(path, data, attrs):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fchown(handle.fileno(), attrs.st_uid, attrs.st_gid)
            os.fchmod(handle.fileno(), attrs.st_mode & 0o777)
            os.fsync(handle.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def fetch(path, lang=None):
    headers = {'Cache-Control': 'no-cache'}
    if lang:
        headers['Accept-Language'] = lang
    request = urllib.request.Request(SITE + path, headers=headers)
    with urllib.request.urlopen(request, timeout=10) as response:
        assert response.status == 200, (path, response.status)
        if lang:
            assert response.headers.get('Content-Language') == lang, (lang, response.headers.get('Content-Language'))
        return response.read().decode()


def post_unauth_models():
    request = urllib.request.Request(
        SITE + '/api/system_config/models',
        data=b'{}',
        headers={'Content-Type': 'application/json', 'Cache-Control': 'no-cache'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raise AssertionError(f'Expected 401 for unauthenticated POST, got {response.status}')
    except urllib.error.HTTPError as error:
        assert error.code == 401, f'Expected 401 for unauthenticated POST, got {error.code}'


def health(check_release):
    for attempt in range(18):
        try:
            fetch('/login?release=' + PACKAGE.name)
            run('systemctl', 'is-active', *ALL_SERVICES)
            if check_release:
                for lang, words in MARKERS.items():
                    page = fetch(f'/guide?release={PACKAGE.name}-{lang}', lang)
                    assert f'lang="{lang}"' in page[:300], lang
                    section = page.split('id="models"', 1)[1].split('</section>', 1)[0]
                    for word in words:
                        assert word in section, (lang, word)
                print('GUIDES_OK', *MARKERS)

                js = fetch(f'/static/model-settings.js?release={PACKAGE.name}')
                assert 'resolveEndpointPreview' in js and 'fetchRouteModels' in js
                css = fetch(f'/static/model-settings.css?release={PACKAGE.name}')
                assert 'btn-fetch-models' in css
                ui = json.loads(fetch(f'/static/locales/ui.json?release={PACKAGE.name}'))
                assert '获取模型列表' in json.dumps(ui, ensure_ascii=False)
                post_unauth_models()
                print('STATIC_AND_AUTH_OK')
            return
        except Exception:
            if attempt == 17:
                raise
            time.sleep(2)


def verify_baseline():
    manifest = json.loads((PACKAGE / 'manifest.json').read_text())
    installed = {}
    for name, hashes in manifest.items():
        path = ROOT / name
        assert path.resolve() == path
        prior = path.read_bytes() if path.exists() else None
        data = (PACKAGE / 'files' / name).read_bytes()
        assert (digest(prior) if prior is not None else None) == hashes['before'], name
        assert digest(data) == hashes['after'], name
        if name.endswith('.py'):
            compile(data, name, 'exec')
        if name == 'static/locales/ui.json':
            json.loads(data.decode('utf-8'))
        installed[name] = prior, data, path.stat() if prior is not None else (ROOT / 'app.py').stat()
    return installed


def main():
    os.umask(0o077)
    ready()
    installed = verify_baseline()
    manifest = json.loads((PACKAGE / 'manifest.json').read_text())
    assert not BACKUP.exists(), BACKUP
    BACKUP.mkdir(mode=0o700, parents=True)
    shutil.copy2(PACKAGE / 'manifest.json', BACKUP / 'manifest.json')
    for name, (prior, _, _) in installed.items():
        if prior is not None:
            source = ROOT / name
            dest = BACKUP / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
            assert dest.read_bytes() == prior
    before = snapshot()
    ready()
    written = []
    verify_baseline()
    try:
        for name, (prior, data, attrs) in installed.items():
            path = ROOT / name
            assert (path.read_bytes() if path.exists() else None) == prior, name
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            write(path, data, attrs)
            written.append(name)

        run('systemctl', 'restart', *SERVICES)
        health(True)
        run(
            *SERVICE_USER, str(ROOT / 'venv/bin/python'), '-B', str(PACKAGE / 'probe.py'),
            cwd=ROOT, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
        )
        for name, hashes in manifest.items():
            assert digest((ROOT / name).read_bytes()) == hashes['after'], name
        after = snapshot()
        changed = sum(after.get(p, False) != v for p, v in before.items())
        assert changed == 0, f'Unexpected user config change count: {changed}'
        print(
            'CONFIGS', len(before) // 2, 'accounts',
            sum(v is not None and p.name == 'api_settings.json' for p, v in before.items()), 'settings',
            sum(v is not None and p.name == 'credentials.json' for p, v in before.items()), 'credential stores',
            changed, 'changed',
        )
        print('RELEASE_OK hashes, services, probe, static, models-auth and public guides')
    except BaseException:
        for name in reversed(written):
            prior, _, attrs = installed[name]
            if prior is None:
                (ROOT / name).unlink(missing_ok=True)
            else:
                write(ROOT / name, (BACKUP / name).read_bytes(), attrs)
        if written:
            run('systemctl', 'restart', *SERVICES)
            health(False)
            print('ROLLBACK_OK')
        raise


if __name__ == '__main__':
    main()
