"""Isolated production/local probe for saki-route-url-models-20261225."""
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


def seed():
    from werkzeug.security import generate_password_hash
    from core.config import USERS_DB
    from core.legal import record_current_legal_consents
    from blueprints.auth import init_user_workspace

    email = 'route-probe@saki.invalid'
    password = os.environ['SAKI_TEST_PASSWORD']
    with sqlite3.connect(USERS_DB) as conn:
        row = conn.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()
        if row:
            uid = row[0]
        else:
            uid = conn.execute(
                'INSERT INTO users(email,password_hash,display_name,created_at) VALUES(?,?,?,?)',
                (email, generate_password_hash(password), 'Route URL Probe', datetime.now().isoformat()),
            ).lastrowid
            record_current_legal_consents(conn, uid)
    init_user_workspace(uid)
    return uid, email, password


with tempfile.TemporaryDirectory(prefix='saki-route-url-probe-', dir='/tmp') as tmp:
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

    from app import app
    from core.model_settings import config_path, resolve_endpoint_url, validate_base_url
    from services.migration_engine import valid_base_url

    # 1. URL resolver checks
    assert resolve_endpoint_url('openai_chat', 'https://api.deepseek.com', 'chat', model='deepseek-flash', route='deepseek') == 'https://api.deepseek.com/chat/completions'
    assert resolve_endpoint_url('openai_chat', 'https://api.deepseek.com', 'models', route='deepseek') == 'https://api.deepseek.com/models'
    assert resolve_endpoint_url('openai_chat', 'https://api.deepseek.com', 'image', model='x', route='deepseek') is None
    assert resolve_endpoint_url('openai_chat', 'https://example.com', 'chat', model='m', route='custom') == 'https://example.com/v1/chat/completions'
    assert resolve_endpoint_url('openai_chat', 'https://example.com', 'models', route='custom') == 'https://example.com/v1/models'
    assert resolve_endpoint_url('openai_chat', 'https://ark.cn-beijing.volces.com/api/v3', 'chat', model='m', route='custom') == 'https://ark.cn-beijing.volces.com/api/v3/chat/completions'
    assert resolve_endpoint_url('gemini', 'https://example.com', 'chat', model='gemini-2.5-flash', route='custom') == 'https://example.com/v1beta/models/gemini-2.5-flash:generateContent'
    assert resolve_endpoint_url('gemini', 'https://oa.api2d.net/v1', 'chat', model='gemini-2.5-flash', route='custom') == 'https://oa.api2d.net/v1/models/gemini-2.5-flash:generateContent'
    assert resolve_endpoint_url('openai_chat', 'https://api.perplexity.ai/chat/completions', 'chat', model='sonar', route='custom') == 'https://api.perplexity.ai/chat/completions'

    # 2. Validator checks
    for bad in ('https://@relay.example/v1', 'https://relay.example/v1\n'):
        try:
            validate_base_url(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f'validate_base_url should reject {bad!r}')
        assert valid_base_url(bad) is False
    assert validate_base_url('https://小忆.com/v1/') == 'https://小忆.com/v1'
    assert valid_base_url('https://小忆.com/v1/') is True

    # 3. Models API auth, CSRF, mock response, profile HTML, and legacy route preservation
    uid, email, pw = seed()
    client = app.test_client()
    assert client.post('/api/system_config/models', json={'route': 'custom'}).status_code == 401

    assert client.post('/api/login', json={'username': email, 'password': pw}).status_code == 200
    assert client.post('/api/system_config/models', json={'route': 'custom'}).status_code == 403

    resp = client.post(
        '/api/system_config/models',
        json={
            'route': 'custom',
            'protocol': 'openai_chat',
            'base_url': 'https://example.com',
            'api_key': 'synthetic-draft-key',
        },
        headers={
            'X-Requested-With': 'XMLHttpRequest',
            'Origin': 'http://localhost',
            'Referer': 'http://localhost/',
        },
    )
    assert resp.status_code == 200, (resp.status_code, resp.get_data(as_text=True))
    assert 'no-store' in resp.headers.get('Cache-Control', '')
    data = resp.get_json()
    assert data['mock'] is True
    assert data['endpoint'] == 'https://example.com/v1/models'
    assert isinstance(data['models'], list) and len(data['models']) >= 3

    profile = client.get('/profile')
    assert profile.status_code == 200, profile.status_code
    html = profile.get_data(as_text=True)
    assert 'id="custom-url-hint"' in html
    assert 'id="fetch-models-btn"' in html

    for route in ('gemini', 'custom', 'anthropic', 'openai', 'xai'):
        raw = {'active_route': route, 'routes': {route: {'models': {'chat': 'legacy-text', 'image': ''}}}}
        path = config_path(uid)
        text = json.dumps(raw)
        path.write_text(text)
        result = client.get('/api/system_config').get_json()
        assert result['active_route'] == route and result['routes'][route]['models']['chat'] == 'legacy-text'
        assert path.read_text() == text

    print('PROBE_OK url-resolver, validators, models-api, profile-ui, 5 legacy routes')
