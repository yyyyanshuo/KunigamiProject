"""Exercise installed code against isolated synthetic data."""
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile

import dotenv

sys.path.insert(0, str(Path.cwd()))
dotenv.load_dotenv = lambda *args, **kwargs: False

with tempfile.TemporaryDirectory(prefix="saki-lyrics-probe-", dir="/tmp") as isolated:
    os.environ.update(
        SAKI_LOCAL_TEST="true",
        KUNIGAMI_ENV="test",
        SAKI_DATA_ROOT=isolated,
        FLASK_SECRET_KEY=secrets.token_urlsafe(48),
    )
    from app import app
    from blueprints.auth import init_user_workspace
    from core.config import USERS_DB
    from core.legal import record_current_legal_consents
    from core.time_utils import beijing_now
    from werkzeug.security import generate_password_hash

    email = "release-qq-lyrics@saki.invalid"
    password = "synthetic-release-qq-lyrics-only"
    with sqlite3.connect(USERS_DB) as connection:
        connection.execute(
            "INSERT INTO users(email,password_hash,display_name,created_at) VALUES (?,?,?,?)",
            (email, generate_password_hash(password), "Release test", beijing_now().isoformat()),
        )
        record_current_legal_consents(connection, 1)
    init_user_workspace(1)
    client = app.test_client()
    assert client.post("/api/login", json={"username": email, "password": password}).status_code == 200
    assert client.post("/api/characters/add", json={"id": "smoke", "name": "Smoke"}).status_code == 200
    response = client.get("/chat/smoke")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "正在获取歌词…" in page and "music_lyrics_unavailable" in page
    from services import qq_music
    from unittest.mock import patch
    assert client.post("/api/characters/add", json={"id":"smoke_two","name":"Smoke Two"}).status_code == 200
    assert client.post("/api/groups/add", json={"id":"smoke_group","name":"Smoke","members":["smoke","smoke_two"]}).status_code == 200
    for i, path in enumerate(("/api/smoke", "/api/group/smoke_group")):
        url = f"https://c6.y.qq.com/base/fcgi-bin/u?__=Smoke{i}"
        data = {"message":"Smoke《Song》" + url + " @QQ音乐"}
        before = client.get(path + "/history").json["messages"]
        with patch.object(qq_music, "resolve_songmid", side_effect=ValueError()), patch.object(qq_music, "enqueue_browser_extraction", return_value=False):
            response = client.post(path + "/messages", json=data)
            assert response.status_code == 422 and response.json["error"] == "music_lyrics_unavailable"
        assert client.get(path + "/history").json["messages"] == before
        with patch.object(qq_music, "resolve_songmid", return_value="0039MnYb0qxYhV"), patch.object(qq_music, "fetch_lyric_http", return_value="Synthetic lyric"):
            assert client.post(path + "/messages", json=data).status_code == 201
        message = client.get(path + "/history").json["messages"][-1]["raw_content"]
        qq_music.save_share(url, status="failed")
        assert "Synthetic lyric" in qq_music.music_share_for_ai(message)
    print("PASS installed private and group send gates, stored lyrics and character context")
