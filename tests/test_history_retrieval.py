import json
import sqlite3
from pathlib import Path
from contextlib import closing
from datetime import date, datetime, timezone

from core.time_utils import get_zone
from services import history_retrieval as retrieval
from services.history_retrieval import chat_windows, parse_query, rank_records


def test_explicit_context_limit_returns_localized_milestone_guidance():
    from core.localization import public_error
    from services.ai_client import ai_error_payload, context_limit_error

    response = context_limit_error(400, b'{"error":{"message":"The input token count (9000) exceeds the maximum number of tokens allowed (8192)."}}', "gemini")
    payload = ai_error_payload(response)
    assert payload["error"] == "context_length_exceeded"
    assert payload["retryable"] is False
    assert "精简里程碑" in public_error(400, payload["error"], "zh-CN")
    assert "Shorten your milestones" in public_error(400, payload["error"], "en")
    assert "マイルストーンを短く" in public_error(400, payload["error"], "ja")
    assert context_limit_error(400, '{"error":{"code":"context_length_exceeded"}}', "relay")
    assert context_limit_error(400, '{"error":{"message":"Invalid model name"}}', "gemini") is None
    assert context_limit_error(429, '{"error":{"message":"Token quota exhausted"}}', "gemini") is None


def test_gemini_context_limit_keeps_full_prompt_and_skips_retry(monkeypatch):
    from types import SimpleNamespace
    from core import model_settings
    from services import ai_client

    monkeypatch.setattr(model_settings, "load_config", lambda *a: {"active_route": "gemini"})
    monkeypatch.setattr(ai_client, "LOCAL_TEST", False)
    monkeypatch.setattr(ai_client, "get_effective_gemini_key", lambda **kw: "synthetic-key")
    monkeypatch.setattr(ai_client, "log_api_error", lambda *a, **kw: None)
    requests = []

    def reject(*args, **kwargs):
        requests.append(kwargs["json"])
        return SimpleNamespace(
            status_code=400,
            text='{"error":{"message":"The input token count exceeds the maximum number of tokens allowed."}}',
        )

    monkeypatch.setattr(ai_client.requests, "post", reject)
    prompt = "First milestone\nLast milestone"
    reply = ai_client.call_gemini([{"role": "system", "content": prompt}, {"role": "user", "content": "Hello"}])
    assert ai_client.ai_error_payload(reply)["error"] == "context_length_exceeded"
    assert len(requests) == 1
    assert requests[0]["systemInstruction"]["parts"][0]["text"] == prompt


def test_grouped_synonyms_and_dates():
    query = parse_query('{"groups":[["Munich","München"],["argument","争执"]],"start":"last time"}')
    assert query.start is None
    day = date(2026, 11, 25)
    assert rank_records([
        ("Munich München", day, "one concept"),
        ("Munich argument", day, "english"),
        ("München 争执", day, "mixed"),
    ], query) == ["english", "mixed"]
    query = parse_query('{"groups":[],"start":"2026-11-25","end":"2026-11-25"}')
    assert query.contains(day)
    assert not query.contains(date(2026, 11, 24))


def test_windows_exclude_recent_and_merge_overlaps(tmp_path):
    path = tmp_path / "chat.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, role, content, timestamp)")
        connection.executemany("INSERT INTO messages VALUES (?, ?, ?, ?)", [
            (index, "user" if index % 2 else "assistant",
             f"Munich {index}" if index in (5, 9, 19, 25) else str(index),
             f"2026-11-25 12:{index:02d}:00")
            for index in range(1, 41)
        ])
    windows = list(chat_windows({None: path}, get_zone("Asia/Shanghai"), parse_query('{"groups":[["munich"]]}'),
                                loaded_ids=set(range(21, 41))))
    assert [int(content.split()[-1]) for _, window in windows for _, _, content, _ in window] == list(range(1, 21))


