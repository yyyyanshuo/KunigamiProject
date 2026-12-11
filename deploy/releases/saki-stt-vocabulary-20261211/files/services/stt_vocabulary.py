"""Build ElevenLabs keyterms from the signed-in account and active conversation."""

import json
from pathlib import Path
import unicodedata

from core.context import get_current_user_id
from core.runtime import DATA_ROOT
from core.utils import (_load_user_settings, get_characters_config_for_current_user,
                        get_current_username, get_groups_config_for_current_user)


def _valid_term(term):
    return (0 < len(term) <= 50 and len(term.split()) <= 5
            and all(unicodedata.category(char) not in {"Cc", "Cs", "Zl", "Zp"} for char in term))


def validate_vocabulary(value):
    if not isinstance(value, dict) or not isinstance(value.get("enabled"), bool):
        raise ValueError
    words = value.get("terms")
    if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
        raise ValueError
    terms = list(dict.fromkeys(w.strip() for w in words if w.strip()))
    # Reserve space for the current character's two names and the user's name.
    if len(terms) > 90 or sum(map(len, terms)) > 850 or not all(map(_valid_term, terms)):
        raise ValueError
    return {"enabled": value["enabled"], "terms": terms}


def conversation_keyterms(scope_type, scope_id):
    if not get_current_user_id() or not isinstance(scope_id, str) or scope_type not in ("chat", "group"):
        return []
    settings = _load_user_settings()
    preference = settings.get("stt_vocabulary")
    if not isinstance(preference, dict) or preference.get("enabled") is not True:
        return []
    characters = get_characters_config_for_current_user()
    if scope_type == "chat":
        if scope_id not in characters:
            return []
        members = [scope_id]
    else:
        group = get_groups_config_for_current_user().get(scope_id)
        if not isinstance(group, dict):
            return []
        members = [member for member in (group.get("members") or [])
                   if isinstance(member, str) and member != "user"]
        # Older groups can reference a shared character without a private copy.
        if any(member not in characters for member in members):
            try:
                shared = json.loads((Path(DATA_ROOT) / "configs/characters.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                shared = {}
            if isinstance(shared, dict):
                characters = {**shared, **characters}

    # The username helper may fall back to a login email or the generic "User".
    username = get_current_username()
    candidates = list(preference.get("terms", []))
    if username != "User" and "@" not in username:
        candidates.append(username)
    for member in members:
        info = characters.get(member, {})
        if isinstance(info, dict):
            candidates.extend((info.get("name"), info.get("remark")))

    terms = []
    size = 0
    for candidate in candidates:
        term = candidate.strip() if isinstance(candidate, str) else ""
        if _valid_term(term) and term not in terms and size + len(term) <= 1000:
            terms.append(term)
            size += len(term)
            if len(terms) == 100:
                break
    return terms
