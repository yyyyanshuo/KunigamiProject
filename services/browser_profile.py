"""Per-character encrypted browser data. Caller serializes access with slot_lock."""
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, MultiFernet
from core.credentials import _parse_keys
from core.web_agent import read_json, validate_url

MAX_BYTES = 8 * 1024 * 1024


def current_job(root, uid, char_id):
    for filename in ('active.json', 'pending.json'):
        job = read_json(root / filename)
        if (job.get('task') == 'browse' and job.get('user_id') == uid
                and job.get('char_id') == char_id):
            return job
    return None


def _visit(data):
    try:
        url = urlsplit(validate_url(data.get('url')))
    except ValueError:
        return None
    # Keep navigation history independent of session tokens and redirect parameters.
    if re.search(r'/(?:oauth|callback|reset|magic-link|verify)(?:/|$)', url.path, re.I):
        return None
    clean = url._replace(query='', fragment='').geturl()
    return dict(url=clean, title=str(data.get('title') or url.hostname)[:140],
                visited=int(time.time()))


class BrowserProfile:
    def __init__(self, directory, uid, char_id):
        self.directory = Path(directory)
        self.owner = [uid, char_id]

    def _path(self, kind):
        return self.directory / ('.web-' + kind + '.enc')

    def _cipher(self):
        return MultiFernet([Fernet(key) for key in _parse_keys()])

    def _read(self, kind, default):
        cipher = self._cipher()
        path = self._path(kind)
        if not path.exists():
            return default
        payload = json.loads(cipher.decrypt(path.read_bytes()))
        if payload['owner'] != self.owner or payload['kind'] != kind:
            raise ValueError('wrong_browser_profile')
        return payload['value']

    def _write(self, kind, value):
        raw = json.dumps(dict(owner=self.owner, kind=kind, value=value),
                         ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
        if len(raw) > MAX_BYTES:
            raise ValueError('profile_too_large')
        encrypted = self._cipher().encrypt(raw)
        path = self._path(kind)
        tmp = path.with_suffix('.'+secrets.token_hex(10))
        try:
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
                f.write(encrypted)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    def load(self):
        return self._read('state', None)

    def history(self):
        return self._read('history', [])

    def save(self, data):
        state = data.get('state')
        if state is not None:
            if not isinstance(state, dict) or not all(isinstance(state.get(k), list) for k in ('cookies','origins')):
                raise ValueError('invalid_profile')
            self._write('state', state)
        visit = _visit(data)
        if visit:
            items = [row for row in self.history() if row['url'] != visit['url']]
            self._write('history', [visit]+items[:29])

    def clear(self):
        for kind in ('state','history'):
            self._path(kind).unlink(missing_ok=True)
