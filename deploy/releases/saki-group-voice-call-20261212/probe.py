"""Verify public guides and exercise installed group call endpoints with isolated data."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import urllib.request

for lang, marker in (
    ('zh-CN', '通话页顶部显示当前群的头像'),
    ('ja', '通話画面の上部にはグループのアイコン'),
    ('en', 'The top of the call screen shows the group avatar'),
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

    roster = {'name': 'Release QA', 'avatar': '/static/default_group.png', 'members': ['rin', 'mishu']}
    calls.get_groups_config_for_current_user = lambda: {'group_qa': roster}
    calls._current_uid = lambda: 1
    calls._character_info = lambda uid, member: {'name': member}
    calls._call_tts_capability = lambda uid, member: (True, '')
    app = Flask(__name__)
    app.testing = True
    app.register_blueprint(calls.calls_bp)

    model_calls = []
    def replies(group_id, data, *, call_active):
        assert group_id == 'group_qa' and call_active()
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
        body = {'text': 'Hello everyone', 'client_turn_id': 'release-qa-round'}
        with client.post(path + '/turn', json=body, headers=headers, buffered=False) as result:
            events = iter(result.response)
            assert json.loads(next(events))['turn']['role'] == 'user' and model_calls == []
            assert json.loads(next(events))['turn']['speaker_id'] == 'mishu' and model_calls == ['mishu']
            assert json.loads(next(events))['turn']['speaker_id'] == 'rin'
            assert not list(events)
        assert client.post(path + '/turn', json=body, headers=headers).status_code == 409
        assert client.post(path + '/end', headers=headers).json['call']['status'] == 'ended'
    template = Path('templates/call.html').read_text()
    assert 'fetchSpeech({turn_id:event.turn.id}' in template and '/static/default_group.png' in template
    assert 'group_id: currentId' in Path('templates/chat.html').read_text()
    print('PASS isolated production group call, avatar, streaming and hangup', flush=True)
