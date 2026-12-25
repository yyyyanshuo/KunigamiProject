'use strict';

const path = require('node:path');
const { spawn } = require('node:child_process');

function option(name, fallback) {
  const prefix = `--${name}=`;
  const inline = process.argv.find(arg => arg.startsWith(prefix));
  if (inline) return inline.slice(prefix.length);
  const index = process.argv.indexOf(`--${name}`);
  return index >= 0 && process.argv[index + 1] ? process.argv[index + 1] : fallback;
}

const host = option('host', '127.0.0.1');
const port = Number(option('port', '7100'));
if (!/^[a-zA-Z0-9.:-]+$/.test(host) || !Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error('Invalid --host or --port');
}

const root = path.resolve(__dirname, '..');
const drive = root[0].toLowerCase();
const wslRoot = `/mnt/${drive}/${root.slice(3).replaceAll('\\', '/')}`;
const distro = process.env.SAKI_WSL_DISTRO || 'Ubuntu-D';
const command = `cd '${wslRoot}' && export SAKI_HOST='${host}' SAKI_PORT='${port}' && exec .venv/bin/python saki_local.py run`;
const child = spawn('wsl.exe', ['-d', distro, '--', 'bash', '-lc', command], { stdio: 'inherit' });

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => child.kill(signal));
}
child.on('error', error => { console.error(error.message); process.exitCode = 1; });
child.on('exit', code => { process.exitCode = code ?? 0; });
