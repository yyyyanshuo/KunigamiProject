from pathlib import Path
import tempfile,shutil,subprocess,json,hashlib,shlex
tmp=tempfile.TemporaryDirectory()
key=Path(tmp.name)/'identity'
key.touch(mode=0o600)
shutil.copyfile('/mnt/c/itoshirin.pem',key)
def ssh(cmd,data=None):
 return subprocess.run(['ssh','-i',str(key),'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=/mnt/c/Users/96980/.ssh/known_hosts','-o','ConnectTimeout=10','ubuntu@43.160.218.82',cmd],input=b'',check=True,stdout=subprocess.PIPE).stdout
assert ssh("hostname; test -d /var/www/sakiglobal && sudo -n true").strip()==b'VM-0-10-ubuntu'
rel='saki-mobile-migration-20261225'
pkg=Path('deploy/releases')/rel
remote='/home/ubuntu/saki-releases/'+rel
base=Path('work')/rel
py='/var/www/sakiglobal/venv/bin/python -I -B -'
import sys
src=(pkg/'probe.py').read_text().split('    assert client.get(url)')[0]+"""
    import json
    login(client)
    for line in sys.stdin:
        payload=json.loads(line)
        if payload=='page':
            import re
            html=client.get('/admin/dashboard').get_data(as_text=True)
            urls=re.findall(r'<script[^>]* src="(/[^"]+)"',html)
            result=dict(html=html,scripts={u:client.get(u).get_data(as_text=True) for u in urls if u.startswith(('/static/', '/ui-', '/api/ui/'))})
        elif payload=='closed':
            root=Path(tmp)
            job=migration_gate.claim(root)
            assert job['email']==email
            with migration_gate.database(root) as db:
                migration_gate.save(db,job['id'],'conflict','新站已有资料',fingerprint='stamp')
            client=app.test_client()
            login(client)
            result='reopened'
        else:
            if payload is None:
                response=client.get(url)
            else:
                assert payload['email']==email
                response=client.post(url,json=payload,headers=headers)
                if payload['action']=='replace':
                    assert migration_gate.claim(root)['approval']=='stamp'
                    with migration_gate.database(root) as db:
                        migration_gate.save(db,job['id'],'done','合成验收完成')
                    response=client.get(url)
            assert response.status_code==200
            result=response.json
        print('RESULT '+json.dumps(result),flush=True)
"""
cmd='cd /var/www/sakiglobal && sudo -n -u ubuntu -g www-data env -i PATH=/usr/bin:/bin LANG=C.UTF-8 /var/www/sakiglobal/venv/bin/python -I -B -u -c '+shlex.quote(src)
sys.exit(subprocess.call(['ssh','-i',str(key),'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=/mnt/c/Users/96980/.ssh/known_hosts','-o','ConnectTimeout=10','ubuntu@43.160.218.82',cmd]))
