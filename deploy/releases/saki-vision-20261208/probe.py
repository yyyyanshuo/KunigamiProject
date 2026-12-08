"""Offline release probe for both image upload endpoints."""
import io
import os
import secrets
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import dotenv
from PIL import Image
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path.cwd()))
dotenv.load_dotenv = lambda *args, **kwargs: False


def image_file():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format="PNG")
    buf.seek(0)
    return buf, "sample.png"


with tempfile.TemporaryDirectory(prefix="saki-vision-probe-", dir="/tmp") as data:
    os.environ.update(SAKI_LOCAL_TEST="true", KUNIGAMI_ENV="test", SAKI_DATA_ROOT=data,
                      FLASK_SECRET_KEY=secrets.token_urlsafe(48))
    from app import app
    from blueprints.auth import init_user_workspace
    from core.config import USERS_DB
    from core.legal import record_current_legal_consents
    from core.time_utils import beijing_now
    from services import model_provider as provider
    import requests

    email, password = "vision@saki.invalid", "synthetic-vision-test"
    with sqlite3.connect(USERS_DB) as db:
        db.execute("INSERT INTO users(email,password_hash,display_name,created_at) VALUES (?,?,?,?)",
                   (email, generate_password_hash(password), "Test", beijing_now().isoformat()))
        record_current_legal_consents(db, 1)
    init_user_workspace(1)
    from core.localization import save_ui_language
    save_ui_language(1, "en")
    client = app.test_client()
    assert client.post("/api/login", json={"username": email, "password": password}).status_code == 200
    def upload():
        return client.post("/api/vision/upload", data={"file": image_file()}, headers={"Accept-Language":"en"})

    with patch.object(provider, "LOCAL_TEST", False), patch.object(provider, "connection", return_value=(
            "custom", "openai_chat", "https://example.invalid", "fake")):
        for upstream, expected in [(200, 200), (429, 429), (401, 502), (404, 422), (503, 502)]:
            response = MagicMock()
            response.__enter__.return_value = response
            response.status_code = upstream
            response.headers = {}
            response.iter_content.return_value = [b'{"choices":[{"message":{"content":"blue square"}}]}']
            with patch.object(provider, "_model_response", return_value=response) as send:
                result = upload()
                assert send.called and result.status_code == expected, (upstream, result.json)
                if upstream == 200:
                    assert result.json["description"] == "blue square"
                else:
                    assert result.json["code"] == "vision_failed"
                    if upstream == 429:
                        assert "Too many image recognition requests" in result.json["error"], result.json
        with patch.object(provider, "_model_response", side_effect=requests.Timeout):
            assert upload().status_code == 504
    def post(file):
        return client.post("/api/moments/post", data={"content": "probe", "images": file})
    invalid = post((io.BytesIO(b"invalid"), "invalid.png"))
    assert (invalid.status_code, invalid.json["code"], invalid.json["image_index"]) == (400, "image_processing_failed", 0)
    with patch("cos_utils.upload_to_cos", return_value=None):
        failure = post(image_file())
        assert (failure.status_code, failure.json["code"], failure.json["image_index"]) == (503, "image_storage_failed", 0)
    for lang, marker in [("zh-CN", "识图提示请求过于频繁"), ("ja", "画像認識が回数制限"), ("en", "If image recognition is rate limited")]:
        page = app.test_client().get("/guide", headers={"Accept-Language": lang})
        assert page.status_code == 200 and marker in page.get_data(as_text=True)
    print("PASS vision success, rate, access, model, upstream failure, timeout, decode, storage, three guides")
