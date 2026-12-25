"""Exercise installed routes with synthetic data and disabled external connections."""
import os
import sys
import tempfile
import sqlite3
import secrets
from pathlib import Path

sys.path.insert(0, '/var/www/sakiglobal')
with tempfile.TemporaryDirectory(prefix='saki-mobile-release-', dir='/tmp') as tmp:
    os.environ.update(SAKI_DATA_ROOT=tmp, SAKI_LOCAL_TEST='true', KUNIGAMI_ENV='test',
                      FLASK_SECRET_KEY=secrets.token_hex(32), SAKI_ADMIN_USER_IDS='1')
    import dotenv
    dotenv.load_dotenv = lambda *a, **kw: False
    from core.runtime import DATA_ROOT, LOCAL_TEST
    assert LOCAL_TEST and DATA_ROOT == tmp
    from app import app
    from core import config, context, migration_gate
    context.init_users_db()
    assert Path(config.USERS_DB).is_relative_to(tmp)
    with sqlite3.connect(config.USERS_DB) as db:
        db.execute("INSERT INTO users (id,email,password_hash,display_name) VALUES (1,'admin@example.invalid','disabled','Synthetic')")
    app.testing = True
    client = app.test_client()
    url = '/api/admin/migration'
    headers = {'X-Requested-With':'XMLHttpRequest'}
    email = 'synthetic@example.test'

    def login(client):
        with client.session_transaction() as session:
            session.update(user_id=1, auth_version=1, logged_in=True, pending_ui_language='zh-CN')

    assert client.get(url).status_code == 401
    login(client)
    page = client.get('/admin/dashboard')
    assert page.status_code == 200 and b'id="migration-email"' in page.data
    if '--html' in sys.argv:
        import base64
        print('MOBILE_HTML', base64.b64encode(page.data).decode())
    body = dict(action='start', email=email, ownership=True)
    assert client.post(url, json=body).status_code == 403
    assert client.post(url, json=body, headers=headers).json['jobs'][0]['state']=='queued'
    assert client.post(url, json=body, headers=headers).status_code==409
    del client
    root = Path(tmp)
    job = migration_gate.claim(root)
    assert job['email'] == email
    with migration_gate.database(root) as db:
        migration_gate.save(db,job['id'],'conflict','Synthetic',fingerprint='stamp')
    client = app.test_client()
    login(client)
    task = client.get(url).json['jobs'][0]
    assert task['state']=='conflict' and 'fingerprint' not in task
    data = dict(action='replace', id=task['id'], revision=task['revision'])
    assert client.post(url,json=data,headers=headers).status_code==409
    data['email']=email
    assert client.post(url,json=data,headers=headers).status_code==200
    assert migration_gate.claim(root)['approval']=='stamp'
    with migration_gate.database(root) as db:
        migration_gate.save(db,job['id'],'done','Synthetic')
    assert client.get(url).json['jobs'][0]['state']=='done'
    print('ISOLATED_ADMIN_OK')
