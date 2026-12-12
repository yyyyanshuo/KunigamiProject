"""Install the multi-image copy fix on production, verify it, and roll back on any failure.

Started as root through systemd-run (by the release gate or deploy_release.py). Nothing is
written until every file's production baseline checks out. Only templates and documents
change, so only the web service restarts; the task and agent services keep running.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import urllib.request

ROOT = Path('/var/www/sakiglobal')
PACKAGE = Path(__file__).resolve().parent
SERVICES = ['sakiglobal.service']
ALL_SERVICES = SERVICES + ['sakiglobal-task.service', 'sakiglobal-agent.service']
BACKUP = Path('/var/backups/sakiglobal') / PACKAGE.name
SERVICE_USER = ['sudo', '-n', '-u', 'ubuntu', '-g', 'www-data']
SITE = 'https://hellosaki.com'
MARKERS = {
    'zh-CN': '复制成功后，按钮会显示对勾',
    'ja': 'コピーが完了すると、ボタンにチェックマークが表示されます',
    'en': 'A check mark appears when the copy succeeds',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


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
    with urllib.request.urlopen(request, timeout=8) as response:
        assert response.status == 200, (path, response.status)
        return response.read().decode()


def health(check_release):
    for attempt in range(18):
        try:
            fetch('/login?release=' + PACKAGE.name)
            run('systemctl', 'is-active', *ALL_SERVICES)
            if check_release:
                for lang, marker in MARKERS.items():
                    page = fetch(f'/guide?release={PACKAGE.name}-{lang}', lang)
                    section = page.split('id="chat-images"', 1)[1].split('<h3', 1)[0]
                    assert f'lang="{lang}"' in page[:300] and marker in section, lang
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
        installed[name] = prior, data, path.stat() if prior is not None else (ROOT / 'CHANGELOG.md').stat()
    return installed


def main():
    os.umask(0o077)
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
    written = []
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
        print('RELEASE_OK album copy: public login, guides in three languages, chat page probe; '
              'installed hashes match')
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
    run('systemctl', 'is-active', *ALL_SERVICES)


if __name__ == '__main__':
    main()