def test_group_window_and_neighbor_match(tmp_path):
    path = tmp_path / "group.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, role, content, timestamp)")
        db.executemany("INSERT INTO messages VALUES (?, ?, ?, ?)", [
            (i, "hero", {15: "遅刻", 16: "争执"}.get(i, str(i)), f"2026-12-02 12:{i:02d}:00")
            for i in range(1, 31)
        ])
    query = parse_query(json.dumps({"groups": [[f"late{i}" for i in range(10)] + ["遅刻"], ["争执"]]}))
    [(source, window)] = chat_windows({"other": path, "missing": tmp_path / "missing.db"},
                                      get_zone("Asia/Shanghai"), query, loaded_ids=set(range(1, 31)))
    assert source == "other" and len(window) == 21
    assert [window[i][2] for i in (0, 10, 11, -1)] == ["5", "遅刻", "争执", "25"]
    assert not (tmp_path / "missing.db").exists()


def test_budget_keeps_whole_entries_and_orders_them(monkeypatch):
    monkeypatch.setattr(retrieval, "HISTORY_BUDGET_BYTES", 40)
    earlier = datetime(2026, 11, 24, tzinfo=timezone.utc)
    later = datetime(2026, 11, 25, tzinfo=timezone.utc)
    assert retrieval.apply_history_budget([
        [(later, "new"), (later, "oversize" * 10)], [(earlier, "old")]
    ]) == [(earlier, "old"), (later, "new")]


def test_legacy_archive_can_contain_facts_absent_from_history():
    from services.prompt_builder import select_relevant_long_memory

    query = parse_query('{"groups":[["umbrella"]]}')
    old = {"2026-10-Week1": "The silver umbrella belonged to her mother"}
    selected = select_relevant_long_memory(old, ["umbrella"], "umbrella", history_query=query)
    assert "belonged to her mother" in selected[0][1]
    assert rank_records([("They walked home in the rain", date(2026, 10, 1), None)], query) == []


def test_three_localized_guides_describe_history_recall(app_client):
    for language, text in (
        ("zh-CN", "只有明确的日期或日期范围才限制额外搜索。"),
        ("ja", "追加検索の日付を絞るのは、具体的な日付や期間が示された場合です。"),
        ("en", "Only explicit dates or date ranges restrict this extra search."),
    ):
        app_client.post("/api/ui/language", json={"user_language": language})
        response = app_client.get("/guide")
        assert response.status_code == 200
        section = response.get_data(as_text=True).split('id="memory">', 1)[1].split("</section>", 1)[0]
        group_label = {"zh-CN": "群名和发言者", "ja": "グループ名と発言者", "en": "group names and speakers"}
        assert text in section and "10" in section and group_label[language] in section


