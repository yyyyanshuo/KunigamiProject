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

with tempfile.TemporaryDirectory(prefix="saki-recall-probe-", dir="/tmp") as isolated:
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

    email = "release-recall-translation@saki.invalid"
    password = "synthetic-release-recall-translation-only"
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
    assert "if (group.classList.contains('has-recall')) return group;" in page
    for target in ("translationTarget(userGroup)", "translationTarget(group) || wrapper", "const target = translationTarget(group);"):
        assert target in page
    assert ".message-group.has-recall { flex-direction: column; }" in page
    print("PASS installed chat page renders the group-level translation target for send, click and history")
