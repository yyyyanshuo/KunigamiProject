# 开发机发布入口

开发机用专用钥匙上线，钥匙只能做几件固定的事；管理员私钥仍只在用户电脑上。设计原因和验收结果见 [CHG-20261211-004](../../docs/changes/CHG-20261211-004-release-gate.md)。

| 文件 | 作用 |
| --- | --- |
| `saki-release` | 服务器上的入口（`/usr/local/sbin/saki-release`），是这把钥匙唯一能运行的命令 |
| `install_gate.py` | 在用户电脑（WSL）上用管理员私钥安装、更新或撤销入口 |
| `saki-deploy.pub` | 开发机钥匙的公钥；私钥只在开发机 `~/.ssh/saki_deploy_ed25519` |
| `known_hosts` | 服务器的公钥，由 `install_gate.py` 写入；开发机只信任它 |

## 安装或更新（用户电脑，WSL，仓库根目录）

```bash
.venv/bin/python deploy/release-gate/install_gate.py
```

预期每项自检都显示 `PASS`，最后一行是 `PASS: release gate installed for saki-deploy.pub`，并生成或更新 `known_hosts`。提交 `known_hosts` 并推送后，开发机才能连上服务器。自检失败时，脚本会自动撤销本次安装。

## 撤销

```bash
.venv/bin/python deploy/release-gate/install_gate.py --remove
```

## 开发机上发布（仓库根目录）

```bash
python3 deploy/saki_release.py ping
python3 deploy/saki_release.py baseline deploy/releases/<批次> --base <提交>
python3 deploy/saki_release.py check    deploy/releases/<批次>
python3 deploy/saki_release.py install  deploy/releases/<批次>
python3 deploy/saki_release.py status   deploy/releases/<批次>
python3 deploy/saki_release.py verify   deploy/releases/<批次>
python3 deploy/saki_release.py report-log
```

- `baseline`：确认线上文件与提交一致。若有更新，记录到清单，提交并推送后再运行 `install`。
- `install`：只发布已推送到 GitHub 的提交。
- 只在用户明确要求时上线。
