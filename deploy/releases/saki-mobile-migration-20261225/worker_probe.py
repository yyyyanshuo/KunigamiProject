"""Read-only dependency and privilege checks. No account contents or secrets in output."""
import os
import sys
import subprocess
from pathlib import Path

os.environ.update(SAKI_LOCAL_TEST='false', SAKI_DATA_ROOT='/var/lib/sakiglobal')
sys.path.insert(0,'/var/www/sakiglobal')
from services import migration_worker as worker
engine = worker.engine
assert not engine.TEST
assert worker.defaults()['version']==2
for source, services in [(engine.NEW_CODE, engine.NEW_SERVICES),(engine.OLD_ROOT,engine.OLD_SERVICES)]:
    env = engine.effective_env(source,services[0])
    assert engine.fernet(env.get('CREDENTIAL_ENCRYPTION_KEYS'))
    assert all(env.get(k) for k in ('COS_SECRET_ID','COS_SECRET_KEY','COS_REGION','COS_BUCKET'))
    if source==engine.NEW_CODE:
        assert env.get('SAKI_ADMIN_USER_IDS','').strip()
        assert Path(env['SAKI_DATA_ROOT']).resolve()==engine.NEW_ROOT
    for unit in services:
        state = engine.show(unit,'ActiveState')['ActiveState']
        assert state == ('inactive' if source == engine.OLD_ROOT else 'active'), unit
for command in [['true'],['systemctl','stop',*reversed(engine.NEW_SERVICES)],['systemctl','start',*engine.NEW_SERVICES]]:
    subprocess.run(['sudo','-n','-l',*command],check=True,capture_output=True)
assert os.access(engine.NEW_ROOT/'migration-backups', os.R_OK|os.W_OK)
print('WORKER_PREFLIGHT_OK')
