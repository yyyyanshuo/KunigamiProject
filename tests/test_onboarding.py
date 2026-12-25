"""Exercise the real endpoints using check_core.py's disposable offline environment."""
import json
import sqlite3
from pathlib import Path

import pytest

from core import config, onboarding_store as store


HEADERS = {'X-Requested-With':'XMLHttpRequest'}


@pytest.fixture
def client(accounts_client, tmp_path, monkeypatch):
    import core.user_resources
    import core.model_settings
    import core.credentials
    import core.utils
    import core.legal
    import services.prompt_builder
    from cryptography.fernet import Fernet
    from core.credentials import CredentialStore
    for module in (core.user_resources, core.utils, services.prompt_builder):
        monkeypatch.setattr(module, 'USERS_ROOT', config.USERS_ROOT, raising=False)
    for module in (core.utils, core.legal):
        monkeypatch.setattr(module, 'USERS_DB', config.USERS_DB, raising=False)
    monkeypatch.setattr(core.model_settings, 'DATA_ROOT', tmp_path)
    monkeypatch.setattr(core.credentials, 'default_store',
                        CredentialStore(config.USERS_ROOT, Fernet.generate_key().decode()))
    return accounts_client


def post(c, action, **data):
    return c.post('/api/onboarding/'+action, json=data, headers=HEADERS)


def create(c):
    result=c.post('/api/admin/users',json={'email':'new@saki.invalid','display_name':'Mika'},headers=HEADERS).json
    assert c.post('/api/login',json={'username':result['email'],'password':result['initial_password']}).status_code==200
    return result


def test_legacy_no_automatic_enrolment(client):
    assert b'onboarding/guide.js' not in client.get('/').data
    assert not post(client,'welcome').json['changed']
    assert store.read(1)['status']=='existing_user'
    assert client.post('/api/onboarding/start',json={}).status_code==403
    assert post(client,'start').json['changed']
    assert store.read(1)['password_changed_at']
    assert post(client,'skip').json['changed']
    assert not post(client,'welcome').json['changed']
    assert b'onboarding/guide.js' not in client.get('/').data
    assert post(client,'restart').json['changed']
    with client.session_transaction() as sess:
        sess['impersonator_user_id']=1
        sess['impersonated_user_id']=1
        sess['impersonation_expires_at']=9999999999
        sess['impersonator_auth_version']=1
    assert client.get('/api/onboarding/status').status_code==403


def test_explicit_admin_offer_only_once(client):
    from core.user_workspace import initialize_user_workspace
    initialize_user_workspace(config.USERS_ROOT,2)
    url='/api/admin/onboarding'
    data={'user_id':2,'unissued':True}
    assert client.post(url,json=data).status_code==403
    assert client.post(url,json=data,headers=HEADERS).json['changed']
    assert client.post(url,json=data,headers=HEADERS).status_code==409
    assert store.read(2)['status']=='pending'


def test_new_user_welcome_and_password(client):
    user=create(client)
    uid=user['user_id']
    assert store.read(uid)['status']=='pending'
    assert post(client,'welcome').json['changed']
    assert not post(client,'welcome').json['changed']
    assert post(client,'start').json['changed']
    assert not post(client,'welcome').json['changed']
    assert not store.read(uid)['password_changed_at']
    assert client.post('/api/user/change_password',json={'current_password':user['initial_password'],
        'new_password':'different-synthetic-password'},headers=HEADERS).json['requires_login']
    assert store.read(uid)['password_changed_at']
    assert store.read(uid)['status']=='active'
    with sqlite3.connect(config.USERS_DB) as db:
        db.execute('DELETE FROM users WHERE id=?',(uid,))
    assert store.read(uid)['status']=='existing_user'


def test_real_progress_and_target_isolation(client):
    from core.legal import record_current_legal_consents
    from core.credentials import set_user_credential
    from services.onboarding import after_reply
    user=create(client)
    uid=user['user_id']
    root=Path(config.USERS_ROOT)/str(uid)
    def state():
        r=client.get('/api/onboarding/status')
        assert r.status_code==200
        assert b'synthetic-private' not in r.data
        return r.json
    assert post(client,'start').json['changed']
    assert not state()['steps']['model']
    assert post(client,'target',id='../other').status_code==404
    assert post(client,'target',id='missing').status_code==404
    with sqlite3.connect(config.USERS_DB) as db:
        store.password_changed(db,uid)
        record_current_legal_consents(db,uid)
    set_user_credential(uid,'gemini','synthetic-private-1')
    assert not state()['steps']['model']
    set_user_credential(uid,'deepseek','synthetic-private-2')
    (root/'configs/global_user_persona.md').write_text('姓名：\n职业：')
    assert not state()['persona']
    (root/'configs/global_user_persona.md').write_text('synthetic-private')
    catalog=root/'configs/characters.json'
    catalog.write_text(json.dumps({'a':{'name':'A'},'b':{'name':'B'}}))
    for cid in ('a','b'):
        p=root/'characters'/cid/'prompts'
        p.mkdir(parents=True)
        (p/'1_base_persona.json').write_text(json.dumps({'system_prompt':'synthetic-private'}))
    assert not state()['target']
    assert post(client,'target',id='b').json['changed']
    graph=p/'2_relationship.json'
    graph.write_text(json.dumps({'a':{'role':'friend'},str(uid):{'score':3}}))
    assert not state()['steps']['relationship']
    graph.write_text(json.dumps({str(uid):{'role':'friend','description':'synthetic-private'}}))
    assert state()['ready']
    after_reply(uid,'a','reply')
    after_reply(uid,'b','')
    assert state()['status']=='active'
    after_reply(uid,'b','reply')
    assert state()['status']=='completed'
    assert not post(client,'target',id='a').json['changed']
    assert not post(client,'welcome').json['changed']
    assert post(client,'restart').json['changed']
    catalog.write_text('{"a":{"name":"A"}}')
    assert not state()['target']

