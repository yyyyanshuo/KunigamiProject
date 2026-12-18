import sys
import time
import urllib.request
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path.cwd()))
from services import elevenlabs as client

assert Path(client.__file__).resolve() == Path.cwd() / "services/elevenlabs.py"
assert Path("blueprints/calls.py").read_text().count('model_id="eleven_v4_turbo"') == 2
audio = Mock(status_code=200, content=b"synthetic")
for responses in ([audio], [client.requests.Timeout(), audio]):
    with patch.object(client.requests, "post", side_effect=responses) as post, patch.object(
        client, "trim_v3_tail", side_effect=lambda data: data
    ):
        assert client.synthesize_speech("fake", voice_id="fake", text="hello",
            model_id="eleven_v4_turbo", voice_settings={}) == b"synthetic"
        assert [call.kwargs["json"]["model_id"] for call in post.call_args_list] == [
            "eleven_v4_turbo", "eleven_v3"
        ][:len(responses)]
print("Call routes and simulated synthesis OK")
for lang, phrase in [("zh-CN", "单人和群组通话"), ("ja", "個別通話とグループ通話"), ("en", "One-on-one and group calls")]:
    req = urllib.request.Request("https://hellosaki.com/guide?check=" + str(time.time_ns()),
                                 headers={"Accept-Language": lang})
    with urllib.request.urlopen(req, timeout=20) as response:
        html = response.read().decode()
    section = html.split('id="voice"')[1].split('</section>')[0]
    assert f'lang="{lang}"' in html and 'href="#voice"' in html
    assert all(term in section for term in (phrase, "Eleven v4 Turbo", "v3", "429"))
    print(lang, "guide #voice OK")
