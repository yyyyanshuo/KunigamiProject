"""Release from the dev machine through the restricted release gate (deploy/release-gate).

The deploy key ~/.ssh/saki_deploy_ed25519 can only run /usr/local/sbin/saki-release on the
server: read hashes and contents of release paths, upload a release package, start its
install.py, and read the install and annual report logs. The server's host keys are pinned
in deploy/release-gate/known_hosts. Run from the repository root:

    python3 deploy/saki_release.py ping
    python3 deploy/saki_release.py baseline deploy/releases/BATCH --base COMMIT
    python3 deploy/saki_release.py check    deploy/releases/BATCH
    python3 deploy/saki_release.py install  deploy/releases/BATCH
    python3 deploy/saki_release.py status   deploy/releases/BATCH
    python3 deploy/saki_release.py verify   deploy/releases/BATCH
    python3 deploy/saki_release.py report-log

baseline  confirms production still matches COMMIT and records the server's exact SHA-256 as
          'before' (only line endings, or CHANGELOG.md wording, may differ); otherwise stops.
check     the payload, the offline core regression and the production 'before' hashes.
install   refuses unless the package is committed and that commit is on GitHub, so every
          release is a reviewable commit; checks the baseline again right before uploading.
verify    the production hashes equal 'after'.
"""
import argparse
import base64
import difflib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

REPO = Path(__file__).resolve().parents[1]
HOST = 'saki-release@43.160.218.82'
KEY = Path.home() / '.ssh' / 'saki_deploy_ed25519'
KNOWN_HOSTS = REPO / 'deploy' / 'release-gate' / 'known_hosts'
PACKAGE_ENTRIES = ('manifest.json', 'files', 'install.py', 'probe.py')


