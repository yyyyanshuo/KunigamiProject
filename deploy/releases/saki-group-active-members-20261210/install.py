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
SERVICES = ['sakiglobal.service', 'sakiglobal-task.service']
ALL_SERVICES = SERVICES + ['sakiglobal-agent.service']
BACKUP = Path('/var/backups/sakiglobal') / PACKAGE.name
MARKERS = {
    'zh-CN': '点击“主动消息频率”一行可展开设置，折叠时只显示当前倍率',
    'ja': '「自発的メッセージの頻度」行をクリックすると展開して設定でき、折りたたみ時は現在の倍率だけを表示します',
    'en': 'Click the “Proactive message frequency” row in group settings to expand the controls; when collapsed, it shows only the current multiplier',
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


def health(check_guides):
    for attempt in range(18):
        try:
            with urllib.request.urlopen(
                'https://hellosaki.com/login?release=' + PACKAGE.name, timeout=8
            ) as response:
                assert response.status == 200
            if check_guides:
                for language, marker in MARKERS.items():
                    request = urllib.request.Request(
                        f'https://hellosaki.com/guide?release={PACKAGE.name}-{language}',
                        headers={'Accept-Language': language, 'Cache-Control': 'no-cache'},
                    )
                    with urllib.request.urlopen(request, timeout=8) as response:
                        page = response.read().decode()
                    section = page.split('id="groups"', 1)[1].split('</section>', 1)[0]
                    assert f'<html lang="{language}">' in page, language
                    assert marker in section, language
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
    shutil.rmtree(BACKUP, ignore_errors=True)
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
        run(
            str(ROOT / 'venv/bin/python'),
            '-B',
            str(PACKAGE / 'probe.py'),
            cwd=ROOT,
            env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
        )
        run('systemctl', 'restart', *SERVICES)
        health(True)
        for name, hashes in manifest.items():
            assert digest((ROOT / name).read_bytes()) == hashes['after'], name
        print('RELEASE_OK group member timing, collapsible frequency UI and three guides')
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
        raise


if __name__ == '__main__':
    main()
