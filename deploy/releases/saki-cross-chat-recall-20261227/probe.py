"""Isolated production/local probe for saki-cross-chat-recall-20261227."""
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile

import dotenv

dotenv.load_dotenv = lambda *args, **kwargs: False
sys.path.insert(0, str(Path.cwd()))


with tempfile.TemporaryDirectory(prefix='saki-core-', dir='/tmp') as tmp:
    from cryptography.fernet import Fernet

    password = secrets.token_urlsafe(24)
    os.environ.update(
        SAKI_LOCAL_TEST='true',
        KUNIGAMI_ENV='test',
        SAKI_DATA_ROOT=tmp,
        CREDENTIAL_ENCRYPTION_KEYS=Fernet.generate_key().decode(),
        SAKI_TEST_PASSWORD=password,
        FLASK_SECRET_KEY=secrets.token_hex(32),
    )
    from core.runtime import DATA_ROOT, LOCAL_TEST

    assert LOCAL_TEST and Path(DATA_ROOT).resolve() == Path(tmp).resolve()


    from services import prompt_builder as pb
    from services.history_retrieval import HistoryQuery
    user = Path(tmp) / 'users/1'
    cfg = user / 'configs'
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / 'characters.json').write_text(json.dumps({'hero': {'name':'Hero'}}))
    (cfg / 'groups.json').write_text(json.dumps({
        'alpha': {'name':'Travel','members':['hero'],'language':'ja'},
        'beta': {'name':'City','members':['hero'],'language':'de'},
        'other': {'members':['someone']}}))
    for n, folder in enumerate(['characters/hero','groups/alpha','groups/beta']):
        path = user / folder
        path.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path / 'chat.db') as db:
            db.execute('CREATE TABLE messages (id INTEGER PRIMARY KEY, role, content, timestamp)')
            db.executemany('INSERT INTO messages VALUES (?,?,?,?)', [
                (i, 'hero' if n else 'user', 'Munich' if i == 15 else f'line{n}-{i}',
                 f'2026-12-01 12:{i:02d}:0{n}') for i in range(1,31)])
    groups, languages = pb._history_scope('hero', 1, 'alpha')
    assert set(groups) == {'alpha','beta'} and 'de' in languages
    for current in (None, 'alpha'):
        events = pb._history_events('hero',1,HistoryQuery((('munich',),)),groups,current,{15})
        text = pb.build_timeline_section(events)
        assert len(events) == 42 and text.count('Munich') == 2
        assert '【群聊 · City】【Hero】' in text
        assert ('Travel' in text) == (current is None)
        assert text.index('line2-5') < text.index('Munich') < text.index('line2-25')
    print('PROBE_OK direct group scope labels windows timeline')
