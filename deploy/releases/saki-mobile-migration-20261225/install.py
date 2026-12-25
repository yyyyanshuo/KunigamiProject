import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path('/var/www/sakiglobal')
PACKAGE = Path(__file__).resolve().parent
SERVICES = ['sakiglobal.service']
ALL_SERVICES = SERVICES + ['sakiglobal-task.service','sakiglobal-agent.service']
UNIT = 'sakiglobal-migration.service'
SYSTEM = Path('/etc/systemd/system') / UNIT
BACKUP = Path('/var/backups/sakiglobal') / PACKAGE.name
SERVICE_USER = ['sudo', '-n', '-u', 'ubuntu', '-g', 'www-data']
SITE = 'https://hellosaki.com'
MARKERS = {
    'zh-CN': ('即可关闭页面', '备份并替换'),
    'ja': ('画面を閉じられます', 'バックアップ後'),
    'en': ('close the page', 'back up and replace'),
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
        if lang:
            assert response.headers.get('Content-Language') == lang
        return response.read().decode()


def health(check_release):
    for attempt in range(18):
        try:
            fetch('/login?release=' + PACKAGE.name)
            assert all(subprocess.call(['systemctl','is-active','--quiet',u])==0 for u in ALL_SERVICES)
            if check_release:
                for lang, words in MARKERS.items():
                    page = fetch(f'/guide?release={PACKAGE.name}-{lang}', lang)
                    section = page.split('id="legacy-migration"', 1)[1].split('</section>', 1)[0]
                    assert f'lang="{lang}"' in page[:300] and all(word in section for word in words), lang
                print('GUIDES_OK', *MARKERS)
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
    assert not os.path.lexists(SYSTEM)
    assert not (Path('/var/lib/sakiglobal/migration-backups/queue.sqlite')).exists()
    assert subprocess.check_output(['systemctl','show',UNIT,'-p','LoadState','--value'],text=True).strip()=='not-found'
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
    unit_added = False
    verify_baseline()
    try:
        for name, (prior, data, attrs) in installed.items():
            path = ROOT / name
            assert (path.read_bytes() if path.exists() else None) == prior, name
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            write(path, data, attrs)
            written.append(name)

        source = ROOT / 'services' / UNIT
        run('install','-o','root','-g','root','-m','0644',source,SYSTEM)
        unit_added = True
        assert SYSTEM.read_bytes() == source.read_bytes()
        run('systemd-analyze','verify',str(SYSTEM))
        run('systemctl','daemon-reload')
        run(*SERVICE_USER,str(ROOT/'venv/bin/python'),'-I','-B',str(PACKAGE/'worker_probe.py'),cwd=ROOT)
        run(
            *SERVICE_USER, str(ROOT / 'venv/bin/python'), '-B', str(PACKAGE / 'probe.py'),
            cwd=ROOT, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
        )
        run('systemctl','restart',*SERVICES)
        health(True)
        run('systemctl','enable','--now',UNIT)
        time.sleep(7)
        run('systemctl','is-active',UNIT)
        run('systemctl','is-enabled',UNIT)
        assert subprocess.check_output(['systemctl','show',UNIT,'-p','NRestarts','--value'],text=True).strip()=='0'
        assert Path('/var/lib/sakiglobal/migration-backups/queue.sqlite').is_file()
        for name, hashes in manifest.items():
            assert digest((ROOT / name).read_bytes()) == hashes['after'], name
        print('RELEASE_OK hashes, services, migration checks and public guides')
    except BaseException:
        if unit_added:
            subprocess.run(['systemctl','disable','--now',UNIT])
            SYSTEM.unlink()
            run('systemctl','daemon-reload')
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
