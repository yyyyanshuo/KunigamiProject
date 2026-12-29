import io
import json
import sqlite3
import pytest

import services.voice_calls as voice_calls


CALL_ID = "call_" + ("c" * 32)


def _logged_in_client(monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "get_auth_version", lambda _uid: 1)
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 91
        session["logged_in"] = True
        session["auth_version"] = 1
    return client


@pytest.fixture
def stt_client(tmp_path, monkeypatch):
    """Exercise configured STT routes while the test process still blocks all network access."""
    from flask import Flask
    import blueprints.calls as calls
    from core.environment_check import install_feature_checks

    app = Flask(__name__)
    app.config.update(TESTING=True, SECRET_KEY="test-only")
    install_feature_checks(app, local=False)
    app.register_blueprint(calls.calls_bp)
    # The feature check reads the environment; the routes use its startup snapshot.
    monkeypatch.setenv("ELEVENLABS_API_KEY", "global-stt-key")
    monkeypatch.setattr(calls.core.config, "ELEVENLABS_API_KEY", "global-stt-key")
    monkeypatch.setattr(calls, "consume_voice_stt_quota", lambda *args, **kwargs: True)
    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    voice_calls.create_call(91, call_id=CALL_ID, char_id="rin", initiator="user")
    voice_calls.accept_call(91, CALL_ID)

    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 91
    return client


