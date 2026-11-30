from datetime import date
from pathlib import Path

from core.utils import get_paths
from services import prompt_builder
from services.memory_store import atomic_write_json


def test_owned_archive_stays_readable_and_unchanged_after_freeze(accounts_client, monkeypatch):
    import app as application
    from core import user_resources

    monkeypatch.setattr(user_resources, "USERS_ROOT", application.USERS_ROOT)
    client = accounts_client
    created = client.post("/api/characters/add", json={"id": "archive_test", "name": "Archive"})
    assert created.status_code == 200, created.json
    _, prompts = get_paths("archive_test", user_id=1)
    archive = Path(prompts) / "4_memory_long.json"
    old = {"2026-11-Week2": "The silver umbrella belonged to her mother"}
    atomic_write_json(str(archive), old)
    original = archive.read_bytes()
    url = "/api/archive_test"
    monkeypatch.delenv("SAKI_LONG_MEMORY_FROZEN_SINCE", raising=False)
    assert client.get(url + "/prompts_data").json["_long_frozen_since"] is None
    assert old["2026-11-Week2"] in prompt_builder.build_system_prompt_v2("archive_test", user_id=1)

    monkeypatch.setenv("SAKI_LONG_MEMORY_FROZEN_SINCE", date(2026, 11, 26).isoformat())
    visible = client.get(url + "/prompts_data").json
    assert visible["_long_frozen_since"] == "2026-11-26"
    assert visible["long"] == old
    assert visible["_long_archive_available"] is True
    download_path = url + "/memory/long/download"
    with client.get(download_path) as download:
        assert download.status_code == 200
        assert download.data == original
        assert "attachment;" in download.headers["Content-Disposition"]
        assert "archive_test-4_memory_long.json" in download.headers["Content-Disposition"]
        assert download.cache_control.private and download.cache_control.no_store
    other_client = application.app.test_client()
    assert other_client.get(download_path).status_code == 401
    with other_client.session_transaction() as session:
        session.update(user_id=2, auth_version=1, logged_in=True)
    assert other_client.get(download_path).status_code == 404
    assert client.get("/api/missing_role/memory/long/download").status_code == 404
    assert client.post(url + "/memory/regenerate_long", json={"week_key": "2026-11-Week2"}).status_code == 409
    assert client.post(url + "/save_prompt", json={"key": "long", "content": {}}).status_code == 409
    assert old["2026-11-Week2"] not in prompt_builder.build_system_prompt_v2("archive_test", user_id=1)
    assert old["2026-11-Week2"] not in prompt_builder.build_system_prompt("archive_test", user_id=1)
    assert archive.read_bytes() == original

    milestone = client.post(url + "/memory/milestones", json={
        "action": "add", "owner": "1", "day": "2026-11-10", "content": old["2026-11-Week2"],
    })
    assert milestone.status_code == 200
    assert old["2026-11-Week2"] in prompt_builder.build_system_prompt_v2("archive_test", user_id=1)
    monkeypatch.delenv("SAKI_LONG_MEMORY_FROZEN_SINCE")
    assert client.get(url + "/prompts_data").json["_long_frozen_since"] is None
    assert prompt_builder.extract_long_memory_with_timeline_ts("archive_test", user_id=1)


def test_frozen_archive_guide_renders_in_all_languages(app_client, monkeypatch):
    monkeypatch.setenv("SAKI_LONG_MEMORY_FROZEN_SINCE", "2026-11-26")
    for language, weekly in (
        ("zh-CN", "每周一北京时间"),
        ("ja", "毎週月曜"),
        ("en", "Every Monday at"),
    ):
        app_client.post("/api/ui/language", json={"user_language": language})
        response = app_client.get("/guide")
        assert response.status_code == 200
        section = response.get_data(as_text=True).split('id="memory">', 1)[1].split("</section>", 1)[0]
        assert "2026-11-26" in section
        assert weekly not in section
