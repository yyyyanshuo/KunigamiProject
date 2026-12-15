# 发布手册：聊天多图复制（`saki-album-copy-20261212`）

功能与原因见[变更记录](../../../docs/changes/CHG-20261212-008-album-copy.md)。本批共 6 个文件：

- 修改 5 个：`templates/chat.html`、三语指南、`CHANGELOG.md`；
- 新增 1 个：变更记录。

基础提交为 `codex/global-beta` 的 `fe80d57`。只有模板和文档变化，安装时只重启网页服务 `sakiglobal`，后台任务和 Agent 服务不重启。

## 规则

- 只有用户在对话中明确说“上线”后才执行第 3 步起的安装。第 1、2 步只读。
- 不读取、不输出私钥、服务器 `.env` 或任何用户数据。脚本只打印文件摘要和检查结果。
- 不手动回滚。安装器失败会自动回滚；之后是否重试，由用户决定。
- 任一步与预期不符就停下，把输出原样告诉用户，不要改代码、清单或绕过检查。

## 方式一：开发机经受限发布入口

客户端 `deploy/saki_release.py` 在 `release-gate` 分支上，尚未合并进 `codex/global-beta`。在同时含有该客户端和本批次的检出中，从仓库根目录运行：

1. 核对线上基线（只读）：`python3 deploy/saki_release.py baseline deploy/releases/saki-album-copy-20261212 --base fe80d57`。预期最后一行为 `PASS: production baseline confirmed for 6 files (read-only)`。
2. 发布前检查：`python3 deploy/saki_release.py check deploy/releases/saki-album-copy-20261212`。会跑离线核心回归，预期最后一行为 `PASS: payload, offline core regression and production hashes (6 files)`。
3. 安装：`python3 deploy/saki_release.py install deploy/releases/saki-album-copy-20261212`。要求本批次已提交，且该提交已在 GitHub 上。
4. 查看结果：`python3 deploy/saki_release.py status deploy/releases/saki-album-copy-20261212`，直到 `ActiveState=inactive` 或 `failed`。一般一分钟内完成。
5. 安装后复核：`python3 deploy/saki_release.py verify deploy/releases/saki-album-copy-20261212`。预期 `PASS: production hashes match the release (6 files)`。

## 方式二：用户电脑（WSL）上的 agent

私钥和 known_hosts 使用以往发布的默认路径。在仓库根目录、`album-copy` 分支上运行：

1. `.venv/bin/python deploy/releases/saki-album-copy-20261212/refresh_baseline.py`，预期 `PASS: production baseline confirmed for 6 files (read-only)`。
2. `TMPDIR=/tmp .venv/bin/python deploy/check-release.py deploy/releases/saki-album-copy-20261212/manifest.json deploy/releases/saki-album-copy-20261212/files`，预期 `PASS: … (6 files)`。
3. `.venv/bin/python deploy/releases/saki-album-copy-20261212/deploy_release.py install`。
4. `.venv/bin/python deploy/releases/saki-album-copy-20261212/deploy_release.py status`，直到安装单元结束。
5. 第 2 步命令加 `--installed` 复核线上摘要。

## 安装器做什么

1. 核对 6 个文件的线上摘要。
2. 备份到 `/var/backups/sakiglobal/saki-album-copy-20261212`。
3. 写入文件，重启 `sakiglobal`。
4. 检查公网登录页、三个服务均在运行、中日英 `/guide#chat-images` 含新段落。
5. 以服务用户运行合成数据探针：用隔离数据目录渲染真实聊天页，确认多图复制保留图片标记、复制按钮有对勾样式。

成功时日志含 `PASS chat page renders…` 和 `RELEASE_OK album copy: …`，`Result=success`。失败时日志含 `ROLLBACK_OK` 或 Python 错误，线上已恢复原样。回滚方式：按清单恢复 5 个既有文件，删除新增的变更记录，重启 `sakiglobal`。

## 记录（只改仓库，不再上传）

1. 新建 `receipt.md`：北京时间、批次、基线和检查结果、安装日志的 PASS 与 `RELEASE_OK` 行、复核结果、备份位置、是否回滚。
2. 更新变更记录：写明发布批次和回执链接，补充线上验收结果。
3. `CHANGELOG.md`：把本条从 `[Unreleased]` 移到顶部新的日期小节。
4. 合并进 `codex/global-beta` 并推送。冲突时 `git merge --abort` 并告诉用户，不要强推。
