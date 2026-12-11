"""The dev machine's release gate (deploy/release-gate/saki-release) and its client (deploy/saki_release.py).

The gate is the only command the dev machine's deploy key may run on production, so these
tests pin down what it refuses: other commands, paths outside the release allowlist (.env,
the data root, venv, symlinks) and package entries other than the release files.
"""
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import pwd
import tarfile
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


gate = _load('saki_release_gate', REPO / 'deploy' / 'release-gate' / 'saki-release')
client = _load('saki_release_client', REPO / 'deploy' / 'saki_release.py')
sha = lambda data: hashlib.sha256(data).hexdigest()  # noqa: E731


@pytest.mark.parametrize('args', [
    ['ping'], ['hashes'], ['read'], ['report-log'],
    ['status', 'saki-annual-report-20261211'], ['install', 'saki-annual-report-20261211'],
    ['upload', 'saki-annual-report-20261211', 'a' * 64],
])
def test_gate_accepts_listed_commands(args):
    assert gate.parse(args)[0] == args[0]


@pytest.mark.parametrize('command', [
    '', 'bash', 'cat /var/www/sakiglobal/.env', 'sudo -n true', 'ping extra',
    'status ../../etc', 'status saki-Upper', 'install saki-x;id', 'install "saki-ab cd"',
    'upload saki-annual zz', 'upload saki-annual ' + 'A' * 64, 'hashes app.py',
])
def test_gate_refuses_anything_else(command):
    with pytest.raises((gate.Refused, ValueError)):
        gate.parse(gate.shlex.split(command))


@pytest.fixture
def www(tmp_path, monkeypatch):
    root = tmp_path.resolve() / 'www'
    (root / 'templates').mkdir(parents=True)
    (root / 'venv').mkdir()
    (root / 'app.py').write_bytes(b'print(1)\n')
    (root / 'templates' / 'a.html').write_bytes(b'<p>a</p>')
    (root / '.env').write_bytes(b'SECRET=1')
    (root / 'venv' / 'x.py').write_bytes(b'')
    (root / 'templates' / 'link.html').symlink_to(root / '.env')
    monkeypatch.setattr(gate, 'ROOT', root)
    return root


def _ask(function, names):
    return function(io.BytesIO(json.dumps(names).encode()))


def test_gate_reads_release_paths(www):
    assert _ask(gate.hashes, ['app.py', 'templates/a.html', 'static/new.js']) == {
        'app.py': sha(b'print(1)\n'), 'templates/a.html': sha(b'<p>a</p>'), 'static/new.js': None}
    assert json.loads(json.dumps(_ask(gate.read, ['app.py'])))['app.py'] == 'cHJpbnQoMSkK'


@pytest.mark.parametrize('name', [
    '.env', '../.env', '/etc/passwd', 'venv/x.py', 'templates/link.html', 'templates',
    'configs/users.db', '../../lib/sakiglobal/configs/users.db', 'templates/../.env', 'app.py/',
])
def test_gate_refuses_paths_outside_the_release_allowlist(www, name):
    for function in (gate.hashes, gate.read):
        with pytest.raises(gate.Refused):
            _ask(function, ['app.py', name])


def _tar(entries):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        for name, kind, data in entries:
            info = tarfile.TarInfo(name)
            if kind == 'dir':
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            elif kind == 'symlink':
                info.type, info.linkname = tarfile.SYMTYPE, data
                archive.addfile(info)
            elif kind == 'hardlink':
                info.type, info.linkname = tarfile.LNKTYPE, data
                archive.addfile(info)
            else:
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


GOOD = [
    ('manifest.json', 'file', b'{}'), ('install.py', 'file', b'print("install")'),
    ('probe.py', 'file', b'print("probe")'), ('files', 'dir', None), ('files/templates', 'dir', None),
    ('files/app.py', 'file', b'print(2)'), ('files/templates/a.html', 'file', b'<p>b</p>'),
]


@pytest.fixture
def releases(tmp_path, monkeypatch):
    folder = tmp_path.resolve() / 'releases'
    monkeypatch.setattr(gate, 'RELEASES', folder)
    monkeypatch.setattr(gate, 'OWNER', pwd.getpwuid(os.getuid()).pw_name)
    return folder


def test_gate_upload_stores_the_package_for_install(releases):
    data = _tar(GOOD)
    assert gate.upload('saki-test-1', sha(data), io.BytesIO(data)).startswith('uploaded saki-test-1')
    target = releases / 'saki-test-1'
    assert (target / 'files' / 'templates' / 'a.html').read_bytes() == b'<p>b</p>'
    assert (target / 'install.py').read_bytes() == b'print("install")'
    assert (target / 'payload.tgz').read_bytes() == data
    assert oct(target.stat().st_mode & 0o777) == '0o700' and oct((target / 'probe.py').stat().st_mode & 0o777) == '0o600'
    assert not list(releases.glob('.*'))
    with pytest.raises(gate.Refused, match='already uploaded'):
        gate.upload('saki-test-1', sha(data), io.BytesIO(data))
    with pytest.raises(gate.Refused, match='SHA-256 mismatch'):
        gate.upload('saki-test-2', 'b' * 64, io.BytesIO(data))
    assert not (releases / 'saki-test-2').exists()


