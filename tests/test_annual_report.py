"""Annual report statistics over synthetic, isolated account data."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import pytest

import core.user_resources
from services import annual_report

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def _messages(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            "CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, "
            "content TEXT NOT NULL, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.executemany("INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)", rows)
        conn.commit()


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def account(tmp_path, monkeypatch):
    users_root = tmp_path / "users"
    users_db = tmp_path / "users.db"
    monkeypatch.setattr(annual_report, "USERS_ROOT", str(users_root))
    monkeypatch.setattr(annual_report, "USERS_DB", str(users_db))
    monkeypatch.setattr(core.user_resources, "USERS_ROOT", str(users_root))
    with closing(sqlite3.connect(users_db)) as conn:
        conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, display_name TEXT, created_at TEXT)")
        conn.execute("INSERT INTO users VALUES (1, 'Synthetic', '2026-03-01T09:00:00')")
        conn.commit()
    home = users_root / "1"
    _write(home / "configs/user_settings.json", {"timezone": "America/New_York", "current_user_name": "测试用户"})
    _write(home / "configs/characters.json", {
        "kaiser": {"name": "Kaiser", "remark": "凯撒", "avatar": "/static/default_avatar.png"},
        "rin": {"name": "Rin", "avatar": "/static/default_avatar.png"},
        "never": {"name": "Never chatted"},
    })
    _write(home / "configs/groups.json", {"g1": {"name": "测试群", "members": ["kaiser", "rin", "user"]}})

    kaiser = [
        # Beijing Jan 1 10:00 is still Dec 31 2025 in New York: excluded.
        ("user", "去年的话", "2026-01-01 10:00:00"),
        # Beijing Jan 1 2027 10:00 is Dec 31 2026 21:00 in New York: included.
        ("user", "今年最后一句", "2027-01-01 10:00:00"),
        ("user", "晚安", "2026-06-01 22:00:00"),
        ("assistant", "晚安/[tickle_user]", "2026-06-01 22:01:00"),
        ("user", "晚安！", "2026-06-02 22:00:00"),
        ("assistant", "[TRANSFER_ACCEPTED:100€|咖啡]", "2026-06-02 22:01:00"),
        ("user", "晚安", "2026-06-03 22:00:00"),
        ("assistant", "[TRANSFER_ACCEPTED:100€|蛋糕]/[tickle_user]", "2026-06-03 22:01:00"),
        ("assistant", "[TRANSFER:50元]", "2026-06-03 22:02:00"),
        ("assistant", "[TRANSFER_RETURNED:999€]", "2026-06-03 22:03:00"),
        ("user", "[TRANSFER:20€|回礼]", "2026-06-04 09:00:00"),
        ("user", "[STICKER]official:dog:OK.gif", "2026-06-04 09:01:00"),
        ("user", "好/[STICKER]official:dog:OK.gif", "2026-06-20 09:02:00"),
        ("system", "not a chat message", "2026-06-20 09:03:00"),
    ]
    _messages(home / "characters/kaiser/chat.db", kaiser)
    with closing(sqlite3.connect(home / "characters/kaiser/chat.db")) as conn:
        conn.execute("CREATE TABLE milestones (id INTEGER PRIMARY KEY, day TEXT, content TEXT)")
        conn.executemany("INSERT INTO milestones (day, content) VALUES (?, ?)",
                         [("2026-06-01", "第一次说晚安"), ("2026-11-30", "一起看雪"), ("2025-12-01", "去年")])
        conn.commit()
    _messages(home / "characters/rin/chat.db", [
        ("user", "[tickle]", "2026-03-10 15:00:00"),
        ("assistant", "别拍", "2026-03-10 15:00:05"),
        ("user", "比赛加油", "2026-04-20 15:00:00"),
    ])
    _messages(home / "groups/g1/chat.db", [
        ("user", "大家好", "2026-07-01 12:00:00"),
        ("kaiser", "嗯", "2026-07-01 12:00:10"),
        ("rin", "哼", "2026-07-01 12:00:20"),
        ("kaiser", "[TRANSFER:8€]", "2026-07-01 12:00:30"),
        ("system", "notice", "2026-07-01 12:00:40"),
    ])
    (home / "voice_calls").mkdir(parents=True)
    with closing(sqlite3.connect(home / "voice_calls/calls.db")) as conn:
        conn.execute("CREATE TABLE voice_calls (call_id TEXT, char_id TEXT, initiator TEXT, status TEXT, "
                     "created_at TEXT, answered_at TEXT, ended_at TEXT)")
        conn.executemany("INSERT INTO voice_calls VALUES (?, ?, ?, 'ended', ?, ?, ?)", [
            ("c1", "kaiser", "assistant", "2026-08-01T12:00:00+00:00", "2026-08-01T12:00:05+00:00", "2026-08-01T12:10:05+00:00"),
            ("c2", "kaiser", "user", "2026-08-02T12:00:00+00:00", None, "2026-08-02T12:00:30+00:00"),
            ("c3", "rin", "user", "2025-08-02T12:00:00+00:00", "2025-08-02T12:00:05+00:00", "2025-08-02T13:00:00+00:00"),
        ])
        conn.commit()
    _write(home / "configs/moments_data.json", [
        {"char_id": "user", "content": "今天下雪了", "timestamp": "2026-11-30 20:00:00",
         "likers": [{"liker_id": "kaiser"}, {"liker_id": "rin"}],
         "comments": [{"commenter_id": "kaiser", "content": "冷"}], "blocked_character_ids": ["rin"]},
        {"char_id": "rin", "content": "训练", "timestamp": "2026-10-01 08:00:00", "likers": [], "comments": []},
        {"char_id": "rin", "content": "去年", "timestamp": "2025-10-01 08:00:00", "likers": [], "comments": []},
    ])
    return home


def test_report_counts_follow_account_timezone_and_owned_data(account):
    report = annual_report.build_report(1, 2026, now=NOW, include_keywords=False)
    overview = report["overview"]

    assert report["meta"]["timezone"] == "America/New_York"
    # 12 Kaiser rows in the New York year (one excluded, system skipped) + 3 Rin rows.
    assert overview["private_messages"] == 15
    assert overview["group_messages"] == 4
    assert overview["messages"] == 19
    assert overview["characters_met"] == 2
    assert [c["id"] for c in report["top_characters"]] == ["kaiser", "rin"]
    assert report["top_characters"][0]["name"] == "凯撒"
    assert report["months"]["items"][5]["top"]["id"] == "kaiser"
    assert report["months"]["items"][2]["top"]["id"] == "rin"
    assert report["months"]["items"][0]["top"] is None
    assert report["months"]["champion_changes"] == 1  # rin (Mar, Apr) -> kaiser (Jun, Dec)
    first = overview["first_message"]
    assert first["target"]["id"] == "rin" and first["date"] == "2026-03-10"
    assert report["time"]["calendar"][-1] == 1  # Dec 31 local
    assert report["user"] == {"name": "测试用户", "joined": {"date": "2026-02-28", "days": 287}}


def test_special_messages_calls_and_moments(account):
    report = annual_report.build_report(1, 2026, now=NOW, include_keywords=False)

    transfers = report["transfers"]
    assert transfers["most_generous"]["id"] == "kaiser"
    assert transfers["most_generous"]["count"] == 4  # includes the group transfer
    received = {row["currency"]: row for row in transfers["received"]}
    # Currencies are never added together; the returned transfer is ignored.
    assert received["€"]["amount"] == "208" and received["€"]["count"] == 3
    assert received["元"]["amount"] == "50"
    assert received["€"]["largest"]["amount"] == "100"
    assert transfers["sent"] == [{"currency": "€", "amount": "20", "count": 1}]

    interactions = report["interactions"]
    assert interactions["tickled_by"]["id"] == "kaiser" and interactions["tickled_by"]["count"] == 2
    assert interactions["user_tickled"]["id"] == "rin"
    calls = interactions["calls"]
    assert calls["total"] == 2 and calls["connected"] == 1 and calls["seconds"] == 600
    assert calls["longest"]["id"] == "kaiser"

    words = report["words"]
    assert words["sticker"] == {"path": "official:dog:OK.gif", "count": 2}
    assert words["phrases"][0] == {"text": "晚安", "count": 3}

    groups = report["groups"]
    assert groups["chatterbox"]["id"] == "kaiser"
    assert groups["best_pair"]["exchanges"] == 2
    assert {m["id"] for m in groups["best_pair"]["members"]} == {"kaiser", "rin"}

    moments = report["moments"]
    assert moments["user_posts"] == 1 and moments["character_posts"] == 1
    assert moments["likes_on_user_posts"] == 2
    assert moments["posts_with_hidden_characters"] == 1
    assert moments["popular_post"]["excerpt"] == "今天下雪了"
    assert report["milestones"]["total"] == 2


def test_report_never_writes_chat_data(account):
    paths = sorted(account.rglob("*.db"))
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    annual_report.refresh_report(1, 2026, now=NOW, include_keywords=False)
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths} == before
    assert not (account / "characters/never/chat.db").exists()
    assert sorted(account.rglob("*.db")) == paths


def test_keywords_are_counted_per_language(account):
    report = annual_report.build_report(1, 2026, now=NOW, include_keywords=True)
    words = {item["word"] for item in report["words"]["keywords"]}
    assert "比赛" in words
    assert report["meta"]["keywords_ready"] is True


def test_nightly_refresh_freezes_after_year_end(account, monkeypatch):
    import core.context
    monkeypatch.setattr(core.context, "list_all_user_ids", lambda: [1])
    monkeypatch.setattr(core.context, "set_background_user", lambda user_id: None)

    assert annual_report.run_nightly_refresh(now=NOW) == {"refreshed": 1, "skipped": 0, "failed": 0}
    assert annual_report.load_report(1, 2026)["meta"]["final"] is False
    after = datetime(2027, 1, 1, 20, 30, tzinfo=timezone.utc)
    assert annual_report.run_nightly_refresh(now=after)["refreshed"] == 1
    assert annual_report.load_report(1, 2026)["meta"]["final"] is True
    assert annual_report.run_nightly_refresh(now=after) == {"refreshed": 0, "skipped": 1, "failed": 0}


def test_entry_window(monkeypatch):
    monkeypatch.delenv("ANNUAL_REPORT_ENTRY_START", raising=False)
    monkeypatch.delenv("ANNUAL_REPORT_ENTRY_END", raising=False)
    monkeypatch.setenv("ANNUAL_REPORT_YEAR", "2026")
    assert not annual_report.entry_visible(datetime(2026, 11, 30, 15, 59, tzinfo=timezone.utc))
    assert annual_report.entry_visible(datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc))
    assert not annual_report.entry_visible(datetime(2027, 1, 31, 16, 0, tzinfo=timezone.utc))


def test_api_returns_only_the_signed_in_account(accounts_client, tmp_path, monkeypatch):
    users_root = tmp_path / "users"
    monkeypatch.setattr(annual_report, "USERS_ROOT", str(users_root))
    monkeypatch.setattr(core.user_resources, "USERS_ROOT", str(users_root))
    monkeypatch.setattr(annual_report, "USERS_DB", str(tmp_path / "users.db"))
    for uid, count in ((1, 2), (2, 5)):
        _write(users_root / str(uid) / "configs/characters.json", {"c": {"name": "C"}})
        _messages(users_root / str(uid) / "characters/c/chat.db",
                  [("user", "hi", "2026-05-01 10:00:00")] * count)

    response = accounts_client.get("/api/annual-report")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    report = response.get_json()["report"]
    assert report["overview"]["messages"] == 2
    # The web request never runs keyword tokenization; the nightly job does.
    assert report["meta"]["keywords_ready"] is False and report["words"]["keywords"] is None
    assert (users_root / "1/annual_report/2026.json").is_file()
    assert not (users_root / "2/annual_report").exists()
    assert accounts_client.get("/api/annual-report?year=2025").status_code == 404

    with accounts_client.session_transaction() as sess:
        sess.clear()
    assert accounts_client.get("/api/annual-report").status_code == 401


def test_entry_script_is_injected_only_where_useful(accounts_client, tmp_path, monkeypatch):
    monkeypatch.setenv("ANNUAL_REPORT_ENTRY_START", "2026-01-01T00:00:00+08:00")
    monkeypatch.setenv("ANNUAL_REPORT_ENTRY_END", "2099-01-01T00:00:00+08:00")
    monkeypatch.setenv("ANNUAL_REPORT_YEAR", "2026")
    users_root = tmp_path / "users"
    monkeypatch.setattr(annual_report, "USERS_ROOT", str(users_root))
    monkeypatch.setattr(core.user_resources, "USERS_ROOT", str(users_root))
    # Inside the window, but this account's report has not been computed yet.
    assert b"annual-report-entry.js" not in accounts_client.get("/guide").data
    _write(users_root / "1/annual_report/2026.json", {"meta": {"version": annual_report.REPORT_VERSION, "year": 2026}})
    assert b"annual-report-entry.js" in accounts_client.get("/guide").data
    page = accounts_client.get("/annual-report")
    assert page.status_code == 200
    assert b"annual-report-entry.js" not in page.data
    assert b"/static/annual-report.js" in page.data
    monkeypatch.setenv("ANNUAL_REPORT_ENTRY_END", "2026-01-02T00:00:00+08:00")
    assert b"annual-report-entry.js" not in accounts_client.get("/guide").data


def test_entry_waits_for_a_usable_report(tmp_path, monkeypatch):
    monkeypatch.setattr(annual_report, "USERS_ROOT", str(tmp_path / "users"))
    monkeypatch.setattr(core.user_resources, "USERS_ROOT", str(tmp_path / "users"))
    monkeypatch.setenv("ANNUAL_REPORT_YEAR", "2026")
    inside = datetime(2026, 12, 11, 4, 0, tzinfo=timezone.utc)
    assert not annual_report.entry_ready(1, inside)
    path = tmp_path / "users/1/annual_report/2026.json"
    _write(path, {"meta": {"version": annual_report.REPORT_VERSION}})
    assert annual_report.entry_ready(1, inside) and annual_report.entry_ready("1", inside)
    assert not annual_report.entry_ready(1, datetime(2026, 11, 1, tzinfo=timezone.utc))
    assert not annual_report.entry_ready(None, inside) and not annual_report.entry_ready("x", inside)
    # A cache from an older report format is recomputed before the entry shows again.
    _write(path, {"meta": {"version": "old-format"}})
    assert not annual_report.entry_ready(1, inside)


def test_preview_accounts_are_computed_at_start(account, monkeypatch):
    import core.context
    monkeypatch.setattr(core.context, "list_all_user_ids", lambda: [1, 2])
    monkeypatch.setattr(core.context, "set_background_user", lambda user_id: None)
    monkeypatch.delenv("ANNUAL_REPORT_PREVIEW_USERS", raising=False)
    assert annual_report.preview_user_ids() == [1]
    monkeypatch.setenv("ANNUAL_REPORT_PREVIEW_USERS", " 1, 0, x, 1, 9 ")
    assert annual_report.preview_user_ids() == [1, 9]

    assert annual_report.run_preview_refresh(now=NOW) == {"refreshed": 1, "skipped": 0, "failed": 0}
    assert annual_report.report_ready(1, 2026)
    assert annual_report.load_report(1, 2026)["meta"]["keywords_ready"] is True
    # Account 2 waits for the night; account 9 does not exist and gets no folder.
    assert not annual_report.report_ready(2, 2026)
    assert not os.path.exists(os.path.join(annual_report.USERS_ROOT, "9"))
