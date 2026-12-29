"""Voice direction rules shared by calls and chat audio."""
import re

_RULES = {
    "zh": "语气只写简短英文词或短语，英文逗号分隔，推荐1–3组，最多4组，不限总词数。一个主基调，搭配相容的质感。禁止整句、解释、动作描写、括号或引用台词。避免堆叠平淡词，调戏别演成发怒，撒娇别演成恐惧。",
    "ja": "声の調子は短い英単語か英語のフレーズのみ。半角カンマ区切りで通常1–3組、最大4組、総単語数は不問。主な感情に合うニュアンスだけを添える。文、説明、動作描写、括弧、台詞の引用は禁止。平坦な表現を重ねず、からかいを怒りに、甘えを恐怖にしない。",
    "en": "Use only short English words or phrases for tone, separated by commas. Prefer 1–3 phrases, at most 4, with no total word limit. Choose one main tone with compatible nuances. No sentences, explanations, stage directions, brackets or quoted dialogue. Avoid stacking subdued cues, turning teasing into anger or coyness into fear.",
}


def tone_prompt(lang="zh"):
    return _RULES.get(lang, _RULES["zh"]) + " E.g. softly / slightly annoyed / mildly sulky / Cold, relentless calm, low aloof finality"


def validated_tone(value):
    """Reject malformed tags as a whole. Never truncate a phrase."""
    if not isinstance(value, str):
        return ""
    parts = [part.strip(" ") for part in value.split(",")]
    if len(parts) > 4 or not all(
        re.fullmatch(r"[A-Za-z]+(?:[- ][A-Za-z]+)*", part) for part in parts
    ):
        return ""
    return ", ".join(parts)


def speech_with_tone(text, tone, separator=""):
    direction = validated_tone(tone)
    return f"[{direction}]{separator}{text}" if direction else text
