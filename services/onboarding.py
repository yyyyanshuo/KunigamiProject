"""Derive tutorial progress from the signed-in account, never from browser flags."""
import json
from pathlib import Path

from flask import current_app, session
from core import onboarding_store as store
import core.config
from core.credentials import get_credential_statuses
from core.legal import get_user_legal_status
from core.model_settings import load_config, validate_base_url
from core.user_resources import _catalog, require_owned_character
from core.utils import get_current_username
from core.user_relationship import user_relationship


def eligible(uid):
    return bool(uid and not session.get('impersonator_user_id'))


def summary(uid):
    if eligible(uid):
        try:
            return store.read(uid)['status']
        except Exception:
            current_app.logger.warning('Tutorial status unavailable')
    return None


def read_text(path):
    return path.read_text(encoding='utf-8-sig').strip() if path.is_file() else ''


def meaningful(value):
    return any(line.strip() and not line.rstrip().endswith(('：', ':')) for line in value.splitlines())


def character_state(uid, cid):
    prompts = require_owned_character(cid, uid) / 'prompts'
    base = json.loads(read_text(prompts / '1_base_persona.json') or '{}')
    graph = json.loads(read_text(prompts / '2_relationship.json') or '{}')
    from services.prompt_builder import _get_username_for_user
    key, entry = user_relationship(graph, uid, _get_username_for_user(uid))
    entry = entry if isinstance(entry, dict) else {}
    role = str(entry.get('role') or '').strip()
    description = str(entry.get('description') or '').strip()
    known = bool(role not in ('', '未知', '不明', 'Unknown') or description)
    prompt = base.get('system_prompt') if isinstance(base,dict) else None
    return bool(isinstance(prompt,str) and prompt.strip()), known, role[:40], key if key in graph else str(uid)


def status(uid, row=None):
    row = row or store.read(uid)
    root = Path(core.config.USERS_ROOT) / str(uid) / 'configs'
    name = get_current_username()
    persona = meaningful(read_text(root / 'global_user_persona.md'))
    config = load_config(uid)
    provider = config['active_route']
    route = config['routes'][provider]
    credential = route['credential']
    has_key = get_credential_statuses(uid, [credential])[credential]['configured']
    try:
        valid = bool(validate_base_url(route['base_url']))
    except ValueError:
        valid = False
    characters = _catalog('characters', uid, allow_missing=True)
    choices = [{'id': cid, 'name': info.get('name') or cid}
               for cid, info in characters.items() if isinstance(info, dict)]
    cid = row.get('target_character_id')
    if cid and cid not in {item['id'] for item in choices}:
        cid = None
    elif not cid and len(choices) == 1:
        cid = choices[0]['id']
    base, relation, role, key = character_state(uid, cid) if cid else (False, False, '', '')
    password = bool(row.get('password_changed_at') or row['status'] == 'existing_user')
    legal = get_user_legal_status(uid)['current']
    named = bool(name and '@' not in name and name != 'User')
    steps = dict(account=password and legal, identity=named and persona,
                 model=bool(has_key and valid and route['models']['chat'].strip()),
                 character=base, relationship=relation, first_chat=row['status'] == 'completed')
    avatar = characters[cid].get('avatar') if cid else ''
    if not isinstance(avatar,str) or not avatar.startswith(('/char_assets/', '/static/', '/local_uploads/')):
        avatar = ''
    return dict(status=row['status'], steps=steps, password=password, legal=legal, named=named,
                avatar=avatar,
                name=name if named else '', persona=persona, provider=route['name'], has_key=has_key,
                model=route['models']['chat'], characters=choices, target=cid,
                role=role, self_key=key, ready=all(v for k,v in steps.items() if k != 'first_chat'))


def after_reply(uid, cid, reply):
    try:
        if not reply or not reply.strip() or not eligible(uid):
            return
        row = store.read(uid)
        if row['status'] != 'active':
            return
        data = status(uid, row)
        if data['target'] == cid and data['ready']:
            if row.get('target_character_id') != cid:
                with store.connection() as db:
                    db.execute("""UPDATE onboarding_progress SET target_character_id=?
                        WHERE user_id=? AND status='active' AND target_character_id IS ?""",
                               (cid, uid, row.get('target_character_id')))
            store.transition(uid, 'finish', cid)
    except Exception:
        import logging
        logging.getLogger(__name__).warning('Could not update tutorial after saved reply')

