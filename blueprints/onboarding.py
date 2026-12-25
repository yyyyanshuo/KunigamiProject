"""Authenticated onboarding pages. All progress is private to the current session."""
from flask import Blueprint, abort, jsonify, render_template, request
from core.context import get_current_user_id
from core import onboarding_store as store
from core.user_resources import require_owned_character
from services.onboarding import eligible, status, summary

bp = Blueprint('onboarding', __name__)


@bp.app_template_global()
def onboarding_mode():
    return summary(get_current_user_id())


@bp.before_request
def require_account():
    if not eligible(get_current_user_id()):
        abort(403)


@bp.after_request
def private(response):
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@bp.get('/onboarding')
@bp.get('/onboarding/deepseek')
def page():
    return render_template('onboarding.html', deepseek=request.path.endswith('/deepseek'))


@bp.get('/api/onboarding/status')
def progress():
    return jsonify(status(get_current_user_id()))


@bp.post('/api/onboarding/<action>')
def change(action):
    if request.headers.get('X-Requested-With') != 'XMLHttpRequest' or not request.is_json:
        abort(403)
    if action not in {'welcome','start','defer','skip','restart','target'}:
        abort(404)
    uid = get_current_user_id()
    target = None
    if action == 'target':
        data = request.get_json()
        if not isinstance(data, dict):
            abort(400)
        target = data.get('id')
        require_owned_character(target, uid)
    return jsonify(changed=bool(store.transition(uid, action, target)))

