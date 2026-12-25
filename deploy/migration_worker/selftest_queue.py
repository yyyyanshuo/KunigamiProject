"""Offline full worker tests. No application imports, real credentials or network."""
import os
from pathlib import Path
import pwd
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from deploy.migration_worker.selftest_migrate import build, db, EMAIL


def run(root):
    old, code, new, fake, _ = build(root)
    db(old / 'configs/users.db', 'ALTER TABLE users ADD COLUMN is_frozen INTEGER DEFAULT 0',
       'ALTER TABLE users ADD COLUMN auth_version INTEGER DEFAULT 1')
    with (code / '.env').open('a') as env:
        env.write('SAKI_ADMIN_USER_IDS=1\n')
    os.environ.update(MIGRATION_OLD_ROOT=str(old), MIGRATION_NEW_CODE=str(code),
                      MIGRATION_NEW_ROOT=str(new), MIGRATION_TEST_DIR=str(fake),
                      MIGRATION_TEST_SYSTEMD_USER=pwd.getpwuid(os.geteuid()).pw_name)
    from services import migration_worker as worker
    engine = worker.engine
    assert engine.TEST == str(fake) and engine.NEW_ROOT == new
    engine.out = lambda *args: None
    queue = worker.queue
    target = new / 'users/19'
    original = target / 'configs/credentials.json'

    def request(action, job=None):
        return queue.dashboard(new, dict(action=action, ownership=True, email=EMAIL.lower(),
                              **({k: job[k] for k in ('id','revision')} if job else {})), 1)[0]

    def work(expected):
        worker.process(queue.claim(new))
        job = queue.dashboard(new, None, 1)[0]
        assert job['state'] == expected, job['message']
        assert not queue.claim(new)
        return job

    request('start')
    if '--empty' in sys.argv:
        job = work('done')
    else:
        original.write_text('target')
        job = work('conflict')
        request('replace', job)
        original.write_text('changed')
        job = work('conflict')
        assert original.read_text() == 'changed'
        request('replace', job)
        job = work('done')
        assert (new / 'migration-backups' / job['batch'] /
                'target-before/19/configs/credentials.json').read_text() == 'changed'
    assert (target / 'characters/c1/chat.db').exists()
    assert not (target / 'configs/forums.db').exists()
    assert (old / 'users/262/characters/c1/chat.db').exists()
    assert (new / 'users/1/mine.txt').read_text() == 'other user'
    print('PASS migration queue', 'empty' if '--empty' in sys.argv else 'conflict')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix="saki-queue-") as tmp:
        run(Path(tmp))
