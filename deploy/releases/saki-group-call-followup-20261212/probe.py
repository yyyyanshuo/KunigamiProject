"""Verify public guides and exercise installed group call endpoints with isolated data."""
import json
import os
import sqlite3
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import urllib.request

for lang, marker in (
    ('zh-CN', '接通后角色会先开口'),
    ('ja', '接続するとキャラクターが先に話します'),
    ('en', 'The characters speak first when the call connects'),
):
    request = urllib.request.Request(
        'https://hellosaki.com/guide?release=group-voice-call-20261212-' + lang,
        headers={'Accept-Language': lang},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        html = response.read().decode()
    assert f'lang="{lang}"' in html[:200]
    assert marker in html.split('id="calls"', 1)[1].split('</section>', 1)[0]
    print('PASS guide', lang, flush=True)

sys.path.insert(0, str(Path.cwd()))
import dotenv
dotenv.load_dotenv = lambda *args, **kwargs: False

with TemporaryDirectory(dir='/tmp', prefix='saki-group-release-') as data:
    os.environ.update(SAKI_LOCAL_TEST='true', SAKI_DATA_ROOT=data, KUNIGAMI_ENV='test', FLASK_SECRET_KEY='isolated-group-call-release-test-key')
    from flask import Flask, jsonify
    from blueprints import calls, group

    group_db = Path(data) / 'group.db'
    with sqlite3.connect(group_db) as db:
        db.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, role TEXT, content TEXT, timestamp TEXT)")
    calls.ensure_group_chat_storage = lambda *a, **kw: (data, str(group_db))
    roster = {'name': 'Release QA', 'avatar': '/static/default_group.png', 'members': ['rin', 'mishu']}
    calls.get_groups_config_for_current_user = lambda: {'group_qa': roster}
    calls._current_uid = lambda: 1
    calls._character_info = lambda uid, member: {'name': member}
    calls._call_tts_capability = lambda uid, member: (True, '')
    app = Flask(__name__)
    app.testing = True
    app.register_blueprint(calls.calls_bp)

    model_calls = []
    def replies(group_id, data, *, call_active, call_id, call_history):
        assert group_id == 'group_qa' and call_active()
        assert call_id.startswith('call_')
        for member in ('mishu', 'rin'):
            model_calls.append(member)
            yield {'char_id': member, 'content': f'Hello from {member}'}
        return jsonify(replies=[])

    group.generate_group_replies = replies
    headers = {'X-Requested-With': 'XMLHttpRequest'}
    with app.test_client() as client:
        created = client.post('/api/calls', json={'group_id': 'group_qa'}, headers=headers)
        assert created.status_code == 201
        call = created.json['call']
        assert call['status'] == 'active'
        path = '/api/calls/' + call['call_id']
        details = client.get(path).json['call']
        assert details['character']['avatar'] == roster['avatar']
        roster['avatar'] = '/static/test-team-avatar.png'
        assert client.get(path).json['call']['character']['avatar'] == roster['avatar']
        with client.post(path + '/opening', headers=headers, buffered=False) as response:
            events = [json.loads(line) for line in response.response]
            assert events[0] == {'started': True}
            assert [event['turn']['speaker_id'] for event in events[1:]] == ['mishu', 'rin']
        assert client.post(path + '/opening', headers=headers).status_code == 204
        model_calls.clear()
        body = {'text': 'Hello everyone', 'client_turn_id': 'release-qa-round'}
        with client.post(path + '/turn', json=body, headers=headers, buffered=False) as result:
            events = iter(result.response)
            assert json.loads(next(events))['turn']['role'] == 'user' and model_calls == []
            assert json.loads(next(events))['turn']['speaker_id'] == 'mishu' and model_calls == ['mishu']
            assert json.loads(next(events))['turn']['speaker_id'] == 'rin'
            assert not list(events)
        assert client.post(path + '/turn', json=body, headers=headers).status_code == 409
        assert client.post(path + '/end', headers=headers).json['call']['status'] == 'ended'
        with sqlite3.connect(group_db) as db:
            assert db.execute("SELECT content FROM messages").fetchall() == [
                (calls.build_voice_call_tag(call['call_id']),)
            ]
    template = Path('templates/call.html').read_text()
    assert 'fetchSpeech({turn_id:event.turn.id}' in template and '/static/default_group.png' in template
    assert '{group_id: call.group_id}' in template and "'opening'" in template
    assert 'voice-call-card' in Path('templates/chat.html').read_text()
    print('PASS isolated opening, single call card, streamed replies and translation scope', flush=True)