@pytest.mark.parametrize("endpoint", ["stt-token", "transcribe"])
def test_offline_app_blocks_call_stt(monkeypatch, endpoint):
    response = _logged_in_client(monkeypatch).post(
        f"/api/calls/{CALL_ID}/{endpoint}",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert response.status_code == 503
    assert response.json["code"] == "local_feature_unavailable"
    assert response.json["feature"] == "stt"


def test_call_model_defaults_to_gemini_25_pro(tmp_path, monkeypatch):
    import services.ai_client as ai_client

    from core import model_settings
    monkeypatch.setattr(model_settings, "DATA_ROOT", str(tmp_path))
    assert ai_client.get_model_config("call", user_id=91) == (
        "gemini", "gemini-2.5-pro"
    )


def test_call_stt_token_uses_only_global_key(stt_client, monkeypatch):
    import blueprints.calls as calls
    monkeypatch.setattr(calls, "conversation_keyterms", lambda scope, key: [scope, key])

    seen = {}

    def fake_token(key):
        seen["key"] = key
        return "single-use-token"

    monkeypatch.setattr(calls, "create_realtime_scribe_token", fake_token)
    response = stt_client.post(
        f"/api/calls/{CALL_ID}/stt-token",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    assert response.status_code == 200
    assert response.get_json()["token"] == "single-use-token"
    assert response.get_json()["keyterms"] == ["chat", "rin"]
    assert seen["key"] == "global-stt-key"


@pytest.mark.parametrize("filename,mimetype", [("call.webm", "audio/webm"), ("call.wav", "audio/wav")])
def test_call_batch_transcription_uses_global_key_without_saving_audio(
    stt_client, monkeypatch, filename, mimetype
):
    import blueprints.calls as calls

    seen = {}

    def fake_transcribe(api_key, **kwargs):
        seen["key"] = api_key
        seen.update(kwargs)
        return "这是整句话的最终识别"

    monkeypatch.setattr(calls, "transcribe_speech", fake_transcribe)
    monkeypatch.setattr(calls, "conversation_keyterms", lambda scope, key: [scope, key])
    response = stt_client.post(
        f"/api/calls/{CALL_ID}/transcribe",
        data={"file": (io.BytesIO(b"recorded-audio"), filename, mimetype)},
        headers={"X-Requested-With": "XMLHttpRequest"},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert response.get_json()["transcript"] == "这是整句话的最终识别"
    assert response.get_json()["has_speech"] is True
    assert seen["key"] == "global-stt-key"
    assert seen["audio_bytes"] == b"recorded-audio"
    assert seen["filename"] == filename
    assert seen["content_type"] == mimetype
    assert seen["model_id"] == "scribe_v2"
    assert seen["keyterms"] == ["chat", "rin"]
    assert seen["timeout"] == (5, 45)


def test_call_recognition_timeout_is_distinct_and_does_not_send_a_turn(stt_client, monkeypatch):
    import blueprints.calls as calls

    def timeout(*args, **kwargs):
        raise calls.requests.ReadTimeout("private upstream details")

    monkeypatch.setattr(calls, "transcribe_speech", timeout)
    response = stt_client.post(
        f"/api/calls/{CALL_ID}/transcribe",
        data={"file": (io.BytesIO(b"recorded-audio"), "call.wav", "audio/wav")},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert response.status_code == 504
    assert response.get_json()["code"] == "call_recognition_timeout"
    assert "private upstream" not in response.get_data(as_text=True)
    assert voice_calls.list_turns(91, CALL_ID) == []


def test_call_batch_transcription_marks_audio_only_result_as_no_speech(
    stt_client, monkeypatch
):
    import blueprints.calls as calls

    monkeypatch.setattr(
        calls, "transcribe_speech", lambda *args, **kwargs: "（背景嘈杂）（敲门声）"
    )

    response = stt_client.post(
        f"/api/calls/{CALL_ID}/transcribe",
        data={"file": (io.BytesIO(b"noise"), "call.webm", "audio/webm")},
        headers={"X-Requested-With": "XMLHttpRequest"},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert response.get_json()["has_speech"] is False


def test_outgoing_call_disables_tts_without_personal_key(tmp_path, monkeypatch):
    import blueprints.calls as calls

    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    monkeypatch.setattr(calls.core.config, "ELEVENLABS_API_KEY", "global-stt-key")
    monkeypatch.setattr(calls, "get_user_credential", lambda *args, **kwargs: None)
    monkeypatch.setattr(calls, "_character_exists", lambda char_id: True)
    monkeypatch.setattr(calls, "_insert_call_anchor", lambda *args, **kwargs: 1)
    response = _logged_in_client(monkeypatch).post(
        "/api/calls",
        json={"char_id": "rin"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    assert response.status_code == 201
    call_id = response.get_json()["call"]["call_id"]
    detail = _logged_in_client(monkeypatch).get(f"/api/calls/{call_id}")
    assert detail.status_code == 200
    assert detail.get_json()["call"]["call_mode"] == "voice_input_text_reply"
    assert detail.get_json()["call"]["tts_enabled"] is False


def test_call_empty_batch_result_resumes_listening(stt_client, monkeypatch):
    import blueprints.calls as calls

    def empty_transcript(*args, **kwargs):
        raise calls.ElevenLabsAPIError("elevenlabs_empty_transcript", "No speech", 400)

    monkeypatch.setattr(calls, "transcribe_speech", empty_transcript)
    response = stt_client.post(
        f"/api/calls/{CALL_ID}/transcribe",
        data={"file": (io.BytesIO(b"quiet-audio"), "call.wav", "audio/wav")},
        headers={"X-Requested-With": "XMLHttpRequest"},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    assert response.get_json()["has_speech"] is False
    assert response.get_json()["transcript"] == ""
    assert voice_calls.list_turns(91, CALL_ID) == []


def test_call_disables_tts_without_character_voice_id(tmp_path, monkeypatch):
    import blueprints.calls as calls

    config_file = tmp_path / "characters.json"
    config_file.write_text(json.dumps({"rin": {"voice_id": ""}}), encoding="utf-8")
    monkeypatch.setattr(calls, "get_user_credential", lambda *args, **kwargs: "personal-key")
    monkeypatch.setattr(
        calls, "_get_characters_config_file", lambda *args, **kwargs: str(config_file)
    )

    enabled, reason = calls._call_tts_capability(91, "rin")

    assert enabled is False
    assert reason == "voice_id_missing_or_invalid"

    config_file.write_text(
        json.dumps({"rin": {"voice_id": "voice_12345678"}}), encoding="utf-8"
    )
    assert calls._call_tts_capability(91, "rin") == (True, "")


def test_selected_call_records_are_resolved_for_current_user(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    voice_calls.create_call(91, call_id=CALL_ID, char_id="rin", initiator="user")
    voice_calls.accept_call(91, CALL_ID)
    voice_calls.append_turn(91, CALL_ID, role="user", content="你听得见吗")
    voice_calls.append_turn(91, CALL_ID, role="assistant", content="听得见")
    voice_calls.end_call(91, CALL_ID, reason="hangup")

    response = _logged_in_client(monkeypatch).post(
        "/api/calls/resolve-records",
        json={"contents": [voice_calls.build_voice_call_tag(CALL_ID), "普通消息"]},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    assert response.status_code == 200
    contents = response.get_json()["contents"]
    assert "用户：你听得见吗" in contents[0]
    assert "角色：听得见" in contents[0]
    assert contents[1] == "普通消息"


def test_character_can_start_call_without_personal_key(tmp_path, monkeypatch):
    import blueprints.calls as calls

    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    monkeypatch.setattr(calls, "get_user_credential", lambda *args, **kwargs: None)
    monkeypatch.setattr(calls, "_insert_call_anchor", lambda *args, **kwargs: 1)

    call, error = calls.create_incoming_call_for_character(91, "rin")

    assert error is None
    assert call["initiator"] == "assistant"


def test_character_decision_discards_non_english_tone(tmp_path, monkeypatch):
    import blueprints.calls as calls

    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    voice_calls.create_call(91, call_id=CALL_ID, char_id="rin", initiator="user")
    monkeypatch.setattr(calls, "_recent_chat_text", lambda *args, **kwargs: [])
    prompt_options = {}

    def fake_system_prompt(*args, **kwargs):
        prompt_options.update(kwargs)
        return "角色完整人设"

    monkeypatch.setattr(calls, "build_system_prompt_v2", fake_system_prompt)
    monkeypatch.setattr(
        calls, "_run_call_model",
        lambda *args, **kwargs: (
            "[CALL_ACCEPT][CALL_TONE](压低声音（像刚醒）)喂，你说。",
            "relay", "gemini-3.6-flash",
        ),
    )
    monkeypatch.setattr(
        calls, "process_agent_actions", lambda char_id, text, uid: (text, None, None)
    )
    monkeypatch.setattr(calls, "_set_call_chat_mode", lambda *args: None)
    response = _logged_in_client(monkeypatch).post(
        f"/api/calls/{CALL_ID}/decision",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    payload = response.get_json()
    assert response.status_code == 200
    assert payload["decision"] == "accepted"
    assert payload["opening_turn"]["tone"] == ""
    assert prompt_options["call_mode"] is True
    assert voice_calls.get_call(91, CALL_ID)["status"] == "active"


def test_user_accepting_incoming_call_triggers_one_spoken_opening(
    tmp_path, monkeypatch
):
    import blueprints.calls as calls

    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    voice_calls.create_call(91, call_id=CALL_ID, char_id="rin", initiator="assistant")
    monkeypatch.setattr(calls, "_recent_chat_text", lambda *args, **kwargs: [])
    monkeypatch.setattr(calls, "build_system_prompt_v2", lambda *args, **kwargs: "persona")
    monkeypatch.setattr(calls, "get_ai_language", lambda *args, **kwargs: "ja")
    monkeypatch.setattr(
        calls, "process_agent_actions", lambda char_id, text, uid: (text, None, None)
    )
    monkeypatch.setattr(calls, "_set_call_chat_mode", lambda *args: None)
    model_calls = []

    def fake_model(uid, char_id, messages):
        model_calls.append(messages)
        return "[CALL_TONE](cheerfully)もしもし、出てくれたんだ。", "relay", "call-model"

    monkeypatch.setattr(calls, "_run_call_model", fake_model)
    client = _logged_in_client(monkeypatch)
    response = client.post(
        f"/api/calls/{CALL_ID}/accept",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    payload = response.get_json()
    assert response.status_code == 200
    assert payload["call"]["status"] == "active"
    assert payload["opening_turn"]["content"] == "もしもし、出てくれたんだ"
    assert payload["opening_turn"]["tone"] == "cheerfully"
    assert "必须使用日语" in model_calls[0][0]["content"]
    assert [message["role"] for message in model_calls[0]] == ["system", "user"]
    assert "用户刚刚接听" in model_calls[0][1]["content"]

    repeated = client.post(
        f"/api/calls/{CALL_ID}/accept",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert repeated.status_code == 200
    assert repeated.get_json()["opening_turn"]["id"] == payload["opening_turn"]["id"]
    assert len(model_calls) == 1


def test_user_rejecting_incoming_call_triggers_chat_reaction(tmp_path, monkeypatch):
    import blueprints.calls as calls

    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    voice_calls.create_call(91, call_id=CALL_ID, char_id="rin", initiator="assistant")
    monkeypatch.setattr(calls, "_recent_chat_text", lambda *args, **kwargs: [])
    monkeypatch.setattr(calls, "build_system_prompt_v2", lambda *args, **kwargs: "persona")
    monkeypatch.setattr(calls, "get_ai_language", lambda *args, **kwargs: "zh")
    monkeypatch.setattr(
        calls, "process_agent_actions", lambda char_id, text, uid: (text, None, None)
    )
    monkeypatch.setattr(
        calls, "_run_call_model",
        lambda *args, **kwargs: ("好吧，等你方便再说。", "relay", "call-model"),
    )
    inserted = []
    monkeypatch.setattr(
        calls, "_insert_chat_message",
        lambda uid, char_id, role, content: inserted.append(
            (uid, char_id, role, content)
        ) or 73,
    )

    response = _logged_in_client(monkeypatch).post(
        f"/api/calls/{CALL_ID}/reject",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    payload = response.get_json()
    assert response.status_code == 200
    assert payload["call"]["status"] == "ended"
    assert payload["call"]["end_reason"] == "rejected"
    assert payload["message"] == "好吧，等你方便再说"
    assert payload["message_id"] == 73
    assert inserted == [(91, "rin", "assistant", "好吧，等你方便再说")]


def test_incoming_action_model_failure_does_not_rollback_user_action(
    tmp_path, monkeypatch
):
    import blueprints.calls as calls

    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    voice_calls.create_call(91, call_id=CALL_ID, char_id="rin", initiator="assistant")
    monkeypatch.setattr(calls, "_set_call_chat_mode", lambda *args: None)
    monkeypatch.setattr(
        calls, "_generate_incoming_action_reply",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("model down")),
    )

    response = _logged_in_client(monkeypatch).post(
        f"/api/calls/{CALL_ID}/accept",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    assert response.status_code == 200
    assert response.get_json()["call"]["status"] == "active"
    assert "response_warning" in response.get_json()


def test_incoming_action_api_error_is_not_saved_as_spoken_opening(
    tmp_path, monkeypatch
):
    import blueprints.calls as calls

    monkeypatch.setattr(voice_calls, "USERS_ROOT", str(tmp_path))
    voice_calls.create_call(91, call_id=CALL_ID, char_id="rin", initiator="assistant")
    monkeypatch.setattr(calls, "_recent_chat_text", lambda *args, **kwargs: [])
    monkeypatch.setattr(calls, "build_system_prompt_v2", lambda *args, **kwargs: "persona")
    monkeypatch.setattr(calls, "get_ai_language", lambda *args, **kwargs: "zh")
    monkeypatch.setattr(calls, "_set_call_chat_mode", lambda *args: None)
    monkeypatch.setattr(
        calls,
        "_run_call_model",
        lambda *args, **kwargs: (
            "（系统提示：请求参数异常（400），请联系管理员检查配置。）",
            "gemini",
            "call-model",
        ),
    )

    response = _logged_in_client(monkeypatch).post(
        f"/api/calls/{CALL_ID}/accept",
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    payload = response.get_json()
    assert response.status_code == 200
    assert payload["call"]["status"] == "active"
    assert payload["opening_turn"] is None
    assert "response_warning" in payload
    assert voice_calls.list_turns(91, CALL_ID) == []


def test_call_character_info_uses_shared_language_resolver(tmp_path, monkeypatch):
    import blueprints.calls as calls

    config_file = tmp_path / "characters.json"
    config_file.write_text(json.dumps({"rin": {"name": "凛"}}), encoding="utf-8")
    monkeypatch.setattr(
        calls, "_get_characters_config_file", lambda *args, **kwargs: str(config_file)
    )
    monkeypatch.setattr(calls, "get_ai_language", lambda *args, **kwargs: "en")

    assert calls._character_info(91, "rin")["language"] == "en"


def test_group_call_streams_each_reply_before_requesting_the_next(stt_client, monkeypatch, tmp_path):
    import app as app_module
    from blueprints import calls, group

    monkeypatch.setattr(calls, "get_groups_config_for_current_user",
                        lambda: {"group_ab": {"members": ["rin", "mishu"]}})
    monkeypatch.setattr(calls, "_call_tts_capability", lambda uid, member: (True, ""))
    voice_calls.end_call(91, CALL_ID, reason="hangup")
    headers = {"X-Requested-With": "XMLHttpRequest"}

    db_path = _mock_group_call_storage(tmp_path, monkeypatch)
    response = stt_client.post("/api/calls", json={"group_id": "group_ab"}, headers=headers)
    call = response.json["call"]
    assert call["status"] == "active"

    generated = []

    config = tmp_path / "groups.json"
    config.write_text(json.dumps({"group_ab": {"members": ["mishu", "rin"]}}))
    monkeypatch.setattr(group, "_get_groups_config_file", lambda: str(config))
    monkeypatch.setattr(group, "_get_characters_config_file", lambda: str(tmp_path / "missing.json"))
    monkeypatch.setattr(group, "ensure_group_chat_storage", lambda *a, **kw: (str(tmp_path), str(db_path)))
    monkeypatch.setattr(group, "get_circuit_breaker_info", lambda: None)
    monkeypatch.setattr(group, "build_group_relationship_prompt", lambda *a: "")
    monkeypatch.setattr(group.random, "shuffle", lambda order: None)
    monkeypatch.setattr(app_module, "_memory_context_changed", lambda *a: False)
    monkeypatch.setattr(app_module, "get_ai_language", lambda *a, **kw: "zh")
    monkeypatch.setattr(app_module, "get_model_config", lambda *a, **kw: ("relay", "fake"))

    def prompt(*args, **kwargs):
        assert kwargs["call_mode"] is True
        return "Call prompt"

    def reply(messages, char_id, **kwargs):
        if char_id == "rin":
            assert "[mishu]:" in messages[-1]["content"]
        generated.append(char_id)
        return "周末见！"

    monkeypatch.setattr(app_module, "build_system_prompt_v2", prompt)
    monkeypatch.setattr(app_module, "call_openrouter", reply)

    path = f"/api/calls/{call['call_id']}"
    with stt_client.post(path + "/opening", headers=headers, buffered=False) as streamed:
        events = iter(streamed.response)
        assert json.loads(next(events)) == {"started": True}
        assert generated == []
        assert json.loads(next(events))["turn"]["speaker_id"] == "mishu"
        assert generated == ["mishu"]
        assert json.loads(next(events))["turn"]["speaker_id"] == "rin"
        assert not list(events)
    assert stt_client.post(path + "/opening", headers=headers).status_code == 204
    generated.clear()
    path += "/turn"
    body = {"text": "周末见", "client_turn_id": "test_group_turn"}
    with stt_client.post(path, json=body, headers=headers, buffered=False) as streamed:
        events = iter(streamed.response)
        assert json.loads(next(events))["turn"]["role"] == "user"
        assert generated == []
        assert json.loads(next(events))["turn"]["speaker_id"] == "mishu"
        assert generated == ["mishu"]
        assert json.loads(next(events))["turn"]["speaker_id"] == "rin"
        assert list(events) == []

    assert stt_client.post(path, json=body, headers=headers).status_code == 409
    assert [row["role"] for row in voice_calls.list_turns(91, call["call_id"])] == [
        "assistant", "assistant", "user", "assistant", "assistant",
    ]
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT role, content FROM messages").fetchall() == [
            ("user", voice_calls.build_voice_call_tag(call["call_id"])),
        ]


def _mock_group_call_storage(tmp_path, monkeypatch):
    from blueprints import calls
    db_path = tmp_path / "group.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, role TEXT, content TEXT, timestamp TEXT)")
    monkeypatch.setattr(calls, "ensure_group_chat_storage", lambda *a, **kw: (str(tmp_path), str(db_path)))
    return db_path


@pytest.mark.parametrize("configured, expected", [
    ("/example/team-avatar.png", "/example/team-avatar.png"),
    ("", "/static/default_group.png"),
    ("/static/default_avatar.png", "/static/default_group.png"),
])
def test_group_call_detail_uses_group_avatar(stt_client, monkeypatch, tmp_path, configured, expected):
    from blueprints import calls
    monkeypatch.setattr(calls, "get_groups_config_for_current_user", lambda: {
        "group_ab": {"name": "周末小分队", "members": ["rin"], "avatar": configured},
    })
    monkeypatch.setattr(calls, "_character_info", lambda uid, member: {"id": member})
    monkeypatch.setattr(calls, "_call_tts_capability", lambda uid, member: (False, ""))
    voice_calls.end_call(91, CALL_ID, reason="hangup")
    _mock_group_call_storage(tmp_path, monkeypatch)
    call = calls.create_group_call(91, "group_ab")
    response = stt_client.get(f"/api/calls/{call['call_id']}")
    assert response.get_json()["call"]["character"] == {"name": "周末小分队", "avatar": expected}
