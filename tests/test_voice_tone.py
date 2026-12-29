import pytest
from flask import Flask

from blueprints import media
from services.voice_calls import tts_text_with_tone


@pytest.mark.parametrize("tone, valid", [
    ("softly", True),
    ("Cold, relentless calm, low aloof finality", True),
    ("quiet, reflective, slightly embarrassed, lingering warmth", True),
    ("one, two, three, four, five", False),
    ("soft chuckle on なんてね", False),
    ("轻声", False),
    ("cold,, detached", False),
    ("[cold]", False),
    ("softly (smiling)", False),
    ("Speak softly.", False),
])
def test_call_and_message_synthesis(monkeypatch, tone, valid):
    spoken = "もしもし、听得到吗？"
    assert tts_text_with_tone(spoken, tone) == (f"[{tone}]\n{spoken}" if valid else spoken)
    sent = {}
    monkeypatch.setattr(media, "_get_private_elevenlabs_key", lambda: ("test", None))
    monkeypatch.setattr(media, "_resolve_voice_config", lambda *_: "a" * 20)
    monkeypatch.setattr(media, "synthesize_speech", lambda _, **kw: sent.update(kw) or b"audio")
    with Flask(__name__).test_request_context(json={"text": spoken, "tone": tone}):
        assert media.char_tts_voice("test").status_code == 200
    assert sent["text"] == (f"[{tone}]{spoken}" if valid else spoken)
