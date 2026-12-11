"""Check installed STT routes on disposable users, then the public guide."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
from unittest.mock import patch

ROOT = Path.cwd()


def check_routes():
    import dotenv
    dotenv.load_dotenv = lambda *args, **kwargs: False
    sys.path.insert(0, str(ROOT))
    from core.runtime import DATA_ROOT
    assert Path(DATA_ROOT) == Path(os.environ['SAKI_DATA_ROOT'])
    from flask import Flask
    import app as site
    from blueprints import media, calls
    from services import voice_calls
    from requests import Response, Request
    from contextlib import ExitStack

    app = Flask(__name__)
    app.secret_key = 'synthetic-probe'
    app.add_url_rule('/settings', view_func=site.user_profile_settings, methods=['GET','POST'])
    app.register_blueprint(media.media_bp)
    app.register_blueprint(calls.calls_bp)
    client = app.test_client()
    uid = 91
    def login(user):
        with client.session_transaction() as session:
            session.clear()
            session['user_id'] = user
    login(uid)
    config = Path(DATA_ROOT)/'users'/str(uid)/'configs'
    config.mkdir(parents=True, exist_ok=True)
    (config/'characters.json').write_text(json.dumps({'test': {'name':'凛','remark':'凛君'}}))
    (config/'groups.json').write_text(json.dumps({'group': {'members':['test']}}))
    call_id = 'call_' + 'f'*32
    voice_calls.create_call(uid, call_id=call_id, char_id='test', initiator='user')
    voice_calls.accept_call(uid, call_id)
    expected = ['凛くん','凛','凛君']
    seen = []
    def upstream(url, **kwargs):
        response = Response()
        response.status_code = 200
        if url.endswith('/speech-to-text'):
            params = kwargs['data']
            assert params['keyterms'] == expected
            multipart = Request('POST',url,data=params,files=kwargs['files']).prepare().body
            assert multipart.count(b'name="keyterms"') == len(expected)
            seen.append(url)
            response._content = b'{"text":"original transcript"}'
        else:
            assert url.endswith('/single-use-token/realtime_scribe')
            response._content = b'{"token":"synthetic-token"}'
        return response
    headers = {'X-Requested-With':'XMLHttpRequest'}
    with ExitStack() as stack:
        stack.enter_context(patch.object(site,'get_credential_statuses',return_value={}))
        stack.enter_context(patch('requests.post', side_effect=upstream))
        stack.enter_context(patch.object(media.core.config,'ELEVENLABS_API_KEY','synthetic'))
        stack.enter_context(patch.object(media,'save_voice_message',return_value={'duration_ms':1200}))
        empty = {'enabled':False,'terms':[]}
        assert client.get('/settings').json['stt_vocabulary'] == empty
        for enabled in (True,False):
            value = {'enabled':enabled,'terms':['凛くん']}
            assert client.post('/settings',json={'stt_vocabulary':value}).status_code == 200
            assert client.get('/settings').json['stt_vocabulary'] == value
            scope = {'scope_type':'group','scope_id':'group'}
            for url in ('/api/voice-messages/realtime-token',f'/api/calls/{call_id}/stt-token'):
                r = client.post(url,headers=headers,json=scope)
                assert r.status_code == 200 and r.json['keyterms'] == (expected if enabled else []), (url,r.status_code)
            if enabled:
                for url in ('/api/voice-messages',f'/api/calls/{call_id}/transcribe'):
                    r = client.post(url,headers=headers,data={**scope,'duration_ms':'1200',
                        'file':(io.BytesIO(b'synthetic audio'),'voice.webm','audio/webm')})
                    assert r.status_code == 200 and r.json['transcript'] == 'original transcript',(url,r.status_code)
                login(92)
                assert client.get('/settings').json['stt_vocabulary'] == empty
                login(uid)
        assert len(seen) == 2
    print('PASS settings persistence, account isolation, four STT routes, repeated keyterms and disable')


def check_guides():
    for lang, marker in [('zh-CN','取消勾选'),('ja','登録内容を残したまま'),('en','one custom term per line')]:
        req = urllib.request.Request('https://hellosaki.com/guide?release=stt-vocabulary-20261211-'+lang,
                                     headers={'Accept-Language':lang})
        with urllib.request.urlopen(req,timeout=15) as response:
            html = response.read().decode()
        assert f'lang="{lang}"' in html[:200] and marker in html.split('id="voice"',1)[1].split('</section>',1)[0]
        print('PASS public guide',lang)

if __name__ == '__main__':
    if '--routes' in sys.argv:
        check_routes()
    else:
        with tempfile.TemporaryDirectory(prefix='saki-stt-probe-',dir='/tmp') as data:
            env = {'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','SAKI_LOCAL_TEST':'true','KUNIGAMI_ENV':'test',
                   'SAKI_DATA_ROOT':data,'FLASK_SECRET_KEY':'synthetic-probe-test-key-with-at-least-32-characters'}
            subprocess.run([sys.executable,'-B',__file__,'--routes'],env=env,check=True)
        if '--offline' not in sys.argv:
            check_guides()
