import sqlite3
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

import services.prompt_builder as prompt_builder
import core.utils as core_utils

from services.bedtime_diary import (
    BedtimeDiaryOutputError,
    build_bedtime_diary_trigger,
    parse_bedtime_diary_output,
)
from services.milestones import MilestoneConflict, edit_milestone, edit_milestone_batch, list_milestones, save_diary_milestones


def test_milestone_batch_rolls_back_if_a_row_changed(tmp_path):
    db = tmp_path / "character.db"
    assert edit_milestone(db, "add", None, "2026-11-24", "Original")
    original = list_milestones(db)[0]
    changes = [
        {"action": "add", "day": "2026-11-25", "content": "New"},
        {"action": "delete", "id": original["id"], "previous": dict(original, content="Stale")},
    ]
    with pytest.raises(MilestoneConflict):
        edit_milestone_batch(db, changes)
    assert list_milestones(db) == [original]
    changes[1]["previous"] = original
    edit_milestone_batch(db, changes)
    assert [row["content"] for row in list_milestones(db)] == ["New"]


@pytest.mark.parametrize("milestones", [[], ["Moved abroad"]])
def test_bedtime_trigger_writes_diary_and_milestones_for_assigned_day(tmp_path, monkeypatch, milestones):
    import app as application

    day = "2026-11-25"
    catalog = tmp_path / "characters.json"
    catalog.write_text(json.dumps({"demo": {
        "bedtime_diary_date": day, "bedtime_diary_status": "running", "bedtime_diary_attempts": 1,
    }}))
    database = tmp_path / "chat.db"
    with sqlite3.connect(database) as db:
        db.execute("CREATE TABLE messages (role TEXT, content TEXT, timestamp TEXT)")

    calls = []
    dates = []
    monkeypatch.setattr(application, "_get_characters_config_file", lambda **kw: str(catalog))
    monkeypatch.setattr(application, "get_paths", lambda *a, **kw: (str(database), str(tmp_path)))
    monkeypatch.setattr(application, "is_bedtime_diary_global_enabled", lambda: True)
    monkeypatch.setattr(application, "sync_memory_before_single_chat", lambda *a, **kw: None)
    monkeypatch.setattr(application, "update_short_memory_for_date", lambda _, date, **kw: (
        dates.append(date) or SimpleNamespace(ok=True)
    ))
    monkeypatch.setattr(application, "_has_short_memory_events_for_date", lambda _, date, **kw: date == day)
    monkeypatch.setattr(application, "build_system_prompt_v2", lambda *a, **kw: "Synthetic character")
    monkeypatch.setattr(application, "get_ai_language", lambda *a, **kw: "en")
    monkeypatch.setattr(application, "get_character_local_now", lambda *a, **kw: datetime(2026, 11, 26, 4))
    monkeypatch.setattr(application, "memory_now", lambda *a, **kw: datetime(2026, 11, 26, 4))
    monkeypatch.setattr(application, "get_model_config", lambda *a, **kw: ("relay", "fixture"))
    monkeypatch.setattr(application, "get_circuit_breaker_info", lambda: None)
    monkeypatch.setattr(application, "process_agent_actions", lambda *a, **kw: (None, None, None, []))

    def reply(messages, **kwargs):
        calls.append(messages)
        return '[THOUGHTS]Diary[/THOUGHTS]\n[MAINTENANCE_REVIEW: ' + json.dumps({
            "persona": "keep", "relation": "keep", "plan": "keep", "milestones": milestones,
        }) + ']'

    monkeypatch.setattr(application, "call_openrouter", reply)
    try:
        assert application.trigger_bedtime_diary("demo", user_id=7, diary_date=day, attempt=1)
        assert not application.trigger_bedtime_diary("demo", user_id=7, diary_date=day, attempt=1)
    finally:
        application.clear_background_user()
    assert len(calls) == 1 and day in calls[0][-1]["content"]
    assert dates == [day]
    assert [(row["day"], row["content"]) for row in list_milestones(database)] == [
        (day, content) for content in milestones
    ]
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT content FROM messages").fetchall() == [("[THOUGHTS]\nDiary\n[/THOUGHTS]",)]


def test_diary_milestones_follow_diary_date_and_retry_atomically(tmp_path):
    parsed = parse_bedtime_diary_output(
        '[THOUGHTS]Diary[/THOUGHTS]\n'
        '[MAINTENANCE_REVIEW: {"persona":"keep","relation":"keep","plan":"keep",'
        '"milestones":["Moved out","Reunited with family"]}]'
    )
    db_path = tmp_path / "character.db"
    connection = sqlite3.connect(db_path)
    try:
        connection.execute("BEGIN")
        save_diary_milestones(connection, "2026-11-25", parsed.milestones)
        connection.rollback()
        assert not list_milestones(db_path)
        connection.execute("BEGIN")
        save_diary_milestones(connection, "2026-11-25", parsed.milestones)
        connection.commit()
        with connection:
            save_diary_milestones(connection, "2026-11-25", ["Rephrased result"])
    finally:
        connection.close()
    records = list_milestones(db_path)
    assert [(record["day"], record["content"]) for record in records] == [
        ("2026-11-25", "Moved out"),
        ("2026-11-25", "Reunited with family"),
    ]
    first = records[0]
    assert edit_milestone(db_path, "edit", first["id"], first["day"], "Moved home", first)
    assert not edit_milestone(db_path, "delete", first["id"], None, None, first)
    assert list_milestones(db_path)[0]["content"] == "Moved home"


