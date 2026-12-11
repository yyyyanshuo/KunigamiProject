"""Install, update or remove the release gate for the dev machine's deploy key.

Run on the user's Windows computer (WSL), from the repository root, with the usual admin
key and known_hosts (the same defaults as deploy/check-release.py):

    .venv/bin/python deploy/release-gate/install_gate.py            # install or update
    .venv/bin/python deploy/release-gate/install_gate.py --remove   # revoke the deploy key

Install sets up, as root on the server:
- the account `saki-release`: no password, home /var/lib/saki-release owned by root;
- /usr/local/sbin/saki-release (this folder's saki-release), its only allowed command;
- /etc/sudoers.d/saki-release: that command, and only it, may run as root (checked with visudo);
- one authorized key: saki-deploy.pub with `restrict,command="/usr/local/sbin/saki-release"`.
Then it tests the gate on the server (ping works; a shell command, .env and the data root are
refused) and writes the server's public host keys to known_hosts in this folder, so the dev
machine can check it is talking to the right server. Nothing else on the server changes.

--remove deletes the authorized key, the sudoers rule, the gate and the account. Uploaded
release packages and backups stay where they are.
"""
import argparse
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
HOST = 'ubuntu@43.160.218.82'
ADDRESS = '43.160.218.82'
PUBLIC_KEY = re.compile(r'ssh-ed25519 [A-Za-z0-9+/]+={0,2} [\w.@-]+')
REMOTE = r'''
import json, os, pwd, re, subprocess, sys, tempfile
from pathlib import Path

request = json.load(sys.stdin)
if subprocess.run(['hostname'], capture_output=True, text=True).stdout.strip() != 'VM-0-10-ubuntu':
    raise SystemExit('wrong host')
USER = 'saki-release'
HOME = Path('/var/lib/saki-release')
GATE = Path('/usr/local/sbin/saki-release')
SUDOERS = Path('/etc/sudoers.d/saki-release')
KEYS = HOME / '.ssh' / 'authorized_keys'


def exists():
    try:
        pwd.getpwnam(USER)
        return True
    except KeyError:
        return False


def write(path, text, mode):
    # The dot keeps a half-written sudoers rule out of sudo's #includedir until it is checked.
    with tempfile.NamedTemporaryFile('w', dir=path.parent, prefix='.saki-', suffix='.tmp', delete=False) as handle:
        handle.write(text)
        temp = Path(handle.name)
    os.chown(temp, 0, 0)
    temp.chmod(mode)
    return temp


def gate(command):
    return subprocess.run(['sudo', '-n', '-u', USER, 'env', 'SSH_ORIGINAL_COMMAND=' + command, str(GATE)],
                          input='', capture_output=True, text=True, cwd='/')


def remove():
    for path in (KEYS, SUDOERS, GATE):
        path.unlink(missing_ok=True)
    if exists():
        subprocess.run(['pkill', '-u', USER], check=False)
        subprocess.run(['userdel', USER], check=True)
    for path in (HOME / '.ssh', HOME):
        if path.is_dir():
            path.rmdir()


if request['action'] == 'remove':
    remove()
    print(json.dumps({'removed': True}))
    raise SystemExit

# sshd must let the account log in with a key from its home folder.
config = {}
for line in subprocess.run(['sshd', '-T'], capture_output=True, text=True, check=True).stdout.splitlines():
    key, _, value = line.partition(' ')
    config.setdefault(key, []).append(value)
problems = []
if config.get('pubkeyauthentication') != ['yes']:
    problems.append('PubkeyAuthentication is not yes')
if '.ssh/authorized_keys' not in ' '.join(config.get('authorizedkeysfile', [])).split():
    problems.append('AuthorizedKeysFile does not include .ssh/authorized_keys')
for key in ('allowusers', 'allowgroups'):
    if config.get(key):
        problems.append(f'sshd has {key}: the account {USER} would need to be added by hand')
for key in ('denyusers', 'denygroups'):
    if any(USER in value or '*' in value for value in config.get(key, [])):
        problems.append(f'sshd {key} covers {USER}')
if problems:
    raise SystemExit('STOP, nothing changed: ' + '; '.join(problems))

compile(request['gate'], str(GATE), 'exec')
if not exists():
    subprocess.run(['useradd', '--system', '--user-group', '--home-dir', str(HOME), '--no-create-home',
                    '--shell', '/bin/sh', '--comment', 'Saki dev machine release gate', USER], check=True)
subprocess.run(['usermod', '-p', '*', USER], check=True)
for path in (HOME, HOME / '.ssh'):
    path.mkdir(mode=0o755, exist_ok=True)
    os.chown(path, 0, 0)
    path.chmod(0o755)

write(GATE, request['gate'], 0o755).replace(GATE)
rule = write(SUDOERS, f'{USER} ALL=(root) NOPASSWD: {GATE} --root *\n', 0o440)
check = subprocess.run(['visudo', '-cf', str(rule)], capture_output=True, text=True)
if check.returncode:
    rule.unlink()
    raise SystemExit('sudoers rule rejected by visudo: ' + check.stdout + check.stderr)
rule.replace(SUDOERS)
if subprocess.run(['visudo', '-c'], capture_output=True).returncode:
    SUDOERS.unlink()
    raise SystemExit('sudo configuration check failed; the new rule was removed')
write(KEYS, f'restrict,command="{GATE}" {request["key"]}\n', 0o644).replace(KEYS)

tests = {}
ping = gate('ping')
tests['ping'] = ping.returncode == 0 and ping.stdout.strip() == 'VM-0-10-ubuntu'
for label, command in (('shell refused', 'cat /var/www/sakiglobal/.env'), ('sudo refused', 'sudo -n true')):
    result = gate(command)
    tests[label] = result.returncode == 2 and not result.stdout
for label, names in (('.env refused', ['.env']), ('data root refused', ['../../lib/sakiglobal/configs/users.db'])):
    result = subprocess.run(['sudo', '-n', '-u', USER, 'env', 'SSH_ORIGINAL_COMMAND=hashes', str(GATE)],
                            input=json.dumps(names), capture_output=True, text=True, cwd='/')
    tests[label] = result.returncode == 2 and not result.stdout
hashes = subprocess.run(['sudo', '-n', '-u', USER, 'env', 'SSH_ORIGINAL_COMMAND=hashes', str(GATE)],
                        input='["app.py"]', capture_output=True, text=True, cwd='/')
tests['code hashes'] = hashes.returncode == 0 and re.fullmatch(r'[0-9a-f]{64}', json.loads(hashes.stdout or '{}').get('app.py') or '') is not None
# DSA host keys are disabled in current OpenSSH; pin only the kinds sshd can offer.
host_keys = sorted(path.read_text().split()[:2] for path in Path('/etc/ssh').glob('ssh_host_*_key.pub')
                   if path.name != 'ssh_host_dsa_key.pub')
if not all(tests.values()):
    remove()
    tests['removed after failed test'] = True
print(json.dumps({'tests': tests, 'host_keys': host_keys}))
if not all(tests.values()):
    raise SystemExit(1)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--remove', action='store_true')
    parser.add_argument('--key', type=Path, default=Path('/mnt/c/itoshirin.pem'))
    parser.add_argument('--known-hosts', type=Path, default=Path('/mnt/c/Users/96980/.ssh/known_hosts'))
    args = parser.parse_args()

    public_key = (HERE / 'saki-deploy.pub').read_text().strip()
    if not PUBLIC_KEY.fullmatch(public_key):
        raise SystemExit('saki-deploy.pub is not a single ed25519 public key line')
    request = {'action': 'remove' if args.remove else 'install', 'key': public_key,
               'gate': (HERE / 'saki-release').read_text()}
    with tempfile.TemporaryDirectory(prefix='saki-gate-') as temp:
        private = Path(temp) / 'identity'
        private.touch(mode=0o600)
        shutil.copyfile(args.key.resolve(), private)
        result = subprocess.run(
            ['ssh', '-i', str(private), '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
             '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={args.known_hosts.resolve()}',
             '-o', 'ConnectTimeout=8', HOST,
             shlex.join(['sudo', '-n', '/usr/bin/python3', '-I', '-B', '-c', REMOTE])],
            input=json.dumps(request), text=True, capture_output=True, timeout=120,
        )
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)
    if result.returncode:
        print(result.stdout.strip())
        print(f'FAILED (exit {result.returncode}); see the message above', file=sys.stderr)
        return 1
    outcome = json.loads(result.stdout.strip().splitlines()[-1])
    if args.remove:
        print('PASS: deploy key revoked; gate, sudoers rule and account removed')
        return 0
    for label, ok in outcome['tests'].items():
        print(('PASS ' if ok else 'FAIL ') + label)
    lines = [f'{ADDRESS} {kind} {key}' for kind, key in outcome['host_keys']]
    (HERE / 'known_hosts').write_text('\n'.join(lines) + '\n')
    print(f'Wrote {len(lines)} server host key(s) to deploy/release-gate/known_hosts')
    print('PASS: release gate installed for saki-deploy.pub')
    return 0


if __name__ == '__main__':
    sys.exit(main())
