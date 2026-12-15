"""Confirm production still matches this release's base, then record its exact SHA-256 as 'before'.

Read-only on the server. This package was prepared away from production, so its 'before'
hashes are predictions (the latest release payload of each file, or the base commit). Past
releases were built on different machines and left a mix of CRLF and LF line endings on the
server, so a hash can differ while the content is the same.

For every file the release replaces:
- same hash as predicted: nothing to do;
- same content as the base commit apart from line endings: record the server's real hash;
- CHANGELOG.md with different wording: record the server's hash and show the difference
  (it is a document, and this release replaces it with the repository's version);
- anything else: stop. The server has code this release was not built on; a person decides.
Files this release adds must not exist on the server yet.

Usage, from the repository root (WSL), with the same key and known_hosts as check-release.py:
    .venv/bin/python deploy/releases/saki-album-copy-20261212/refresh_baseline.py
"""
import argparse
import base64
import difflib
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

PACKAGE = Path(__file__).resolve().parent
REPO = PACKAGE.parents[2]
BASE = 'fe80d570572a6658b86bb0f2199c2bcb8900a51b'
HOST = 'ubuntu@43.160.218.82'
REMOTE_READ = """
import base64, json, sys
from pathlib import Path

root = Path('/var/www/sakiglobal')
out = {}
for name in json.load(sys.stdin):
    path = root / name
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError('Unexpected production path')
    if path.exists() and not path.is_file():
        raise ValueError('Expected a regular production file')
    out[name] = base64.b64encode(path.read_bytes()).decode() if path.exists() else None
print(json.dumps(out))
"""


def production_files(names, key, hosts):
    with tempfile.TemporaryDirectory(prefix='saki-album-copy-baseline-') as temp:
        private = Path(temp) / 'identity'
        private.touch(mode=0o600)
        shutil.copyfile(key, private)
        remote = shlex.join(['sudo', '-n', '/usr/bin/python3', '-I', '-B', '-c', REMOTE_READ])
        result = subprocess.run(
            ['ssh', '-i', str(private), '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
             '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={hosts}',
             '-o', 'ConnectTimeout=8', HOST, remote],
            input=json.dumps(names), text=True, stdout=subprocess.PIPE, check=True, timeout=90,
        )
    return {name: None if value is None else base64.b64decode(value) for name, value in json.loads(result.stdout).items()}


def base_file(name):
    return subprocess.run(['git', '-C', str(REPO), 'show', f'{BASE}:{name}'], capture_output=True, check=True).stdout


def plain(data):
    return data.replace(b'\r\n', b'\n')


def show_difference(name, server, base, limit=60):
    lines = list(difflib.unified_diff(
        plain(base).decode('utf-8', 'replace').splitlines(), plain(server).decode('utf-8', 'replace').splitlines(),
        f'base {BASE[:7]}:{name}', f'server:{name}', lineterm='', n=1))
    for line in lines[:limit]:
        print('   ', line)
    if len(lines) > limit:
        print(f'    … {len(lines) - limit} more lines')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--key', type=Path, default=Path('/mnt/c/itoshirin.pem'))
    parser.add_argument('--known-hosts', type=Path, default=Path('/mnt/c/Users/96980/.ssh/known_hosts'))
    args = parser.parse_args()

    manifest_path = PACKAGE / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    server = production_files(list(manifest), args.key.resolve(), args.known_hosts.resolve())
    updated, problems = [], []
    for name, hashes in manifest.items():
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
            print(f'same      {name}')
            continue
        base = base_file(name)
        if plain(current) == plain(base):
            print(f'endings   {name}: same content as {BASE[:7]}, line endings differ; recording the server hash')
        elif name == 'CHANGELOG.md':
            print(f'wording   {name}: document text differs from {BASE[:7]} (the release replaces it):')
            show_difference(name, current, base)
        else:
            problems.append(f'{name}: the server copy differs from {BASE[:7]} beyond line endings')
            print(f'DIFFERENT {name}:')
            show_difference(name, current, base)
            continue
        hashes['before'] = actual
        updated.append(name)

    if problems:
        print('\nSTOP: production does not match the base this release was built on. Nothing was changed.')
        for problem in problems:
            print(' -', problem)
        return 1
    if updated:
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
        print(f'\nUpdated the recorded server hash of {len(updated)} file(s) in manifest.json: {", ".join(updated)}')
    print(f'PASS: production baseline confirmed for {len(manifest)} files (read-only)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
