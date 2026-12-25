import sys, os, tempfile, io, secrets
from pathlib import Path
import dotenv
dotenv.load_dotenv = lambda *a, **kw: False
sys.path.insert(0, str(Path.cwd()))
def seed():
    import json
    import sqlite3
    from datetime import datetime
    from werkzeug.security import generate_password_hash
    from core.config import USERS_DB, USERS_ROOT
    from core.legal import record_current_legal_consents
    from blueprints.auth import init_user_workspace
    from app import app
    email = os.getenv('SAKI_TEST_EMAIL', 'test@saki.invalid')
    password = os.getenv('SAKI_TEST_PASSWORD', '')
    if not email.endswith('.invalid') or len(password) < 12:
        raise RuntimeError('Use a synthetic .invalid email and a password of at least 12 characters')
    with sqlite3.connect(USERS_DB) as conn:
        row = conn.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()
        if row:
            uid = row[0]
        else:
            uid = conn.execute('INSERT INTO users(email,password_hash,display_name,created_at) VALUES(?,?,?,?)',
                               (email, generate_password_hash(password), 'Saki 本地测试', datetime.now().isoformat())).lastrowid
            record_current_legal_consents(conn, uid)
    init_user_workspace(uid)
    cfg = Path(USERS_ROOT) / str(uid) / 'configs' / 'characters.json'
    chars = json.loads(cfg.read_text()) if cfg.exists() else {}
    if 'saki_demo' not in chars:
        client = app.test_client()
        result = client.post('/api/login', json={'username': email, 'password': password})
        if result.status_code != 200:
            raise RuntimeError('Existing password differs; initialization did not overwrite it')
        result = client.post('/api/characters/add', json={'id': 'saki_demo', 'name': '小咲（本地测试）'})
        if result.status_code != 200:
            raise RuntimeError('Could not create synthetic character')
        persona = Path(USERS_ROOT) / str(uid) / 'characters/saki_demo/prompts/1_base_persona.json'
        persona.write_text(json.dumps({'system_prompt': '原创合成测试角色小咲，喜欢散步和园艺。此角色只用于本地测试。'}, ensure_ascii=False))

with tempfile.TemporaryDirectory(prefix='saki-avatar-', dir='/tmp') as tmp:
    password = secrets.token_urlsafe(24)
    os.environ.update(SAKI_LOCAL_TEST='true', KUNIGAMI_ENV='test', SAKI_DATA_ROOT=tmp,
                      SAKI_TEST_PASSWORD=password, FLASK_SECRET_KEY=secrets.token_hex(32))
    from core.runtime import DATA_ROOT, LOCAL_TEST
    assert LOCAL_TEST and Path(DATA_ROOT).resolve()==Path(tmp).resolve()
    from app import app
    from PIL import Image
    seed()
    c=app.test_client()
    assert c.post('/api/login', json={'username':'test@saki.invalid','password':password}).status_code==200
    for url, name in [('/api/upload_user_avatar',''),('/api/upload_user_avatar','avatar'),('/api/saki_demo/upload_avatar','avatar')]:
        buf=io.BytesIO()
        Image.new('RGB',(13,17),'red').save(buf,'JPEG')
        buf.seek(0)
        resp=c.post(url,data={'file':(buf,name)})
        assert resp.status_code==200 and resp.json['status']=='success',resp.status_code
        link=resp.json['url']
        assert link.startswith('/local_uploads/')
        data=c.get(link).data
        assert Image.open(io.BytesIO(data)).size==(13,17)
        if url=='/api/upload_user_avatar':
            assert c.get('/user_avatar',follow_redirects=True).data==data
            assert c.post(url,data={'file':(io.BytesIO(b'bad'),'avatar')}).status_code==400
            assert c.get('/user_avatar',follow_redirects=True).data==data
        else:
            assert link in (Path(tmp)/'users/1/configs/characters.json').read_text()
    raw = io.BytesIO()
    Image.effect_noise((1200,1200),100).save(raw,'PNG')
    assert len(raw.getvalue()) > 500000
    for endpoint in ('/api/upload_user_avatar','/api/saki_demo/upload_avatar'):
        missing=c.post(endpoint,data={})
        assert missing.status_code==400 and missing.json['code']=='avatar_missing'
        invalid=c.post(endpoint,data={'file':(io.BytesIO(b'bad'),'avatar')})
        assert invalid.status_code==400 and invalid.json['code']=='avatar_invalid'
        mime='application/octet-stream'
        res=c.post(endpoint,data=raw.getvalue(),content_type=mime)
        assert res.status_code==200, res.status_code
        link=res.json['url']
        current=c.get(link).data
        assert Image.open(io.BytesIO(current)).size==(1200,1200)
        assert c.post(endpoint,data=b'bad',content_type=mime).status_code==400
        if endpoint=='/api/upload_user_avatar':
            assert c.get('/user_avatar',follow_redirects=True).data==current
        else:
            assert link in (Path(tmp)/'users/1/configs/characters.json').read_text()
        assert app.test_client().post(endpoint,data=b'bad',content_type=mime).status_code==401
    import re
    for path in ('/profile','/memory/saki_demo'):
        page=c.get(path)
        assert page.status_code==200, (path,page.status_code)
        html=page.get_data(as_text=True)
        src=re.search(r'<script[^>]+src="([^"]*avatar-upload\.js[^"]*)"',html)
        assert src and 'await sendAvatar(' in html,path
        assert b'avatar_missing' in c.get(src[1]).data
    print('AVATAR_FALLBACK_OK',len(raw.getvalue()))
