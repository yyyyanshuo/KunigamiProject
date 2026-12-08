"""Inspect installed relationship graph prompts using an isolated data root and a stub model."""
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import dotenv

sys.path.insert(0, str(Path.cwd()))
dotenv.load_dotenv = lambda *args, **kwargs: False

with tempfile.TemporaryDirectory(prefix="saki-rel-probe-", dir="/tmp") as data:
    os.environ.update(
        SAKI_LOCAL_TEST="true",
        KUNIGAMI_ENV="test",
        SAKI_DATA_ROOT=data,
        FLASK_SECRET_KEY=secrets.token_urlsafe(48),
    )
    import app as app_module
    import blueprints.chat as chat
    from core.generation_prompts import relationship_prompt

    cfg_dir = Path(data) / "users" / "7" / "configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "characters.json").write_text(
        json.dumps({"hero": {"name": "主角"}, "isagi": {"name": "洁世一"}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (cfg_dir / "user_settings.json").write_text(
        json.dumps({"current_user_name": "测试旅人", "user_language": "zh-CN"}, ensure_ascii=False),
        encoding="utf-8",
    )
    for cid in ("hero", "isagi"):
        pdir = Path(data) / "users" / "7" / "characters" / cid / "prompts"
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "2_relationship.json").write_text("{}", encoding="utf-8")

    with patch.object(chat, "get_current_user_id", return_value=7), \
         patch.object(app_module, "get_current_user_id", return_value=7), \
         patch("core.context.get_current_user_id", return_value=7):
        with app_module.app.test_request_context(json={"perspective": "normal", "current_graph": {}}):
            normal_prompt = chat.copy_relationship_prompt("hero").get_json()["prompt"]
        assert "测试旅人" in normal_prompt and "不认识的人不用写关系" in normal_prompt

        with app_module.app.test_request_context(json={"perspective": "reverse", "current_graph": {}}):
            reverse_prompt = chat.copy_relationship_prompt("hero").get_json()["prompt"]
        assert "测试旅人" not in reverse_prompt and "不认识的人不用写关系" in reverse_prompt

        for loc, unk_n, unk_r in (
            ("zh-CN", "不认识的人不用写关系", "不认识的人不用写关系"),
            ("en", "Do not write a relationship for anyone they do not know.", "Do not write a relationship for anyone who does not know the target character."),
            ("ja", "面識のない人物との関係は書かないでください。", "対象キャラクターと面識のない人物との関係は書かないでください。"),
        ):
            assert unk_n in relationship_prompt("Alpha", [{"name": "测试旅人", "type": "user"}], {}, "normal", loc, "zh-CN")
            assert unk_r in relationship_prompt("Alpha", [{"id": "b", "name": "Beta", "output_language": "en"}], {}, "reverse", loc, "zh-CN")

        with patch.object(chat, "get_model_config", return_value=("relay", "test")), \
             patch.object(chat, "call_openrouter", return_value="{}") as rev_model:
            with app_module.app.test_request_context(json={"source_character_ids": ["isagi"], "current_relationships": {}}):
                rev_res = chat.ai_generate_relationship_reverse("hero").get_json()
            assert rev_res["status"] == "success" and rev_res["graph"] == {}
            assert "不认识的人不用写关系" in rev_model.call_args.args[0][0]["content"]

        with patch.object(app_module, "get_model_config", return_value=("relay", "test")), \
             patch.object(app_module, "call_openrouter", return_value='{"测试旅人":{"role":"同学","score":3,"description":"熟人"}}') as norm_model:
            with app_module.app.test_request_context(json={"char_id": "hero", "name": "主角", "tags": "校园", "current_graph": "{}"}):
                norm_res = app_module.api_memory_ai_complete_relation().get_json()
            assert norm_res["status"] == "success" and norm_res["graph"]["测试旅人"]["role"] == "同学"
            norm_prompt = norm_model.call_args.args[0][0]["content"]
            assert "测试旅人" in norm_prompt and "不认识的人不用写关系" in norm_prompt

    print("PASS: copy/AI relationship prompts (normal+user, reverse, 3 locales) and empty-graph handling")
