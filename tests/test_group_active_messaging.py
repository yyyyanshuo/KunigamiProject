import datetime
import json
from pathlib import Path
import sqlite3

from flask import Flask
import pytest


ROOT = Path(__file__).resolve().parents[1]


def _source(relative_path):
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_proactive_group_chat_sends_trigger_as_user_message():
    source = _source("app.py")
    start = source.index("def trigger_group_active_chat(")
    end = source.index("# ========================================================", start)
    handler = source[start:end]

    assert 'full_sys_prompt = sys_prompt + "\\n\\n" + rel_prompt' in handler
    assert '{"role": "system", "content": full_sys_prompt}' in handler
    assert '{"role": "user", "content": instruction.strip()}' in handler
    assert "rel_prompt + instruction" not in handler
    assert "_disable_group_active_messaging" in handler
    assert "主动消息触发熔断" in handler
    assert "message_written = True" in handler
    assert "return message_written" in handler


def test_enabled_group_with_yesterday_message_is_triggered(tmp_path, monkeypatch):
    import app
    import core.circuit_breaker as circuit_breaker
    import memory_jobs
    import services.voice_calls as voice_calls

    group_dir = tmp_path / "groups" / "stale_group"
    group_dir.mkdir(parents=True)
    with sqlite3.connect(group_dir / "chat.db") as conn:
        conn.execute(
            "CREATE TABLE messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, content TEXT, timestamp TEXT)"
        )
        conn.execute(
            "INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)",
            ("member", "昨天的消息", "2026-08-25 12:00:00"),
        )

    triggered = []
    monkeypatch.setattr(app, "set_background_user", lambda user_id: None)
    monkeypatch.setattr(app, "clear_background_user", lambda: None)
    monkeypatch.setattr(app, "get_characters_config_for_current_user", lambda: {"member": {}})
    monkeypatch.setattr(app, "get_paths", lambda char_id: (str(tmp_path / "single-missing.db"), None))
    monkeypatch.setattr(
        app,
        "get_groups_config_for_current_user",
        lambda: {"stale_group": {"active_mode": True, "members": ["member"]}},
    )
    monkeypatch.setattr(app, "get_group_dir", lambda group_id: str(group_dir))
    monkeypatch.setattr(
        app,
        "trigger_group_active_chat",
        lambda group_id, user_id=None, *, initiator_id: triggered.append((group_id, user_id, initiator_id)) or True,
    )
    monkeypatch.setattr(circuit_breaker, "is_user_frozen", lambda user_id: False)
    monkeypatch.setattr(voice_calls, "get_live_call", lambda user_id: None)
    monkeypatch.setattr(
        voice_calls, "get_latest_ended_call", lambda user_id, char_id=None: None
    )
    monkeypatch.setattr(
        memory_jobs,
        "_beijing_now_naive",
        lambda: memory_jobs.datetime.datetime(2026, 8, 26, 12, 0),
    )
    monkeypatch.setattr(memory_jobs.random, "random", lambda: 0.999)

    memory_jobs._process_single_user_active_messaging(91)

    assert triggered == [("stale_group", 91, "member")]


def test_new_groups_default_to_proactive_messaging_off():
    app_source = _source("app.py")
    directive_start = app_source.index("def ensure_directive_chat(")
    directive_end = app_source.index("# ---------------------- 核心：Prompt 构建系统", directive_start)
    directive_handler = app_source[directive_start:directive_end]

    group_source = _source("blueprints/group.py")
    add_start = group_source.index("def add_group():")
    add_end = group_source.index('@group_bp.route("/api/group/<group_id>/delete"', add_start)
    add_handler = group_source[add_start:add_end]

    assert '"active_mode": False' in directive_handler
    assert '"active_mode": True' not in directive_handler
    assert '"active_frequency": 1' in directive_handler
    assert '"active_mode": False' in add_handler
    assert '"active_mode": True' not in add_handler
    assert '"active_frequency": 1' in add_handler


