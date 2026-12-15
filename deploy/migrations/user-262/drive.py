#!/usr/bin/env python3
"""Run this migration's server-side steps from the user's WSL machine.

    python3 deploy/migrations/user-262/drive.py inventory
    python3 deploy/migrations/user-262/drive.py stage
    python3 deploy/migrations/user-262/drive.py apply <batch> --confirm-downtime
    python3 deploy/migrations/user-262/drive.py verify <batch>
    python3 deploy/migrations/user-262/drive.py rollback <batch> --confirm-downtime
    python3 deploy/migrations/user-262/drive.py status <unit>

Uses the administrator key that stays on the user's computer, the same way as
deploy/releases/*/deploy_release.py. inventory is streamed over SSH stdin and
writes nothing. The other steps upload migrate.py (checked by SHA-256) and run
it as a detached systemd unit under the new site's service user, so a dropped
connection cannot stop it halfway; this script follows the unit's journal and
reports its exit status. status re-attaches to a unit after a disconnect.
"""
import hashlib
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
OLD_USER_ID = '262'
NEW_USER_ID = '19'  # found server-side by email in the inventory (INVENTORY_OK old=262 new=19)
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
REMOTE_DIR = '/home/ubuntu/saki-migrations/user-262'
BATCH = re.compile(rf'user-{OLD_USER_ID}-to-{NEW_USER_ID}-\d{{8}}-\d{{6}}')
UNIT = re.compile(r'saki-migrate-262-[a-z]+-\d{8}-\d{6}')
USAGE = __doc__.split('\n\n')[1]


def props(ssh, unit, *names):
    args = ['systemctl', 'show', unit, '--no-pager']
    for name in names:
        args += ['-p', name]
    text = ssh(shlex.join(args), capture_output=True, text=True, check=False, timeout=30).stdout
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def follow(ssh, unit):
    cursor, finished, state = None, False, {}
    while True:
        args = ['sudo', '-n', 'journalctl', '-u', unit, '-o', 'cat', '--no-pager', '-q', '--show-cursor']
        if cursor:
            args.append('--after-cursor=' + cursor)
        lines = ssh(shlex.join(args), capture_output=True, text=True, check=False, timeout=60).stdout.splitlines()
        if lines and lines[-1].startswith('-- cursor: '):
            cursor = lines.pop()[len('-- cursor: '):]
        for line in lines:
            print(line, flush=True)
        if finished:
            break
        state = props(ssh, unit, 'LoadState', 'ActiveState', 'SubState', 'Result', 'ExecMainStatus')
        if state.get('LoadState') == 'not-found':
            print(f'STOP: 服务器上没有任务 {unit}')
            return 1
        if (state.get('ActiveState'), state.get('SubState')) == ('active', 'exited') \
                or state.get('ActiveState') in ('failed', 'inactive'):
            finished = True  # one more read: the journal can lag behind the exit
            time.sleep(1)
            continue
        time.sleep(2)
    result, status = state.get('Result'), state.get('ExecMainStatus')
    print(f'== 服务器任务 {unit}：Result={result} ExecMainStatus={status} ==')
    return 0 if result == 'success' and status == '0' else 1


def main(argv):
    action = argv[0] if argv else ''
    valid = (
        (action in ('inventory', 'stage') and len(argv) == 1)
        or (action == 'verify' and len(argv) == 2 and BATCH.fullmatch(argv[1]))
        or (action in ('apply', 'rollback') and len(argv) == 3 and BATCH.fullmatch(argv[1])
            and argv[2] == '--confirm-downtime')
        or (action == 'status' and len(argv) == 2 and UNIT.fullmatch(argv[1]))
    )
    if not valid:
        raise SystemExit('usage:\n' + USAGE)
    # WSL kernels report "microsoft" in their release; Git Bash/MSYS cannot read /mnt/c paths.
    if 'microsoft' not in platform.uname().release.lower() or not Path(KEY).is_file():
        raise SystemExit(f'STOP: 需要在 WSL 中运行，并能读取 {KEY}（Windows 的 Git Bash/MSYS 不行）')
    with tempfile.TemporaryDirectory(prefix='saki-migration-') as directory:
        key = Path(directory) / 'identity'
        key.touch(mode=0o600)
        shutil.copyfile(KEY, key)
        options = ['-i', str(key), *SSH_OPTIONS, '-o', 'ControlMaster=auto',
                   '-o', f'ControlPath={directory}/cm', '-o', 'ControlPersist=120']

        def ssh(command, **kwargs):
            kwargs.setdefault('check', True)
            return subprocess.run(['ssh', *options, HOST, command], **kwargs)

        ssh('test "$(hostname)" = VM-0-10-ubuntu && test -d /var/www/kunigami && test -d /var/lib/sakiglobal',
            timeout=20)
        if action == 'inventory':
            result = ssh(f'{PYTHON} -I -B - {OLD_USER_ID}', input=(PACKAGE / 'inventory.py').read_bytes(),
                         check=False, timeout=900)
            return result.returncode
        if action == 'status':
            return follow(ssh, argv[1])

        script = (PACKAGE / 'migrate.py').read_bytes()
        digest = hashlib.sha256(script).hexdigest()
        remote = f'{REMOTE_DIR}/migrate-{digest[:16]}.py'
        ssh(f'umask 077 && mkdir -p {REMOTE_DIR} && cat > {remote}.part && mv {remote}.part {remote}',
            input=script, timeout=60)
        ssh(shlex.join(['sha256sum', '--check', '--status']), input=f'{digest}  {remote}\n', text=True, timeout=30)
        service = props(ssh, 'sakiglobal.service', 'User', 'Group')
        user, group = service.get('User') or 'root', service.get('Group') or ''
        if user == 'root':
            raise SystemExit('STOP: 新站服务以 root 运行，与盘点不符')
        unit = f'saki-migrate-262-{action}-{time.strftime("%Y%m%d-%H%M%S")}'
        ssh(shlex.join([
            'sudo', '-n', 'systemd-run', '--unit=' + unit, '--uid=' + user, *(['--gid=' + group] if group else []),
            '-p', 'RemainAfterExit=yes', '-p', 'WorkingDirectory=/',
            PYTHON, '-I', '-B', remote, action, OLD_USER_ID, NEW_USER_ID, *argv[1:2],
        ]), timeout=30)
        print(f'服务器任务 {unit} 已启动。若连接中断，它会继续运行；重新查看：\n'
              f'  python3 deploy/migrations/user-262/drive.py status {unit}', flush=True)
        try:
            return follow(ssh, unit)
        except (subprocess.SubprocessError, OSError) as exc:
            print(f'连接中断（{type(exc).__name__}）。任务仍在服务器上运行，请用上面的 status 命令重新查看，不要重复启动。')
            return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