def checker():
    spec = importlib.util.spec_from_file_location('check_release', REPO / 'deploy' / 'check-release.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def remote(args, data=None, capture=True):
    if not KNOWN_HOSTS.is_file():
        raise SystemExit('deploy/release-gate/known_hosts is missing: install the release gate first')
    command = ['ssh', '-T', '-i', str(KEY), '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
               '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={KNOWN_HOSTS}',
               '-o', 'ConnectTimeout=8', HOST, shlex.join(args)]
    result = subprocess.run(command, input=data if data is not None else b'',
                            stdout=subprocess.PIPE if capture else None, timeout=600)
    if result.returncode:
        raise SystemExit(f'release gate refused or failed: {shlex.join(args)} (exit {result.returncode})')
    return result.stdout


def production_hashes(manifest):
    return json.loads(remote(['hashes'], json.dumps(list(manifest)).encode()))


def production_files(names):
    found = json.loads(remote(['read'], json.dumps(list(names)).encode()))
    return {name: None if value is None else base64.b64decode(value) for name, value in found.items()}


def git(*args):
    return subprocess.run(['git', '-C', str(REPO), *args], capture_output=True, check=True).stdout


def plain(data):
    return data.replace(b'\r\n', b'\n')


class Package:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.batch = self.path.name
        self.manifest_path = self.path / 'manifest.json'
        self.manifest = checker().read_manifest(self.manifest_path)

    def check_payload(self):
        checker().check_payload(self.path / 'files', self.manifest)

    def mismatches(self, side, hashes):
        expected = {name: value[side] for name, value in self.manifest.items()}
        return sorted(name for name in expected.keys() | hashes.keys() if expected.get(name, 0) != hashes.get(name, 0))

    def archive(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w:gz') as package:
            for name in PACKAGE_ENTRIES:
                package.add(self.path / name, arcname=name)
        return buffer.getvalue()


def baseline(package, base, read=production_files, show=print):
    """Decide, file by file, whether production still matches `base`; record its exact hashes."""
    server = read(list(package.manifest))
    updated, problems = [], []
    for name, hashes in package.manifest.items():
        current = server.get(name)
        if hashes['before'] is None:
            if current is not None:
                problems.append(f'{name}: already on the server, but this release adds it as a new file')
            continue
        if current is None:
            problems.append(f'{name}: missing on the server')
            continue
        actual = hashlib.sha256(current).hexdigest()
        if actual == hashes['before']:
            show(f'same      {name}')
            continue
        expected = git('show', f'{base}:{name}')
        if plain(current) == plain(expected):
            show(f'endings   {name}: same content as {base[:7]}, line endings differ; recording the server hash')
        elif name == 'CHANGELOG.md':
            show(f'wording   {name}: document text differs from {base[:7]} (the release replaces it):')
            for line in list(difflib.unified_diff(plain(expected).decode('utf-8', 'replace').splitlines(),
                                                  plain(current).decode('utf-8', 'replace').splitlines(),
                                                  'base', 'server', lineterm='', n=1))[:60]:
                show('    ' + line)
        else:
            problems.append(f'{name}: the server copy differs from {base[:7]} beyond line endings')
            continue
        hashes['before'] = actual
        updated.append(name)
    if problems:
        show('STOP: production does not match the base this release was built on. Nothing was changed.')
        for problem in problems:
            show(' - ' + problem)
        return 1
    if updated:
        package.manifest_path.write_text(json.dumps(package.manifest, indent=2, ensure_ascii=False) + '\n')
        show(f'Updated the recorded server hash of {len(updated)} file(s) in manifest.json: {", ".join(updated)}')
    show(f'PASS: production baseline confirmed for {len(package.manifest)} files (read-only)')
    return 0


def committed_and_pushed(package):
    relative = package.path.relative_to(REPO).as_posix()
    if git('status', '--porcelain', '--', relative).strip():
        return f'{relative} has uncommitted changes: commit them first'
    if not git('branch', '-r', '--contains', 'HEAD').strip():
        return 'this commit is not on GitHub yet: push it first'
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=['ping', 'baseline', 'check', 'install', 'status', 'verify', 'report-log'])
    parser.add_argument('package', nargs='?', type=Path)
    parser.add_argument('--base', help='commit the release was built on (baseline)')
    args = parser.parse_args(argv)
    if args.action == 'ping':
        print(remote(['ping']).decode().strip())
        return 0
    if args.action == 'report-log':
        remote(['report-log'], capture=False)
        return 0
    if args.package is None:
        parser.error('this action needs a release package folder')
    package = Package(args.package)
    if args.action == 'status':
        remote(['status', package.batch], capture=False)
        return 0
    if args.action == 'baseline':
        if not args.base:
            parser.error('baseline needs --base COMMIT')
        return baseline(package, git('rev-parse', '--verify', args.base + '^{commit}').decode().strip())
    if args.action == 'verify':
        wrong = package.mismatches('after', production_hashes(package.manifest))
        if wrong:
            print('Installed files differ from the release: ' + ', '.join(wrong))
            return 1
        print(f'PASS: production hashes match the release ({len(package.manifest)} files)')
        return 0

    package.check_payload()
    if args.action == 'check':
        python = REPO / '.venv' / 'bin' / 'python'
        subprocess.run([str(python if python.exists() else sys.executable), str(REPO / 'scripts' / 'check_core.py')],
                       cwd=REPO, check=True, env={**os.environ, 'TMPDIR': '/tmp'})
    if args.action == 'install':
        problem = committed_and_pushed(package)
        if problem:
            print('STOP: ' + problem)
            return 1
    wrong = package.mismatches('before', production_hashes(package.manifest))
    if wrong:
        print('STOP: production differs from the recorded baseline: ' + ', '.join(wrong))
        return 1
    if args.action == 'check':
        print(f'PASS: payload, offline core regression and production hashes ({len(package.manifest)} files)')
        return 0
    data = package.archive()
    digest = hashlib.sha256(data).hexdigest()
    print(remote(['upload', package.batch, digest], data).decode().strip())
    print(remote(['install', package.batch]).decode().strip())
    print(f'Installer started. Follow it with: python3 deploy/saki_release.py status {args.package}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
