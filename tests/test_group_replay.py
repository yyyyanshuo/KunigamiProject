"""Synthetic route replay tests. Run in Saki's isolated test environment."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
from unittest.mock import patch

from flask import Flask, jsonify
from core.runtime import LOCAL_TEST, DATA_ROOT
from blueprints import group
from services import chat_generation


def test_group_replay():
    assert LOCAL_TEST
    with tempfile.TemporaryDirectory(dir=DATA_ROOT) as temp:
        path = Path(temp) / "group.db"
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,role,content,timestamp)")
        app = Flask(__name__)
        app.testing = True
        app.register_blueprint(group.group_bp)
        entered, release = threading.Event(), threading.Event()
        calls = []

        def send(route, **extra):
            with app.test_client() as client:
                return client.post("/api/group/demo/" + route, json=dict(message="hello", **extra))

        def run(group_id, data):
            mid = data["user_message_id"]
            calls.append(mid)
            if mid == 1:
                entered.set()
                assert release.wait(15)
                return jsonify(replies=[{"id": 2}, {"id": 3}])
            if mid == 2 and not data.get("retry_generation"):
                return jsonify(error="provider"), 502
            if mid == 3:
                with closing(chat_generation.connect(path)) as db, db:
                    chat_generation.finish(db, mid, "done", 42)
                return jsonify(error="provider", partial=True), 502
            if mid == 4:
                raise RuntimeError("interrupted")
            return jsonify(replies=[])

        with patch.multiple(group, get_current_user_id=lambda: 7,
                            ensure_group_chat_storage=lambda *a, **kw: (temp, str(path)),
                            _run_group_chat=run):
            key = "a" * 32
            with ThreadPoolExecutor(10) as pool:
                assert list(pool.map(lambda _: send("messages", request_id=key).json["user_id"], range(10))) == [1]*10
                assert send("messages", request_id="bad").status_code == 400
                assert app.test_client().post("/api/group/demo/messages",
                    json=dict(message="changed", request_id=key)).status_code == 409
                task = pool.submit(send, "chat", user_message_id=1)
                assert entered.wait(10)
                try:
                    assert list(pool.map(lambda _: send("chat", user_message_id=1).json["error"],
                                         range(9))) == ["generation_busy"]*9
                finally:
                    release.set()
                assert len(task.result().json["replies"]) == 2
            assert send("chat", user_message_id=1).json["replayed"]
            for mid in (2, 3, 4):
                assert send("messages", request_id=str(mid)*32).json["user_id"] == mid
            assert send("chat", user_message_id=2).status_code == 502
            assert send("chat", user_message_id=2).json["error"] == "generation_failed"
            assert send("chat", user_message_id=2, retry_generation=True).status_code == 200
            assert send("chat", user_message_id=3).json["partial"]
            assert send("chat", user_message_id=3, retry_generation=True).json["replayed"]
            try:
                send("chat", user_message_id=4)
            except RuntimeError as exc:
                assert str(exc) == "interrupted"
            assert send("chat", user_message_id=4, retry_generation=True).json["error"] == "generation_unconfirmed"
            assert calls == [1, 2, 2, 3, 4]


if __name__ == "__main__":
    test_group_replay()
    print("GROUP_REPLAY_OK")
