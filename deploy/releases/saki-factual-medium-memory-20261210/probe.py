"""Inspect the live medium-term summary requests with an isolated root and stub model."""
import os
import secrets
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import dotenv

sys.path.insert(0, str(Path.cwd()))
dotenv.load_dotenv = lambda *args, **kwargs: False
with tempfile.TemporaryDirectory(prefix="saki-medium-probe-", dir="/tmp") as data:
    os.environ.update(SAKI_LOCAL_TEST="true", KUNIGAMI_ENV="test", SAKI_DATA_ROOT=data,
                      FLASK_SECRET_KEY=secrets.token_urlsafe(48))
    from services import memory

    checks = {
        "zh": (
            "只记录资料明示的人物、行动、决定、承诺、条件、结果和未完成事项",
            "不得推断或整理心理变化、动机和关系感受",
            "压缩时优先保留重要决定、约定、关系边界",
            ("【心理变化】", "更新后的预期", "心理线索"),
        ),
        "en": (
            "Record only people, actions, decisions, commitments, conditions, outcomes",
            "Do not infer or organize psychological changes, motives, or feelings about relationships",
            "prioritize important decisions, commitments, relationship boundaries",
            ("updated expectation", "psychological cues", "event interpretation"),
        ),
        "ja": (
            "資料に明示された人物、行動、決定、約束、条件、結果、未解決事項だけを記録",
            "心理の変化、動機、関係に対する感情を推測・整理せず",
            "重要な決定、約束、関係の境界",
            ("心理的手掛かり", "更新された期待"),
        ),
    }
    source = "10:30 Alex 说周五六点见面；21:00 两人确认周末一起看电影。"
    with patch.object(memory, "get_model_config", return_value=("relay", "test")), patch.object(
        memory, "call_openrouter", return_value="上午约好周五见，晚上确认周末看电影。"
    ) as model:
        for lang, (facts, no_psych, priority, stale) in checks.items():
            assert memory.call_ai_to_summarize(source, "medium", char_id="test", language=lang)
            system, user = model.call_args.args[0]
            prompt = system["content"]
            assert facts in prompt and no_psych in prompt, lang
            assert all(word not in prompt for word in stale), lang
            assert priority in user["content"] and "<output_requirements>" in user["content"], lang
            assert user["content"].startswith("<memory_source>\n" + source), lang
            built = memory.get_memory_summary_prompt("medium", char_id="test", lang=lang)
            assert facts in built and no_psych in built, lang
    print("PASS: three localized medium-summary requests carry factual rules and no psychological framing")
