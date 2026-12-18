import pytest
import numpy as np

import services.elevenlabs as elevenlabs
from services import tts_tail


class FakeResponse:
    def __init__(self, status_code=200, *, payload=None, content=b"", headers=None):
        self.status_code = status_code
        self._payload = payload
        self.content = content
        self.headers = headers or {}

    def json(self):
        return self._payload


@pytest.mark.parametrize("status", [200, 401, 429, 422, 503, "timeout", "empty"])
def test_call_v4_retry(monkeypatch, status):
    sent = []

    def post(url, **kwargs):
        sent.append(kwargs["json"])
        if len(sent) == 1:
            if status == "timeout":
                raise elevenlabs.requests.Timeout()
            if status == "empty":
                return FakeResponse()
            return FakeResponse(status, content=b"primary")
        return FakeResponse(content=b"fallback")

    monkeypatch.setattr(elevenlabs.requests, "post", post)
    monkeypatch.setattr(elevenlabs, "trim_v3_tail", lambda data: data + b"-trimmed")

    def speak():
        return elevenlabs.synthesize_speech(
            "test", voice_id="fake", text="晚安", model_id="eleven_v4_turbo", voice_settings={}
        )

    if status in (401, 429):
        with pytest.raises(elevenlabs.ElevenLabsAPIError):
            speak()
        assert len(sent) == 1
    elif status == 200:
        assert speak() == b"primary"
        assert len(sent) == 1
    else:
        assert speak() == b"fallback-trimmed"
        assert len(sent) == 2
        assert sent[1]["model_id"] == "eleven_v3"
        assert sent[1]["text"] == "晚安 [short pause]"
    assert sent[0]["model_id"] == "eleven_v4_turbo"
    assert sent[0]["text"] == "晚安"


@pytest.mark.parametrize(("frames", "expected"), [
    ([(10, 1), (40, 0), (10, 1)], 0.44),
    ([(10, 1), (40, 0)], 0.44),
    ([(10, 1), (39, 0), (1, 1)], None),
    ([(10, 1), (40, 0), (11, 1)], None),
    ([(80, 0)], None),
])
def test_v3_tail_keeps_short_release_only_at_the_end(frames, expected):
    pcm = b"".join(np.full(count * 320, value, dtype="<f4").tobytes() for count, value in frames)
    assert tts_tail._tail_cut_seconds(pcm) == expected


def test_create_voice_sends_key_only_in_server_header(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse(payload={"voice_id": "PrivateVoice123", "requires_verification": False})

    monkeypatch.setattr(elevenlabs.requests, "post", fake_post)
    result = elevenlabs.create_ivc_voice(
        "secret-user-key",
        name="Rin Voice",
        filename="voice.mp3",
        audio_bytes=b"audio",
        content_type="audio/mpeg",
    )

    assert result["voice_id"] == "PrivateVoice123"
    assert captured["headers"] == {"xi-api-key": "secret-user-key"}
    assert "secret-user-key" not in captured["url"]
    assert captured["files"][0][0] == "files"


@pytest.mark.parametrize(("model", "text", "expected"), [
    ("eleven_v3", "再见。", "再见。 [short pause]"),
    ("eleven_v3", "またね [short pause]", "またね [short pause]"),
    ("eleven_v3", "a" * 5000, "a" * 5000),
    ("eleven_turbo_v2_5", "Good night.", 'Good night. <break time="0.5s" />'),
    ("eleven_turbo_v2_5", 'Hi <break time="1s"/>', 'Hi <break time="1s"/>'),
    ("unknown_model", "hello", "hello"),
])
def test_tts_sends_private_key_and_returns_audio(monkeypatch, model, text, expected):
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse(content=b"mp3")

    monkeypatch.setattr(elevenlabs.requests, "post", fake_post)
    result = elevenlabs.synthesize_speech(
        "private-key",
        voice_id="VoiceId123",
        text=text,
        model_id=model,
        voice_settings={"stability": 0.5},
    )

    assert result == b"mp3"
    assert captured["headers"]["xi-api-key"] == "private-key"
    assert captured["json"] == {
        "text": expected, "model_id": model, "voice_settings": {"stability": 0.5},
    }


def test_upstream_error_is_sanitized_and_does_not_echo_body(monkeypatch):
    def fake_post(*_args, **_kwargs):
        response = FakeResponse(status_code=401, headers={"request-id": "req-123"})
        response.text = "secret-user-key should never be forwarded"
        return response

    monkeypatch.setattr(elevenlabs.requests, "post", fake_post)

    try:
        elevenlabs.synthesize_speech(
            "secret-user-key",
            voice_id="VoiceId123",
            text="hello",
            model_id="eleven_v3",
            voice_settings={},
        )
    except elevenlabs.ElevenLabsAPIError as error:
        assert error.code == "elevenlabs_key_invalid"
        assert "secret-user-key" not in error.user_message
        assert "req-123" in error.user_message
    else:
        raise AssertionError("expected ElevenLabsAPIError")
