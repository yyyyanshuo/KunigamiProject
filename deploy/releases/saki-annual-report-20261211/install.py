"""Install the 2026 annual report on production, verify it, and roll back on any failure.

Started as root by deploy_release.py through systemd-run. Nothing is written until the
keyword libraries and every file's production baseline check out. After the files are in
place both the web and the task service restart: the task service then computes the
preview account's report (ANNUAL_REPORT_PREVIEW_USERS, default user 1) at once, and
everyone else's at 04:30 Beijing time.
"""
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
SERVICES = ['sakiglobal.service', 'sakiglobal-task.service']
ALL_SERVICES = SERVICES + ['sakiglobal-agent.service']
BACKUP = Path('/var/backups/sakiglobal') / PACKAGE.name
SERVICE_USER = ['sudo', '-n', '-u', 'ubuntu', '-g', 'www-data']
SITE = 'https://hellosaki.com'
MARKERS = {
    'zh-CN': ('你的报告生成后', '保存图片'),
    'ja': ('あなたのレポートが作成されると', '画像を保存'),
    'en': ('once your report has been generated', 'Save image'),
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
                for lang, words in MARKERS.items():
                    page = fetch(f'/guide?release={PACKAGE.name}-{lang}', lang)
                    section = page.split('id="annual-report"', 1)[1].split('</section>', 1)[0]
                    assert f'lang="{lang}"' in page[:300] and all(word in section for word in words), lang
                assert 'SakiAnnualExport' in fetch('/static/annual-report-export.js?release=' + PACKAGE.name)
                try:
                    fetch('/api/annual-report?release=' + PACKAGE.name)
                    raise AssertionError('the report API answered without sign-in')
                except urllib.error.HTTPError as error:
                    assert error.code == 401, error.code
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


def task_log(since):
    """Annual report lines from the task service: counts, account numbers and error types only."""
    result = subprocess.run(
        ['journalctl', '-u', 'sakiglobal-task.service', '--since', since, '--no-pager', '-o', 'cat'],
        capture_output=True, text=True, check=False,
    )
    return [line for line in result.stdout.splitlines() if line.startswith('[Annual Report]')]


def main():
    os.umask(0o077)
    # The keyword page needs these in the service's environment; check before touching anything.
    run(*SERVICE_USER, str(ROOT / 'venv/bin/python'), '-I', '-c', 'import jieba, janome.tokenizer', cwd='/')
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
    since = time.strftime('%Y-%m-%d %H:%M:%S')
    try:
        for name, (prior, data, attrs) in installed.items():
            path = ROOT / name
            assert (path.read_bytes() if path.exists() else None) == prior, name
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            write(path, data, attrs)
            written.append(name)
        since = time.strftime('%Y-%m-%d %H:%M:%S')
        run('systemctl', 'restart', *SERVICES)
        health(True)
        run(
            *SERVICE_USER, str(ROOT / 'venv/bin/python'), '-B', str(PACKAGE / 'probe.py'),
            cwd=ROOT, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
        )
        for name, hashes in manifest.items():
            assert digest((ROOT / name).read_bytes()) == hashes['after'], name
        print('RELEASE_OK annual report 2026: public login, guides in three languages, export script, '
              'signed-out API 401, synthetic probe; installed hashes match')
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

    # Informational, after a successful install: the preview account's report. A pending or
    # failed preview does not undo the release; it only means the entry waits for the night.
    lines = []
    for _ in range(60):
        lines = task_log(since)
        if any(line.startswith('[Annual Report] preview') for line in lines):
            break
        time.sleep(3)
    for line in lines:
        print('TASK_LOG', line)
    if not any(line.startswith('[Annual Report] preview') for line in lines):
        print('PREVIEW_PENDING no preview line within 3 minutes; check sakiglobal-task logs')
    run('systemctl', 'is-active', *ALL_SERVICES)
    subprocess.run(['systemctl', 'show', 'sakiglobal-task.service', '-p', 'MemoryCurrent', '-p', 'NRestarts'], check=False)


if __name__ == '__main__':
    main()