def test_direct_prompt_recalls_history_and_keeps_recent_on_query_failure(accounts_client, monkeypatch):
    import app as application
    from core import user_resources, languages, utils
    from core.time_utils import beijing_now
    from core.utils import get_paths
    from services import ai_client, prompt_builder
    from services.milestones import save_diary_milestones

    monkeypatch.setattr(languages, "DATA_ROOT", str(Path(application.USERS_ROOT).parent))
    monkeypatch.setattr(utils, "USERS_ROOT", application.USERS_ROOT)
    monkeypatch.setattr(user_resources, "USERS_ROOT", application.USERS_ROOT)
    assert accounts_client.post("/api/characters/add", json={
        "id": "recall_test", "name": "Recall",
    }).status_code == 200
    path, _ = get_paths("recall_test", user_id=1)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(
            "INSERT INTO messages(role,content,timestamp) VALUES ('user', ?, ?)",
            ("Historical Munich argument marker", "2001-01-01 08:00:00"),
        )
        connection.executemany("INSERT INTO messages(role,content,timestamp) VALUES ('user', ?, ?)", [
            (f"Recent marker {i:02d}", beijing_now().strftime("%Y-%m-%d %H:%M:%S"))
            for i in range(20)
        ])
        save_diary_milestones(connection, "2001-01-02", ["Chronological milestone marker"])
    catalog = Path(application.USERS_ROOT) / "1/configs/groups.json"
    catalog.write_text(json.dumps({
        "group_a": {"name": "旅行", "members": ["recall_test"], "language": "de"},
        "group_b": {"name": "电影", "members": ["recall_test"], "language": "ko"},
        "group_c": {"name": "无关", "members": ["other"]},
    }))
    for group in ("group_a", "group_b", "group_c"):
        folder = catalog.parent.parent / "groups" / group
        folder.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(folder / "chat.db") as db:
            db.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, role, content, timestamp)")
            db.execute("INSERT INTO messages VALUES (2, 'recall_test', ?, '2001-01-01 09:00:00')",
                       (f"Munich 争执 {group}",))
    calls = []
    queries = []

    def model(*args, **kwargs):
        queries.append(args[0][0]["content"])
        calls.append(kwargs)
        return '{"groups":[["Munich","München"],["argument","争执"]]}'

    monkeypatch.setattr(ai_client, "get_model_config", lambda *a, **k: ("gemini", "fixture"))
    monkeypatch.setattr(ai_client, "call_gemini", model)
    query_text = "上次在慕尼黑吵架"
    prompt = prompt_builder.build_messages_for_chat_v2("recall_test", query_text, user_id=1)[0]["content"]
    assert len(calls) == 1 and calls[0]["user_id"] == 1
    assert "Historical Munich argument marker" in prompt
    assert '"de"' in queries[0] and '"ko"' in queries[0]
    assert "【群聊 · 旅行】【Recall】" in prompt and "【群聊 · 电影】【Recall】" in prompt
    assert "Munich 争执 group_c" not in prompt
    group_prompt = prompt_builder.build_system_prompt_v2(
        "recall_test", group_id="group_a", user_id=1, recent_messages=["recent actor line"],
        include_direct_history=True)
    assert "recent actor line" in queries[-1]
    assert "Historical Munich argument marker" in group_prompt
    assert group_prompt.count("Munich 争执 group_a") == 1
    assert "【群聊 · 旅行】【Recall】Munich 争执 group_a" in group_prompt
    assert "【群聊 · 电影】【Recall】" in group_prompt and "Munich 争执 group_c" not in group_prompt
    assert "Recent marker 00" in prompt and "Recent marker 19" in prompt
    timeline = prompt.split("【时间线 / Timeline】", 1)[1]
    assert timeline.index("Historical Munich argument marker") < timeline.index("Chronological milestone marker")
    assert timeline.index("Historical Munich argument marker") < timeline.index("Munich 争执 group_b") < timeline.index("Chronological milestone marker")
    assert timeline.index("Chronological milestone marker") < timeline.index("Recent marker 00")
    assert "[2001-01-02] 【里程碑】 Chronological milestone marker" in timeline
    monkeypatch.setattr(ai_client, "call_gemini", lambda *a, **k: "[ERROR] offline fixture")
    fallback = prompt_builder.build_messages_for_chat_v2("recall_test", query_text, user_id=1)[0]["content"]
    assert "Historical Munich argument marker" not in fallback
    assert "Recent marker 00" in fallback and "Recent marker 19" in fallback

def test_tight_budget_prioritizes_hits_across_chats(monkeypatch):
    stamp = datetime(2026, 12, 25, tzinfo=timezone.utc)
    def window(hit):
        return [(stamp, retrieval.ChatWindow([("chat", text, stamp) for text in ("abc", hit, "xyz")],
                                             [1, 0, 1]))]

    monkeypatch.setattr(retrieval, "HISTORY_BUDGET_BYTES", 38)
    selected = retrieval.apply_history_budget([window("one"), window("two")],
                                               render=lambda events: "".join(e[1] for e in events))
    assert [event[1] for _, events in selected for event in events] == ["one", "two"]
