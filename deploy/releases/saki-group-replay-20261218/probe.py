import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path('/var/www/sakiglobal')
with tempfile.TemporaryDirectory(prefix='saki-replay-', dir='/tmp') as data:
    env = dict(PATH=os.environ['PATH'], PYTHONPATH=str(root), PYTHONDONTWRITEBYTECODE='1',
               SAKI_LOCAL_TEST='true', SAKI_DATA_ROOT=data, KUNIGAMI_ENV='test',
               SAKI_TEST_EMAIL='test@saki.invalid', SAKI_TEST_PASSWORD='synthetic-test-password-only',
               FLASK_SECRET_KEY='test-session-key-with-at-least-32-characters')
    prelude = 'import dotenv\ndotenv.load_dotenv = lambda *a, **kw: False\n'
    subprocess.run([str(root/'venv/bin/python'), '-c', prelude + sys.stdin.read()],
                   cwd='/tmp', env=env, check=True, timeout=60)