@pytest.mark.parametrize('extra', [
    ('files/link.py', 'symlink', '/var/www/sakiglobal/.env'),
    ('files/hard.py', 'hardlink', 'files/app.py'),
    ('../escape.py', 'file', b''),
    ('/manifest2.json', 'file', b''),
    ('files/.env', 'file', b''),
    ('files/venv/x.py', 'file', b''),
    ('files/configs/users.db', 'file', b''),
    ('run.sh', 'file', b''),
    ('files/../install.py', 'file', b''),
])
def test_gate_upload_refuses_unexpected_entries(releases, extra):
    data = _tar(GOOD + [extra])
    with pytest.raises(gate.Refused, match='unexpected package entry'):
        gate.upload('saki-test-3', sha(data), io.BytesIO(data))
    assert not releases.exists() or not any(releases.iterdir())


def test_gate_upload_needs_the_installer_and_probe(releases):
    data = _tar([entry for entry in GOOD if entry[0] != 'probe.py'])
    with pytest.raises(gate.Refused, match='needs manifest.json'):
        gate.upload('saki-test-4', sha(data), io.BytesIO(data))


BASE_APP = b'import os\nprint(1)\n'
BASE_LOG = b'# Changelog\n\n- old\n'


@pytest.fixture
def package(tmp_path, monkeypatch):
    folder = tmp_path / 'saki-test-20261211'
    (folder / 'files').mkdir(parents=True)
    manifest = {
        'app.py': {'before': sha(BASE_APP), 'after': sha(b'new app')},
        'CHANGELOG.md': {'before': sha(BASE_LOG), 'after': sha(b'new log')},
        'static/new.js': {'before': None, 'after': sha(b'new js')},
    }
    (folder / 'manifest.json').write_text(json.dumps(manifest))
    monkeypatch.setattr(client, 'git', lambda *args: {'app.py': BASE_APP, 'CHANGELOG.md': BASE_LOG}[args[1].split(':', 1)[1]])
    return client.Package(folder)


def _baseline(package, server):
    lines = []
    code = client.baseline(package, 'b' * 40, read=lambda names: {name: server.get(name) for name in names}, show=lines.append)
    return code, json.loads(package.manifest_path.read_text()), '\n'.join(lines)


def test_client_baseline_accepts_the_predicted_server(package):
    code, manifest, _ = _baseline(package, {'app.py': BASE_APP, 'CHANGELOG.md': BASE_LOG})
    assert code == 0 and manifest['app.py']['before'] == sha(BASE_APP)


def test_client_baseline_records_line_endings_and_changelog_wording(package):
    crlf, log = BASE_APP.replace(b'\n', b'\r\n'), BASE_LOG + b'- edited on the server\n'
    code, manifest, output = _baseline(package, {'app.py': crlf, 'CHANGELOG.md': log})
    assert code == 0 and 'endings   app.py' in output and 'wording   CHANGELOG.md' in output
    assert manifest['app.py']['before'] == sha(crlf) and manifest['CHANGELOG.md']['before'] == sha(log)


@pytest.mark.parametrize('server, reason', [
    ({'app.py': BASE_APP + b'hotfix()\n', 'CHANGELOG.md': BASE_LOG}, 'beyond line endings'),
    ({'app.py': BASE_APP, 'CHANGELOG.md': BASE_LOG, 'static/new.js': b'old'}, 'already on the server'),
    ({'CHANGELOG.md': BASE_LOG}, 'missing on the server'),
])
def test_client_baseline_stops_without_changing_the_manifest(package, server, reason):
    before = package.manifest_path.read_bytes()
    code, _, output = _baseline(package, server)
    assert code == 1 and 'STOP' in output and reason in output
    assert package.manifest_path.read_bytes() == before


@pytest.mark.parametrize('status, branches, problem', [
    (b' M deploy/releases/x/manifest.json\n', b'  origin/x\n', 'uncommitted'),
    (b'', b'', 'not on GitHub'),
    (b'', b'  origin/release-gate\n', None),
])
def test_client_installs_only_a_pushed_commit(monkeypatch, status, branches, problem):
    monkeypatch.setattr(client, 'git', lambda *args: status if args[0] == 'status' else branches)
    result = client.committed_and_pushed(SimpleNamespace(path=REPO / 'deploy' / 'releases' / 'x'))
    assert result is None if problem is None else problem in result


def test_client_package_is_accepted_by_the_gate(package, releases):
    for name, data in (('files/app.py', b'new app'), ('files/CHANGELOG.md', b'new log'), ('files/static/new.js', b'new js'),
                       ('install.py', b'print("install")'), ('probe.py', b'print("probe")')):
        (package.path / name).parent.mkdir(parents=True, exist_ok=True)
        (package.path / name).write_bytes(data)
    package.check_payload()
    data = package.archive()
    gate.upload(package.batch, sha(data), io.BytesIO(data))
    stored = releases / package.batch
    assert json.loads((stored / 'manifest.json').read_text()) == package.manifest
    assert (stored / 'files' / 'static' / 'new.js').read_bytes() == b'new js'
