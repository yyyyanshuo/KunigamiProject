from pathlib import Path
import hashlib
import json
import shutil

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = Path(__file__).resolve().parent
PREVIOUS = json.loads((ROOT / 'deploy/releases/saki-avatar-fallback-20261225/manifest.json').read_text())
NAMES = [
    'templates/profile.html',
    'templates/guide/zh-CN.html',
    'templates/guide/ja.html',
    'templates/guide/en.html',
    'CHANGELOG.md',
    'docs/changes/CHG-20261225-009-profile-guides.md',
]
manifest = {}
for name in NAMES:
    source = ROOT / name
    data = source.read_bytes()
    target = PACKAGE / 'files' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    before = PREVIOUS.get(name, {}).get('after')
    assert name.startswith('docs/changes/') or before, name
    manifest[name] = {
        'before': before,
        'after': hashlib.sha256(data).hexdigest(),
    }
(PACKAGE / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(json.dumps(manifest, indent=2))
