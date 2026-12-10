"""Read-only production checks for the group active-message release."""
import ast
import json
import os
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path('/var/www/sakiglobal')


def read(relative):
    return (ROOT / relative).read_text(encoding='utf-8')


def _constant_number(node):
    """Evaluate the small integer arithmetic used to document the 30-day fallback."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_constant_number(node.operand)
    if isinstance(node, ast.BinOp):
        left = _constant_number(node.left)
        right = _constant_number(node.right)
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, (ast.Div, ast.FloorDiv)):
            return left / right
    raise ValueError(f'unsupported scheduler constant: {ast.dump(node)}')


def extract_scheduler():
    source = read('memory_jobs.py')
    module = ast.parse(source)
    constant = None
    function = None
    for node in module.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == 'GROUP_NEVER_SPOKEN_MINUTES':
                    constant = _constant_number(node.value)
        if isinstance(node, ast.FunctionDef) and node.name == '_query_last_message':
            function = node
    assert constant == 24 * 60 * 30, constant
    assert function is not None
    namespace = {'os': os, 'sqlite3': sqlite3}
    exec(compile(ast.Module(body=[function], type_ignores=[]), 'memory_jobs.py', 'exec'), namespace)
    return namespace['_query_last_message']


def check_member_query(query):
    with tempfile.TemporaryDirectory(prefix='saki-group-probe-') as directory:
        missing = str(Path(directory) / 'missing.db')
        assert query(missing, 91, 'group', group=True, member_id='a') == (False, None)

        broken = Path(directory) / 'broken.db'
        with sqlite3.connect(broken) as conn:
            conn.execute('CREATE TABLE unrelated (id INTEGER)')
        assert query(str(broken), 91, 'group', group=True, member_id='a') == (False, None)

        db = Path(directory) / 'chat.db'
        with sqlite3.connect(db) as conn:
            conn.execute('CREATE TABLE messages (id INTEGER PRIMARY KEY, role TEXT, timestamp TEXT)')
            conn.executemany(
                'INSERT INTO messages (id, role, timestamp) VALUES (?, ?, ?)',
                [
                    (1, 'a', '2026-12-10 09:00:00'),
                    (2, 'b', '2026-12-10 10:00:00'),
                    (3, 'a', '2026-12-10 11:00:00'),
                ],
            )
        assert query(str(db), 91, 'group', group=True, member_id='a') == (True, ('2026-12-10 11:00:00',))
        assert query(str(db), 91, 'group', group=True, member_id='b') == (True, ('2026-12-10 10:00:00',))
        assert query(str(db), 91, 'group', group=True, member_id='never') == (True, None)


def check_ui():
    html = read('templates/group_memory.html')
    for token in (
        'id="group-active-frequency-toggle"',
        'aria-expanded="false"',
        'id="group-active-frequency-panel" hidden',
        'id="group-active-frequency-range"',
        'id="group-active-frequency-num"',
        'syncGroupActiveFrequencyRowHeight',
        'setGroupActiveFrequencyExpanded',
    ):
        assert token in html, token

    api = read('blueprints/group.py')
    for token in (
        'isinstance(frequency, bool)',
        'math.isfinite(frequency)',
        'not 0 <= frequency <= 20',
        'active_frequency must be a number between 0 and 20',
    ):
        assert token in api, token

    app = read('app.py')
    assert 'def trigger_group_active_chat(group_id, user_id=None, *, initiator_id):' in app
    assert 'first = initiator_id' in app

    locales = json.loads(read('static/locales/ui.json'))
    for key, values in {
        '展开后调节': {'zh-CN': '展开后调节', 'en': 'Expand to adjust', 'ja': '展開して調整'},
        '主动消息频率 (Active Frequency)': {
            'zh-CN': '主动消息频率',
            'en': 'Proactive message frequency',
            'ja': '自発的メッセージの頻度',
        },
    }.items():
        assert locales.get(key) == values, key


def check_guides():
    markers = {
        'zh-CN': '点击“主动消息频率”一行可展开设置，折叠时只显示当前倍率',
        'ja': '「自発的メッセージの頻度」行をクリックすると展開して設定でき、折りたたみ時は現在の倍率だけを表示します',
        'en': 'Click the “Proactive message frequency” row in group settings to expand the controls; when collapsed, it shows only the current multiplier',
    }
    for language, marker in markers.items():
        page = read(f'templates/guide/{language}.html')
        assert marker in page, language


def main():
    query = extract_scheduler()
    check_member_query(query)
    check_ui()
    check_guides()
    print('PASS group member timing, never-spoken fallback, collapsible frequency UI and three guides')


if __name__ == '__main__':
    main()