def _run_group_scan(
    tmp_path, monkeypatch, messages, *, members=("member_a", "member_b"),
    frequency=1, dice=0.0,
):
    import app
    import core.circuit_breaker as circuit_breaker
    import memory_jobs
    import services.voice_calls as voice_calls

    group_dir = tmp_path / "group"
    group_dir.mkdir()
    with sqlite3.connect(group_dir / "chat.db") as conn:
        conn.execute(
            "CREATE TABLE messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, content TEXT, timestamp TEXT)"
        )
        conn.executemany(
            "INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)",
            messages,
        )

    group = {"active_mode": True, "members": list(members)}
    if frequency is not None:
        group["active_frequency"] = frequency
    triggered = []
    monkeypatch.setattr(app, "set_background_user", lambda user_id: None)
    monkeypatch.setattr(app, "clear_background_user", lambda: None)
    monkeypatch.setattr(
        app, "get_characters_config_for_current_user",
        lambda: {member: {} for member in members},
    )
    monkeypatch.setattr(
        app, "get_paths", lambda char_id: (str(tmp_path / "missing-single.db"), None)
    )
    monkeypatch.setattr(app, "get_groups_config_for_current_user", lambda: {"group": group})
    monkeypatch.setattr(app, "get_group_dir", lambda group_id: str(group_dir))
    monkeypatch.setattr(
        app, "trigger_group_active_chat",
        lambda group_id, user_id=None, *, initiator_id: triggered.append(
            (group_id, user_id, initiator_id)
        ) or True,
    )
    monkeypatch.setattr(circuit_breaker, "is_user_frozen", lambda user_id: False)
    monkeypatch.setattr(voice_calls, "get_live_call", lambda user_id: None)
    monkeypatch.setattr(voice_calls, "get_latest_ended_call", lambda user_id, char_id=None: None)
    monkeypatch.setattr(
        memory_jobs, "_beijing_now_naive",
        lambda: datetime.datetime(2026, 8, 26, 12, 0),
    )
    monkeypatch.setattr(memory_jobs.random, "random", lambda: dice)
    monkeypatch.setattr(memory_jobs.random, "choice", lambda values: values[-1])

    memory_jobs._process_single_user_active_messaging(91)
    return triggered


def test_group_scan_uses_each_members_own_last_message(tmp_path, monkeypatch):
    triggered = _run_group_scan(
        tmp_path, monkeypatch,
        [
            ("member_a", "a 昨天发言", "2026-08-25 12:00:00"),
            ("member_b", "b 刚刚发言", "2026-08-26 11:55:00"),
            ("user", "用户最新消息", "2026-08-26 11:59:00"),
        ],
        dice=0.999,
    )

    assert triggered == [("group", 91, "member_a")]


def test_group_scan_triggers_at_most_one_eligible_member(tmp_path, monkeypatch):
    triggered = _run_group_scan(
        tmp_path, monkeypatch,
        [
            ("member_a", "a 昨天发言", "2026-08-25 12:00:00"),
            ("member_b", "b 昨天发言", "2026-08-25 12:00:00"),
        ],
    )

    assert triggered == [("group", 91, "member_b")]


@pytest.mark.parametrize(
    "frequency,dice,expected",
    [
        (None, 0.075, True),   # 旧群缺少频率字段时默认为 1
        (0, 0.0, False),
        (0.5, 0.075, False),
        (2, 0.075, True),
    ],
)
def test_group_frequency_scales_member_probability(
    tmp_path, monkeypatch, frequency, dice, expected
):
    triggered = _run_group_scan(
        tmp_path, monkeypatch,
        [("member_a", "二十分钟前", "2026-08-26 11:40:00")],
        members=("member_a",), frequency=frequency, dice=dice,
    )

    assert bool(triggered) is expected


def test_group_scan_treats_member_without_message_history_as_long_silent(
    tmp_path, monkeypatch
):
    triggered = _run_group_scan(
        tmp_path, monkeypatch,
        [],
        members=("member_new",),
        dice=0.999,
    )

    assert triggered == [("group", 91, "member_new")]


def test_group_scan_never_spoken_member_still_respects_zero_frequency(
    tmp_path, monkeypatch
):
    triggered = _run_group_scan(
        tmp_path, monkeypatch,
        [],
        members=("member_new",),
        frequency=0,
    )

    assert triggered == []


def test_group_scan_without_members_does_not_trigger(tmp_path, monkeypatch):
    triggered = _run_group_scan(
        tmp_path, monkeypatch,
        [],
        members=(),
    )

    assert triggered == []


