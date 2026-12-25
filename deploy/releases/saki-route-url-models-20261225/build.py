"""Build release manifest and payload for saki-route-url-models-20261225."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = Path(__file__).resolve().parent
PREV_CHANGELOG = ROOT / 'deploy/releases/saki-profile-guides-20261225/files/CHANGELOG.md'

NAMES = [
    'core/model_settings.py',
    'services/migration_engine.py',
    'services/model_provider.py',
    'services/ai_client.py',
    'blueprints/forum.py',
    'app.py',
    'templates/model_settings.html',
    'static/model-settings.js',
    'static/model-settings.css',
    'static/locales/ui.json',
    'templates/guide/zh-CN.html',
    'templates/guide/en.html',
    'templates/guide/ja.html',
    'CHANGELOG.md',
    'docs/changes/CHG-20261225-010-route-base-url-and-model-list.md',
]


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def baseline_bytes(name):
    if name == 'docs/changes/CHG-20261225-010-route-base-url-and-model-list.md':
        return None
    if name == 'CHANGELOG.md':
        return PREV_CHANGELOG.read_bytes()
    return subprocess.check_output(['git', 'show', f'HEAD:{name}'], cwd=ROOT)


files_dir = PACKAGE / 'files'
if files_dir.exists():
    shutil.rmtree(files_dir)
manifest = {}
for name in NAMES:
    source = ROOT / name
    assert source.is_file(), f'Missing source file: {name}'
    data = source.read_bytes()
    target = files_dir / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    prior = baseline_bytes(name)
    manifest[name] = {
        'before': sha256_bytes(prior) if prior is not None else None,
        'after': sha256_bytes(data),
    }

(PACKAGE / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
print(json.dumps(manifest, indent=2))
