"""Check the installed 2026 annual report with an isolated data root and synthetic data only.

Runs on the production server as the service user, after the files are in place and the
services have restarted. No real account, chat or configuration is read: the data root is
a fresh temporary folder under /tmp and the production .env is not loaded.
"""
import os
import secrets
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import dotenv

sys.path.insert(0, str(Path.cwd()))
dotenv.load_dotenv = lambda *args, **kwargs: False

import jieba  # noqa: E402  keyword page, Chinese
import janome.tokenizer  # noqa: E402,F401  keyword page, Japanese

print('PASS keyword libraries: jieba', jieba.__version__, '+ janome')

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
ROWS = [
    ('user', '比赛加油', '2026-04-20 15:00:00'),
    ('assistant', '一起加油', '2026-04-20 15:00:05'),
    ('user', '比赛赢了', '2026-05-02 20:00:00'),
    ('assistant', '恭喜', '2026-05-02 20:00:04'),
    ('user', '下次比赛也要赢', '2026-06-08 21:00:00'),
    ('user', '晚安', '2026-06-08 23:30:00'),
    ('user', '晚安', '2026-07-01 23:30:00'),
    ('user', '晚安', '2026-08-01 23:30:00'),
    ('assistant', '晚安', '2026-08-01 23:30:03'),
]

with tempfile.TemporaryDirectory(prefix='saki-annual-probe-', dir='/tmp') as data:
    os.environ.update(
        SAKI_LOCAL_TEST='true',
        KUNIGAMI_ENV='test',
        SAKI_DATA_ROOT=data,
        FLASK_SECRET_KEY=secrets.token_urlsafe(48),
        ANNUAL_REPORT_YEAR='2026',
        ANNUAL_REPORT_PREVIEW_USERS='7',
        ANNUAL_REPORT_ENTRY_START='2026-01-01T00:00:00+08:00',
        ANNUAL_REPORT_ENTRY_END='2099-01-01T00:00:00+08:00',
    )
    import flask  # noqa: E402
    import app as app_module  # noqa: E402
    import core.context  # noqa: E402
    from core.config import USERS_ROOT  # noqa: E402
    from blueprints import annual_report as pages  # noqa: E402
    from services import annual_report  # noqa: E402

    assert USERS_ROOT.startswith(data), 'probe must not touch the real data root'
    core.context.init_users_db()
    with closing(sqlite3.connect(core.context.USERS_DB)) as conn:
        conn.executemany(
            "INSERT INTO users (id, email, password_hash, display_name, created_at) "
            "VALUES (?, ?, 'synthetic', ?, '2026-03-01T09:00:00')",
            [(7, 'probe7@saki.invalid', 'Probe'), (8, 'probe8@saki.invalid', 'Waits')],
        )
        conn.commit()
    home = Path(USERS_ROOT) / '7'
    (home / 'configs').mkdir(parents=True)
    (home / 'configs/user_settings.json').write_text(
        '{"timezone": "Asia/Shanghai", "current_user_name": "测试用户"}', encoding='utf-8')
    (home / 'configs/characters.json').write_text(
        '{"a": {"name": "Probe A", "avatar": "/static/default_avatar.png"}}', encoding='utf-8')
    (home / 'characters/a').mkdir(parents=True)
    with closing(sqlite3.connect(home / 'characters/a/chat.db')) as conn:
        conn.execute('CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, '
                     'content TEXT NOT NULL, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)')
        conn.executemany('INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)', ROWS)
        conn.commit()

    # Start-up preview: only the preview account, complete with keywords.
    assert not annual_report.entry_ready(7)
    summary = annual_report.run_preview_refresh(now=NOW)
    assert summary == {'refreshed': 1, 'skipped': 0, 'failed': 0}, summary
    report = annual_report.load_report(7, 2026)
    assert report['meta']['keywords_ready'] is True
    assert report['overview']['messages'] == len(ROWS), report['overview']
    assert '比赛' in {item['word'] for item in report['words']['keywords']}
    assert annual_report.entry_ready(7) and not annual_report.entry_ready(8)
    assert not (Path(USERS_ROOT) / '8' / 'annual_report').exists()
    print('PASS start-up preview computes only the preview account, with keywords')

    app = app_module.app
    with app.test_request_context('/guide'):
        flask.session['user_id'] = 7
        entry = pages.annual_report_entry()['annual_report_entry']
        assert entry and entry['url'] == '/annual-report', entry
    with app.test_request_context('/guide'):
        flask.session['user_id'] = 8
        assert pages.annual_report_entry()['annual_report_entry'] is None
    print('PASS floating entry appears only once the report is ready')

    with app.test_request_context('/annual-report'):
        flask.session['user_id'] = 7
        html = pages.annual_report_page()
    for script in ('annual-report-art.js', 'annual-report-export.js', 'annual-report.js'):
        assert '/static/' + script in html, script
    with app.test_request_context('/api/annual-report'), patch.object(pages, 'get_current_user_id', return_value=7):
        payload = pages.annual_report_data().get_json()
    assert payload['report']['overview']['messages'] == len(ROWS)
    print('PASS report page and API serve the computed report')
