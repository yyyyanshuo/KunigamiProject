"""Standalone Linux IPC check. Use only a synthetic browser and a private temp root."""
import json
from pathlib import Path
import socket
import subprocess
import tempfile

PROGRAM = """
const {sharedBrowser}=require('./agent-test/shared_browser');
const job={id:'1'.repeat(32),step_token:'test-only'};
const controller=sharedBrowser({url:()=> 'https://example.test/'},()=>{},async()=> 'a'.repeat(682668));
controller.listen(process.argv[1],job).then(()=>console.log('ready'));
process.on('SIGTERM',()=>controller.close());
"""

def check():
    with tempfile.TemporaryDirectory(prefix='saki-socket-') as tmp:
        root = Path(tmp) / '.agent-runtime'
        root.mkdir(mode=0o700)
        address = root / ('1' * 32 + '.sock')
        proc = subprocess.Popen(['node','-e',PROGRAM,tmp],stdout=subprocess.PIPE,text=True)
        try:
            assert proc.stdout.readline().strip() == 'ready'
            def request(action, revision, token='test-only'):
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
                    channel.settimeout(4)
                    channel.connect(str(address))
                    wire = dict(action=action,revision=revision,token=token)
                    channel.sendall(json.dumps(wire).encode()+b'\n')
                    with channel.makefile('rb') as stream:
                        return json.loads(stream.read(700000) or b'{}')
            assert not request('take',0,'wrong')
            assert len(request('frame',0)['image']) == 682668
            assert request('take',0)['status']=='manual'
            assert request('resume',0)['error']=='stale'
            assert request('resume',1)['status']=='active'
            assert list(root.iterdir()) == [address]
        finally:
            proc.terminate()
            proc.wait(timeout=4)
        assert not address.exists()
        print('PASS Python to Node private socket, image size, token, stale client, cleanup')

if __name__ == '__main__':
    check()
