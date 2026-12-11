"""Upload the validated payload and start the independent install unit."""
import hashlib
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
HOST = 'ubuntu@43.160.218.82'
SSH_OPTIONS = [
    '-o', 'IdentitiesOnly=yes',
    '-o', 'BatchMode=yes',
    '-o', 'StrictHostKeyChecking=yes',
    '-o', 'UserKnownHostsFile=/mnt/c/Users/96980/.ssh/known_hosts',
    '-o', 'ConnectTimeout=8',
]

BATCH = PACKAGE.name
REMOTE_DIR = '/home/ubuntu/saki-releases/' + BATCH
UNIT = BATCH + '-install'


def main(action):
    with tempfile.TemporaryDirectory(prefix='saki-annual-upload-') as directory:
        directory = Path(directory)
        key = directory / 'identity'
        key.touch(mode=0o600)
        shutil.copyfile('/mnt/c/itoshirin.pem', key)
        options = ['-i', str(key), *SSH_OPTIONS]

        def ssh(command, **kwargs):
            kwargs.setdefault('check', True)
            return subprocess.run(['ssh', *options, HOST, command], **kwargs)

        if action == 'status':
            ssh(shlex.join([
                'sudo', '-n', 'systemctl', 'show', UNIT, '-p', 'ActiveState',
                '-p', 'Result', '-p', 'ExecMainStatus',
            ]))
            ssh(shlex.join(['sudo', '-n', 'journalctl', '-u', UNIT, '-n', '50', '--no-pager']))
            return
        if action == 'report-log':
            # Read-only: the task service's annual report lines (counts, account numbers, error types).
            ssh("sudo -n journalctl -u sakiglobal-task.service --since '-2 days' --no-pager -o short-iso"
                " | grep -F '[Annual Report]' | tail -n 40", check=False)
            return
        if action != 'install':
            raise ValueError(action)

        ssh(
            'test "$(hostname)" = VM-0-10-ubuntu && test -d /var/www/sakiglobal && sudo -n true',
            timeout=20,
        )
        archive = directory / 'payload.tgz'
        with tarfile.open(archive, 'w:gz') as package:
            for name in ('manifest.json', 'files', 'install.py', 'probe.py'):
                package.add(PACKAGE / name, arcname=name)
        ssh(
            'umask 077; mkdir -p /home/ubuntu/saki-releases && mkdir ' + shlex.quote(REMOTE_DIR),
            timeout=20,
        )
        subprocess.run(
            ['scp', *options, str(archive), f'{HOST}:{REMOTE_DIR}/payload.tgz'],
            check=True,
            timeout=120,
        )
        expected = hashlib.sha256(archive.read_bytes()).hexdigest()
        ssh(
            shlex.join(['sha256sum', '--check', '--status']),
            input=f'{expected}  {REMOTE_DIR}/payload.tgz\n',
            text=True,
            timeout=30,
        )
        ssh(shlex.join(['tar', '-xzf', f'{REMOTE_DIR}/payload.tgz', '-C', REMOTE_DIR]), timeout=30)
        ssh(
            shlex.join(['sudo', '-n', 'systemctl', 'reset-failed', UNIT + '.service']),
            check=False,
            timeout=30,
        )
        ssh(
            shlex.join([
                'sudo', '-n', 'systemd-run', '--collect', '--unit=' + UNIT,
                '/usr/bin/python3', '-I', '-B', REMOTE_DIR + '/install.py',
            ]),
            timeout=30,
        )


if __name__ == '__main__':
    main(sys.argv[1])


