# CHG-20261211-004：开发机通过受限发布入口上线

- 日期：2026-12-11（Asia/Shanghai）
- 状态：已安装（2026-12-11）。开发机已通过固定指纹只读连接成功；尚未用这个入口上线过任何批次。
- 需求来源与范围：用户希望以后直接在开发机（Linux）上上线并推送分支。在两个方案中，用户选择了“开发机放一把专用、受限的发布钥匙”，不用管理员私钥，也不用 GitHub 审批发布。本次实现开发机一侧和服务器安装脚本。
- 关联：[CHG-20261211-003](CHG-20261211-003-annual-report.md)：发布包格式沿用该批次；[服务器架构与运维说明](../../deploy/SAKI_SERVER_ARCHITECTURE_ZH.md#开发机发布入口)

## 为什么改

发布需要管理员私钥 `itoshirin.pem`，这把私钥只在用户的 Windows 电脑上。开发机做好发布包后，仍要用户把一段话交给自己电脑上的 agent 去执行。用户希望开发机能直接上线，同时管理员私钥继续只留在自己电脑上，不复制到开发机。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| 开发机连接生产 | 不能连接 | 用专用钥匙以账号 `saki-release` 登录，只能运行 `/usr/local/sbin/saki-release` |
| 开发机可做的操作 | 无 | 以下几项，此外一律拒绝：<br>• 确认主机<br>• 读取发布路径的摘要和内容<br>• 上传发布包<br>• 启动包内 `install.py`<br>• 查看安装日志和年度报告日志 |
| 可读的路径 | 无 | 与 `deploy/check-release.py` 相同的代码路径清单。拒绝以下内容：<br>• `.env` 等点文件<br>• `venv`<br>• 数据目录 `/var/lib/sakiglobal`<br>• 符号链接 |
| 上线前提 | 无 | 发布包已提交并推送到 GitHub；上传前再次核对线上基线 |
| 管理员私钥 | 只在用户电脑上 | 不变，安装和撤销发布入口时仍需要它 |

具体做法：

- **钥匙**
  - 私钥在开发机 `~/.ssh/saki_deploy_ed25519`：ed25519，无口令（供开发机无人值守使用），权限 600，不显示、不外传。
  - 公钥放在仓库：[`deploy/release-gate/saki-deploy.pub`](../../deploy/release-gate/saki-deploy.pub)。
  - 指纹：`SHA256:otIajuUeoPAlQUp+sZ2/+AXZUBqFmRlRSQSciwWB4+c`。
- **服务器端**：由 [`install_gate.py`](../../deploy/release-gate/install_gate.py) 安装。
  - 账号 `saki-release`：不能用密码登录，家目录 `/var/lib/saki-release` 归 root 所有，账号自己改不了授权文件。
  - `authorized_keys` 只有一行，带 `restrict`（禁止命令行、转发和终端）和 `command="/usr/local/sbin/saki-release"`。
  - `/etc/sudoers.d/saki-release` 只允许以 root 身份运行 `/usr/local/sbin/saki-release --root *`，写入前先用 `visudo` 检查。
- **入口 [`saki-release`](../../deploy/release-gate/saki-release)**
  - 分两段校验：普通权限的一段检查 SSH 请求，root 权限的一段再检查一遍参数，才执行操作。
  - 上传的发布包只能包含 `manifest.json`、`install.py`、`probe.py` 和 `files/<发布路径>`，不接受链接和其他条目；摘要必须一致；同一批次不能重复上传。
  - 每个请求，无论接受还是拒绝，都以 `saki-release` 标签写入系统日志。
- **服务器指纹**：安装脚本经管理员连接读出服务器的公钥，固定写入 `deploy/release-gate/known_hosts`，开发机只信任这里的指纹。
- **开发机客户端 [`deploy/saki_release.py`](../../deploy/saki_release.py)**：`ping`、`baseline`、`check`、`install`、`status`、`verify`、`report-log`。
  - 基线核对规则与 CHG-003 的 `refresh_baseline.py` 相同。
  - `install` 只发布已提交且已推送的发布包。
- **撤销**：在用户电脑上运行 `install_gate.py --remove`，会删除公钥、sudoers 规则、入口和账号；已上传的发布包和备份保留。
- **使用规矩**：只有用户在聊天里明确要求上线时，开发机才执行安装。

本次不包含：
- 修改 sshd 配置。如果 sshd 设置了 `AllowUsers` 等限制，安装脚本会停止，不做任何修改。
- 按来源 IP 限制这把钥匙。
- GitHub Actions 发布。

## 影响与兼容

- 安装器在服务器上以 root 运行，所以这把钥匙虽然不能登录命令行，也不能直接读 `.env`，但能上线代码，实际上仍可改动生产。限制的作用是防误用和误操作，真正的保障有四点：
  - 用户明确要求才上线；
  - 每次上线都是 GitHub 上可查看的提交；
  - 安装失败会自动回滚；
  - 系统日志可查。
- 用户电脑上原有的 `deploy_release.py` 流程不变，可以继续使用。
- 应用代码、用户数据和站内功能都不变。服务器上只新增一个账号、一个入口、一条 sudoers 规则和一行公钥。
- 同一批次名只能上传一次，与原流程相同。重试需要换新批次名，或由管理员清理旧目录。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| 入口只接受列出的命令，其余拒绝（包括 `ping; id` 这类拼接） | `tests/test_release_gate.py`；本机作为独立进程运行入口 | 通过：独立进程对其他命令返回 2，不调用 sudo |
| 拒绝 `.env`、数据目录、`venv`、符号链接、目录和非规范路径 | 同上 | 通过 |
| 上传只接受发布文件，并校验摘要、不覆盖已有批次；失败时不留下文件 | 同上 | 通过 |
| 客户端基线判断：换行差异和更新日志措辞差异会记录；代码差异、新增文件已存在、文件缺失时停止且不改清单 | 同上 | 通过 |
| 只发布已提交并推送的发布包 | 同上 | 通过 |
| 客户端打出的发布包能被入口接受（包括年度报告的真实发布包） | `tests/test_release_gate.py`；本机检查 | 通过：年度报告包 19 个文件通过入口检查 |
| 测试纳入发布前核心回归 | `TMPDIR=/tmp scripts/check_core.py` | 通过：核心回归共 296 项，其中 `test_release_gate.py` 50 项 |
| 服务器安装与自检：`ping` 正常；命令行、sudo、`.env` 和数据目录均被拒绝；能读代码摘要 | `install_gate.py` 在服务器上的自检 | 通过：用户电脑上的 agent 报告各项 PASS，并提交了服务器指纹（1af53a2）。这些拒绝项没有从开发机经 SSH 重复测试：开发机的权限规则不允许对生产尝试读取 `.env`，即使只是为了确认会被拒绝 |
| 服务器指纹与开发机自己扫描的一致 | `ssh-keyscan` 对比 `known_hosts` | 通过：ED25519、ECDSA、RSA 三把一致。服务器上另有一个旧 DSA 公钥文件，但 sshd 不提供 DSA，已从 `known_hosts` 删除；安装脚本以后也不再固定 DSA |
| 开发机经固定指纹只读连接 | `saki_release.py ping`、`report-log`、`verify` | 通过：<br>• `ping` 返回 `VM-0-10-ubuntu`<br>• `report-log` 显示年度报告上线后的预览计算：refreshed 1、failed 0<br>• 用 `verify` 读取年度报告批次 16 个文件的摘要：11 个与该批次一致；`app.py`、`CHANGELOG.md` 和三语指南不一致，经 git 核对是其后两批通话录音发布改过的，与入口无关 |

本地测试覆盖不到的部分：服务器上的 sshd、sudo 和 systemd，以及安装脚本的远程部分。这些由安装脚本在服务器上自检；自检失败时会自动撤销安装。

## 使用文档与更新日志

- 中文、日文、英文指南：不适用。本次只改变发布方式，用户能用的功能不变，站内指南不写开发流程。
- `CHANGELOG.md`：在 Unreleased 中加一条，链接本记录。

## 发布

- 是否涉及上线及当前授权范围：涉及服务器配置（新增账号和发布入口），不涉及应用代码。用户已同意采用此方案；服务器端由用户电脑上的 agent 用管理员私钥安装。
- 安装批次、时间与结果：2026-12-11 由用户电脑上的 agent 运行 `install_gate.py`，自检全部通过，服务器指纹提交在 1af53a2。
- 撤销方式与实际执行结果：`install_gate.py --remove`；未执行。
- 线上验收结果：开发机只读连接正常（见上表）。还没有用这个入口上线过；第一次上线时，在这里补记批次和结果。