def test_bedtime_trigger_reviews_all_domains_without_general_actions():
    prompt = build_bedtime_diary_trigger("2026-08-10", "23:40", "zh")

    assert "完整关系图谱" in prompt
    assert "当前人设" in prompt
    assert "全部计划" in prompt
    assert "System Prompt 中已有的编辑指令" in prompt
    assert "MAINTENANCE_REVIEW" in prompt
    assert "图片、语音、表情、对话转向" in prompt
    assert "ADD_PERSONA" not in prompt
    assert "DIRECT_TO_GROUP" not in prompt


def test_bedtime_output_all_keep_is_valid_and_only_returns_thoughts():
    parsed = parse_bedtime_diary_output(
        """[THOUGHTS]
今天终于把那件事想明白了。
[/THOUGHTS]

[MAINTENANCE_REVIEW: {"persona":"keep","relation":"keep","plan":"keep"}]"""
    )

    assert parsed.thoughts == "[THOUGHTS]\n今天终于把那件事想明白了。\n[/THOUGHTS]"
    assert parsed.review == {"persona": "keep", "relation": "keep", "plan": "keep"}
    assert parsed.actions == ()


def test_bedtime_output_accepts_matching_domain_actions():
    parsed = parse_bedtime_diary_output(
        """[THOUGHTS]
明天还要继续。
[/THOUGHTS]
[MAINTENANCE_REVIEW: {"persona":"change","relation":"keep","plan":"change"}]
[ADD_PERSONA: {"content":"开始更坦率地面对自己的需要"}]
[EDIT_PLAN: {"from":{"content":"以后去海边"},"set":{"date":"2026-08-20"}}]"""
    )

    assert [action.name for action in parsed.actions] == ["ADD_PERSONA", "EDIT_PLAN"]


@pytest.mark.parametrize(
    "output, message",
    [
        (
            """[THOUGHTS]日记[/THOUGHTS]
[MAINTENANCE_REVIEW: {"persona":"change","relation":"keep","plan":"keep"}]""",
            "persona=change",
        ),
        (
            """[THOUGHTS]日记[/THOUGHTS]
[MAINTENANCE_REVIEW: {"persona":"keep","relation":"keep","plan":"keep"}]
[ADD_PLAN: {"content":"以后去海边"}]""",
            "plan=keep",
        ),
        (
            """[THOUGHTS]日记 [ADD_PERSONA: {"content":"错误"}][/THOUGHTS]
[MAINTENANCE_REVIEW: {"persona":"change","relation":"keep","plan":"keep"}]
[ADD_PERSONA: {"content":"正确"}]""",
            "THOUGHTS 内",
        ),
    ],
)
def test_bedtime_output_rejects_inconsistent_or_unsafe_content(output, message):
    with pytest.raises(BedtimeDiaryOutputError, match=message):
        parse_bedtime_diary_output(output)


def test_bedtime_timeline_excludes_older_thoughts(tmp_path, monkeypatch):
    db_path = tmp_path / "chat.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE messages (id INTEGER PRIMARY KEY, role TEXT, content TEXT, timestamp TEXT)"
    )
    conn.execute(
        "INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)",
        ("assistant", "[THOUGHTS]\n旧日记\n[/THOUGHTS]", "2026-08-09 23:00:00"),
    )
    conn.execute(
        "INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)",
        ("user", "今天发生的新事情", "2026-08-10 22:00:00"),
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(
        core_utils,
        "get_paths",
        lambda *args, **kwargs: (str(db_path), str(tmp_path / "prompts")),
    )
    monkeypatch.setattr(
        prompt_builder,
        "_get_character_time_info",
        lambda *args, **kwargs: (None, "Asia/Shanghai", None),
    )
    monkeypatch.setattr(prompt_builder, "voice_message_for_ai", lambda value: value)
    monkeypatch.setattr(prompt_builder, "voice_call_for_ai", lambda *args: args[-1])

    events = prompt_builder.extract_recent_messages_with_labels(
        "hero",
        user_id="12",
        exclude_bedtime_diaries=True,
    )

    assert len(events) == 1
    assert "今天发生的新事情" in events[0][1]
    assert "旧日记" not in events[0][1]
