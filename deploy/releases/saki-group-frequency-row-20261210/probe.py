"""Read-only production checks for the group frequency row follow-up."""
from pathlib import Path

ROOT = Path('/var/www/sakiglobal')


def main():
    html = (ROOT / 'templates/group_memory.html').read_text(encoding='utf-8')
    for token in (
        '⏱️',
        'id="group-active-frequency-toggle"',
        'aria-expanded="false"',
        'id="group-active-frequency-panel" hidden',
        'id="group-active-frequency-range"',
        'id="group-active-frequency-num"',
        'setGroupActiveFrequencyExpanded',
    ):
        assert token in html, token
    assert 'syncGroupActiveFrequencyRowHeight' not in html
    assert 'savedGroupActiveFrequency = value;\n            updateGroupActiveFrequencyUI(value);' in html
    print('PASS group frequency row fixed height, emoji and immediate summary refresh')


if __name__ == '__main__':
    main()
