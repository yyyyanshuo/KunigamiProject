"""Check the installed chat page with an isolated data root and synthetic data only.

Runs on the production server as the service user, after the files are in place and the
web service has restarted. No real account, chat or configuration is read: the data root is
a fresh temporary folder under /tmp and the production .env is not loaded. It renders the
real chat page from the installed template, so a broken template fails here and triggers a
rollback.
"""
import os
import re
import secrets
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import dotenv

sys.path.insert(0, str(Path.cwd()))
dotenv.load_dotenv = lambda *args, **kwargs: False

with tempfile.TemporaryDirectory(prefix='saki-album-copy-probe-', dir='/tmp') as data:
    os.environ.update(
        SAKI_LOCAL_TEST='true',
        KUNIGAMI_ENV='test',
        SAKI_DATA_ROOT=data,
        FLASK_SECRET_KEY=secrets.token_urlsafe(48),
    )
    import flask  # noqa: E402
    import app as app_module  # noqa: E402
    import core.context  # noqa: E402
    from core.config import USERS_ROOT  # noqa: E402
    from blueprints import views  # noqa: E402

    assert USERS_ROOT.startswith(data), 'probe must not touch the real data root'
    core.context.init_users_db()
    with closing(sqlite3.connect(core.context.USERS_DB)) as conn:
        conn.execute(
            "INSERT INTO users (id, email, password_hash, display_name, created_at) "
            "VALUES (7, 'probe7@saki.invalid', 'synthetic', 'Probe', '2026-12-12T09:00:00')")
        conn.commit()

    with app_module.app.test_request_context('/chat/probe'):
        flask.session['user_id'] = 7
        html = views.chat_view('probe')

    assert '.action-btn.copied > img { display: none; }' in html
    assert ".action-btn.copied::after { content: '✓';" in html
    helper = re.search(r'function messageClipboardText\(text\) \{(.*?)\n  \}', html, re.S)
    assert helper and helper.group(1).strip() == 'return stripRubyTags(text);', helper and helper.group(1)
    assert 'KunigamiImageTags.findAll(plain).length < 2' not in html
    assert html.count('textToCopy = messageClipboardText(textToCopy);') == 6
    print('PASS chat page renders; multi-image copy keeps image tags; copy button shows a check mark')