def test_group_scan_invalid_member_timestamp_does_not_block_others(tmp_path, monkeypatch):
    triggered = _run_group_scan(
        tmp_path, monkeypatch,
        [
            ("member_a", "损坏时间", "not-a-time"),
            ("member_b", "b 昨天发言", "2026-08-25 12:00:00"),
        ],
    )

    assert triggered == [("group", 91, "member_b")]


def test_group_active_generation_starts_with_selected_member(tmp_path, monkeypatch):
    import app
    import services.voice_calls as voice_calls

    group_dir = tmp_path / "group"
    group_dir.mkdir()
    db_path = group_dir / "chat.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, content TEXT, timestamp TEXT)"
        )

    calls = []
    monkeypatch.setattr(app, "set_background_user", lambda user_id: None)
    monkeypatch.setattr(app, "get_current_user_id", lambda: 91)
    monkeypatch.setattr(voice_calls, "get_live_call", lambda user_id: None)
    monkeypatch.setattr(app, "sync_memory_before_group_chat", lambda group_id: (True, None))
    monkeypatch.setattr(app, "get_group_dir", lambda group_id: str(group_dir))
    monkeypatch.setattr(
        app, "get_groups_config_for_current_user",
        lambda: {"group": {"name": "测试群", "members": ["member_a", "member_b"]}},
    )
    monkeypatch.setattr(
        app, "get_characters_config_for_current_user",
        lambda: {"member_a": {"name": "A"}, "member_b": {"name": "B"}},
    )
    monkeypatch.setattr(app, "build_system_prompt_v2", lambda *args, **kwargs: "system")
    monkeypatch.setattr(app, "build_group_relationship_prompt", lambda *args: "relations")
    monkeypatch.setattr(
        app, "get_character_local_now",
        lambda *args, **kwargs: datetime.datetime(2026, 8, 26, 12, 0),
    )
    monkeypatch.setattr(app, "get_ai_language", lambda *args, **kwargs: "zh")
    monkeypatch.setattr(app, "get_model_config", lambda *args, **kwargs: ("relay", "test-model"))
    monkeypatch.setattr(app, "get_circuit_breaker_info", lambda: None)
    monkeypatch.setattr(app.random, "randint", lambda minimum, maximum: 1)

    def model(messages, **kwargs):
        calls.append({"messages": messages, **kwargs})
        return "新话题[DIRECT_END]"

    monkeypatch.setattr(app, "call_openrouter", model)
    monkeypatch.setattr(
        app, "process_agent_actions",
        lambda speaker_id, text, user_id: (text.replace("[DIRECT_END]", "").strip(), {}, None),
    )
    monkeypatch.setattr(app, "process_ai_media_tags", lambda text, *args, **kwargs: text)

    assert app.trigger_group_active_chat("group", user_id=91, initiator_id="member_b") is True
    assert calls[0]["char_id"] == "member_b"
    assert "你有一阵子没在群里发言了" in calls[0]["messages"][-1]["content"]
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT role, content FROM messages").fetchall() == [
            ("member_b", "新话题")
        ]


def _group_meta_client(tmp_path, monkeypatch):
    from blueprints import group

    config = tmp_path / "groups.json"
    config.write_text(json.dumps({
        "group": {"name": "测试群", "active_mode": True, "active_frequency": 1}
    }), encoding="utf-8")
    monkeypatch.setattr(group, "_get_groups_config_file", lambda: str(config))
    flask_app = Flask(__name__)
    flask_app.register_blueprint(group.group_bp)
    return flask_app.test_client(), config


@pytest.mark.parametrize("frequency", [0, 0.01, 1, 20])
def test_group_active_frequency_api_saves_supported_values(
    tmp_path, monkeypatch, frequency
):
    client, config = _group_meta_client(tmp_path, monkeypatch)

    response = client.post("/api/group/group/update_meta", json={"active_frequency": frequency})

    assert response.status_code == 200
    assert json.loads(config.read_text(encoding="utf-8"))["group"]["active_frequency"] == frequency


@pytest.mark.parametrize("frequency", [True, "1", None, -0.01, 20.1, float("nan")])
def test_group_active_frequency_api_rejects_invalid_values_without_overwrite(
    tmp_path, monkeypatch, frequency
):
    client, config = _group_meta_client(tmp_path, monkeypatch)

    response = client.post("/api/group/group/update_meta", json={"active_frequency": frequency})

    assert response.status_code == 400
    assert json.loads(config.read_text(encoding="utf-8"))["group"]["active_frequency"] == 1
