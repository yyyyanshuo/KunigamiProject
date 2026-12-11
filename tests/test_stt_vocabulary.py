import json

from flask import Flask, session
import pytest
import requests

import core.utils as utils
from services import stt_vocabulary as vocab
from services.elevenlabs import transcribe_speech


def test_account_and_conversation_scope(tmp_path, monkeypatch):
    monkeypatch.setattr(utils, "USERS_ROOT", str(tmp_path))
    for uid in (1, 2):
        config = tmp_path / str(uid) / "configs"
        config.mkdir(parents=True)
        for name, data in {
            "user_settings": {"current_user_name": "小奈", "stt_vocabulary": {
                "enabled": True, "terms": [f"昵称{uid}", "凛君"]}},
            "characters": {"rin": {"name": "糸師凛", "remark": "凛君"},
                           "m": {"name": "米修"}, "other": {"name": "无关角色"}},
            "groups": {"g": {"members": ["rin", "user", "m"]}},
        }.items():
            (config / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")
    app = Flask(__name__)
    app.secret_key = "synthetic"
    with app.test_request_context():
        for uid in (1, 2):
            session["user_id"] = uid
            expected = [f"昵称{uid}", "凛君", "小奈", "糸師凛"]
            assert vocab.conversation_keyterms("chat", "rin") == expected
            assert vocab.conversation_keyterms("group", "g") == expected + ["米修"]
            assert vocab.conversation_keyterms("group", "unknown") == []
        monkeypatch.setattr(vocab, "_load_user_settings", lambda: {})
        assert vocab.conversation_keyterms("chat", "rin") == []


def test_vocabulary_limits_and_spelling():
    def validate(words):
        return vocab.validate_vocabulary({"enabled": True, "terms": words})["terms"]
    assert validate([" 凛君 ", "凛くん", "凛君", ""]) == ["凛君", "凛くん"]
    for words in [["x" * 51], ["a b c d e f"], [7], ["a\nb"], [str(i) for i in range(91)],
                  [str(i) + "名" * 44 for i in range(20)]]:
        with pytest.raises(ValueError):
            validate(words)


def test_native_batch_multipart_repeats_each_term(monkeypatch):
    def post(url, **kwargs):
        body = requests.Request("POST", url, data=kwargs["data"], files=kwargs["files"]).prepare().body
        assert body.count(b'name="keyterms"') == 2
        assert all(term.encode() in body for term in ("凛君", "凛くん"))
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"text":"original transcript"}'
        return response
    monkeypatch.setattr(requests, "post", post)
    assert transcribe_speech("test", filename="test.wav", audio_bytes=b"fixture", content_type="audio/wav",
                             keyterms=["凛君", "凛くん"]) == "original transcript"
