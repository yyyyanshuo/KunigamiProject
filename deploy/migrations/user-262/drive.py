#!/usr/bin/env python3
"""Run this migration's server-side steps from the user's WSL machine.

    python3 deploy/migrations/user-262/drive.py inventory

Uses the administrator key that stays on the user's computer, the same way
as deploy/releases/*/deploy_release.py. The inventory is streamed over SSH
stdin and runs as the service user (ubuntu); nothing is uploaded or written.
"""
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
OLD_USER_ID = '262'
HOST = 'ubuntu@43.160.218.82'
KEY = '/mnt/c/itoshirin.pem'
SSH_OPTIONS = [
    '-o', 'IdentitiesOnly=yes',
    '-o', 'BatchMode=yes',
    '-o', 'StrictHostKeyChecking=yes',
    '-o', 'UserKnownHostsFile=/mnt/c/Users/96980/.ssh/known_hosts',
    '-o', 'ConnectTimeout=8',
]
PYTHON = '/var/www/sakiglobal/venv/bin/python'


def main(action):
    if action != 'inventory':
        raise SystemExit('usage: drive.py inventory')
    # WSL kernels report "microsoft" in their release; Git Bash/MSYS cannot read /mnt/c paths.
    if 'microsoft' not in platform.uname().release.lower() or not Path(KEY).is_file():
        raise SystemExit(f'STOP: 需要在 WSL 中运行，并能读取 {KEY}（Windows 的 Git Bash/MSYS 不行）')
    with tempfile.TemporaryDirectory(prefix='saki-migration-') as directory:
        key = Path(directory) / 'identity'
        key.touch(mode=0o600)
        shutil.copyfile(KEY, key)
        options = ['-i', str(key), *SSH_OPTIONS]
        subprocess.run(['ssh', *options, HOST,
                        'test "$(hostname)" = VM-0-10-ubuntu && test -d /var/www/kunigami && test -d /var/lib/sakiglobal'],
                       check=True, timeout=20)
        result = subprocess.run(['ssh', *options, HOST, f'{PYTHON} -I -B - {OLD_USER_ID}'],
                                input=(PACKAGE / 'inventory.py').read_bytes(), timeout=900)
        sys.exit(result.returncode)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '')
