"""Inspect the actual summary requests using an isolated data root and a stub model."""
import os
import secrets
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import dotenv

sys.path.insert(0, str(Path.cwd()))
dotenv.load_dotenv = lambda *args, **kwargs: False
with tempfile.TemporaryDirectory(prefix="saki-memory-probe-", dir="/tmp") as data:
    os.environ.update(SAKI_LOCAL_TEST="true", KUNIGAMI_ENV="test", SAKI_DATA_ROOT=data,
                      FLASK_SECRET_KEY=secrets.token_urlsafe(48))
    from services import memory

    checks = {
        "zh": ("逐字引用必要的短句", "不要描写或推断心理变化", "优先保留有依据且会影响后续行为的心理变化"),
        "ja": ("必要な短い部分を原文どおりに引用", "心理の変化、動機、関係に対する感情を描写・推測しません", "今後の行動に影響する心理変化を優先"),
        "en": ("shortest necessary verbatim quote", "Do not describe or infer psychological changes", "prioritize supported psychological changes"),
    }
    source = '10:30 Alex said, "I will meet you at six on Friday."'
    with patch.object(memory, "get_model_config", return_value=("relay", "test")), patch.object(
        memory, "call_openrouter", return_value='{"events":[{"time":"10:30","event":"Friday meeting"}]}'
    ) as model:
        for lang, (quote, objective, medium) in checks.items():
            for kind in ("short", "group_log"):
                assert memory.call_ai_to_summarize(source, kind, char_id="test", language=lang)
                system, user = model.call_args.args[0]
                assert quote in system["content"] and objective in system["content"]
                assert medium not in system["content"] and "Asia/Shanghai" in system["content"]
                assert user["content"] == "<memory_source>\n" + source + "\n</memory_source>"
            assert medium in memory.get_memory_summary_prompt("medium", char_id="test", lang=lang)
    print("PASS: six localized short-summary requests and three medium-summary controls")
