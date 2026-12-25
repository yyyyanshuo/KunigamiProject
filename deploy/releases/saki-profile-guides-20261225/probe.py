import os
import secrets
import sqlite3
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import dotenv
dotenv.load_dotenv = lambda *args, **kwargs: False
sys.path.insert(0, str(Path.cwd()))

with tempfile.TemporaryDirectory(prefix='saki-profile-guides-', dir='/tmp') as tmp:
    from cryptography.fernet import Fernet
    password = secrets.token_urlsafe(24)
    os.environ.update(
        SAKI_LOCAL_TEST='true', KUNIGAMI_ENV='test', SAKI_DATA_ROOT=tmp,
        CREDENTIAL_ENCRYPTION_KEYS=Fernet.generate_key().decode(),
        SAKI_TEST_PASSWORD=password, FLASK_SECRET_KEY=secrets.token_hex(32),
    )
    from core.runtime import DATA_ROOT, LOCAL_TEST
    assert LOCAL_TEST and Path(DATA_ROOT).resolve() == Path(tmp).resolve()
    from app import app
    from core.config import USERS_DB
    from core.legal import record_current_legal_consents
    from core.session_security import get_auth_version
    from blueprints.auth import init_user_workspace
    from werkzeug.security import generate_password_hash

    with sqlite3.connect(USERS_DB) as conn:
        uid = conn.execute(
            'INSERT INTO users(email,password_hash,display_name,created_at) VALUES(?,?,?,?)',
            ('profile-guides@saki.invalid', generate_password_hash(password),
             'Profile guide synthetic user', datetime.now().isoformat()),
        ).lastrowid
        admin_id = conn.execute(
            'INSERT INTO users(email,password_hash,display_name,created_at) VALUES(?,?,?,?)',
            ('profile-guides-admin@saki.invalid', generate_password_hash(password),
             'Profile guide synthetic admin', datetime.now().isoformat()),
        ).lastrowid
        record_current_legal_consents(conn, uid)
    os.environ['SAKI_ADMIN_USER_IDS'] = str(admin_id)
    init_user_workspace(uid)
    client = app.test_client()
    response = client.post('/api/login', json={
        'username': 'profile-guides@saki.invalid', 'password': password,
    })
    assert response.status_code == 200, response.status_code

    response = client.get('/profile')
    assert response.status_code == 200, response.status_code
    html = response.get_data(as_text=True)
    block = html.split('<div class="section-container profile-guides">', 1)[1].split('</div>', 1)[0]
    assert block.count('class="guide-entry"') == 2
    assert 'href="/onboarding"' in block and 'href="/guide"' in block
    assert 'guide-entry-tip' not in block
    assert client.get('/guide').status_code == 200
    assert client.get('/onboarding').status_code == 200

    with client.session_transaction() as session:
        session['impersonator_user_id'] = admin_id
        session['impersonator_auth_version'] = get_auth_version(admin_id)
        session['impersonated_user_id'] = uid
        session['impersonation_expires_at'] = int(time.time()) + 300
    response = client.get('/profile')
    assert response.status_code == 200, response.status_code
    html = response.get_data(as_text=True)
    block = html.split('<div class="section-container profile-guides">', 1)[1].split('</div>', 1)[0]
    assert block.count('class="guide-entry"') == 1
    assert 'href="/onboarding"' not in block and 'href="/guide"' in block
    print('PROFILE_GUIDES_OK normal and impersonated entries, routes, isolated synthetic account')
