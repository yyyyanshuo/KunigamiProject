import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path('/var/www/sakiglobal')
PACKAGE = Path(__file__).resolve().parent
SERVICES = ['sakiglobal.service']
ALL_SERVICES = SERVICES + ['sakiglobal-task.service', 'sakiglobal-agent.service']
BACKUP = Path('/var/backups/sakiglobal') / PACKAGE.name
MARKERS = {
    'zh-CN': ('识图提示请求过于频繁',), 'ja': ('画像認識が回数制限',),
    'en': ('If image recognition is rate limited',),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data, attrs):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fchown(f.fileno(), attrs.st_uid, attrs.st_gid)
            os.fchmod(f.fileno(), attrs.st_mode & 0o777)
            os.fsync(f.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def health(check_guides, expected_ui_sha=None):
    for attempt in range(18):
        try:
            with urllib.request.urlopen('https://hellosaki.com/login?release=saki-vision-20261208', timeout=8) as response:
                assert response.status == 200
            if check_guides:
                if expected_ui_sha:
                    ui_req = urllib.request.Request(
                        'https://hellosaki.com/static/locales/ui.json?release=saki-vision-20261208',
                        headers={'Cache-Control': 'no-cache'},
                    )
                    with urllib.request.urlopen(ui_req, timeout=8) as response:
                        assert response.status == 200
                        assert digest(response.read()) == expected_ui_sha, 'ui.json public hash mismatch'
                for lang, words in MARKERS.items():
                    request = urllib.request.Request(
                        f'https://hellosaki.com/guide?release=saki-vision-20261208-{lang}',
                        headers={'Accept-Language': lang, 'Cache-Control': 'no-cache'},
                    )
                    with urllib.request.urlopen(request, timeout=8) as response:
                        page = response.read().decode()
                    section = page.split('id="chat-images"', 1)[1].split('</section>', 1)[0]
                    assert f'<html lang="{lang}">' in page and all(word in section for word in words), lang
            run('systemctl', 'is-active', *ALL_SERVICES)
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
        installed[name] = prior, data, path.stat() if prior is not None else (ROOT / 'app.py').stat()
    return installed


def main():
    os.umask(0o077)
    installed = verify_baseline()
    manifest = json.loads((PACKAGE / 'manifest.json').read_text())
    BACKUP.mkdir(mode=0o700)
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
        run(str(ROOT / 'venv/bin/python'), '-B', str(PACKAGE / 'probe.py'), cwd=ROOT, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'})
        run('systemctl', 'restart', *SERVICES)
        health(True, expected_ui_sha=manifest['static/locales/ui.json']['after'])
        for name, hashes in manifest.items():
            assert digest((ROOT / name).read_bytes()) == hashes['after'], name
        print('RELEASE_OK public login, ui.json, and three chat guides; installed hashes match')
    except BaseException:
        for name in reversed(written):
            prior, _, attrs = installed[name]
            if prior is None:
                (ROOT / name).unlink()
            else:
                write(ROOT / name, (BACKUP / name).read_bytes(), attrs)
        if written:
            run('systemctl', 'restart', *SERVICES)
            health(False)
            print('ROLLBACK_OK')
        raise


if __name__ == '__main__':
    main()
