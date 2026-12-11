# 发布手册：2026 年度报告（`saki-annual-report-20261211`）

给在用户 Windows 电脑（WSL）上执行发布的 agent。按顺序执行，每一步都有预期结果；**与预期不符就停下，把输出原样告诉用户，不要自行修改代码、清单或绕过检查。**

功能与原因见 [变更记录](../../../docs/changes/CHG-20261211-003-annual-report.md)。本批共 16 个文件：8 个修改、8 个新增。

## 规则

- 用户的授权范围：只读核对线上文件；上传并安装本批次（包括重启 `sakiglobal` 和 `sakiglobal-task`）；写发布回执、更新变更记录和 `CHANGELOG.md`；提交后把 `annual-report-2026` 合并进 `codex/global-beta`，并推送这两个分支。超出这些范围的操作要先问用户。
- 不读取、不输出私钥、服务器 `.env`，也不读取或输出任何用户数据。脚本只打印文件摘要、计数、账号编号和错误类型。
- 不手动回滚。安装器失败会自动回滚；之后是否重试，由用户决定。
- 所有命令都在仓库根目录、WSL 中运行。私钥和 known_hosts 使用以往发布的默认路径（`/mnt/c/itoshirin.pem`、`/mnt/c/Users/96980/.ssh/known_hosts`）。

## 1. 取得发布分支

```bash
git status --short
git fetch origin
git switch annual-report-2026
git pull --ff-only
git log --oneline -3
```

- `git status --short` 必须为空。有未提交的改动时停下，问用户怎么处理，不要动它们。
- `git log` 最上面是本批次的提交（“准备 2026 年度报告发布包”），下面是“新增 2026 年度报告…”和 `1074851`。

## 2. 核对线上基线（只读）

```bash
.venv/bin/python deploy/releases/saki-annual-report-20261211/refresh_baseline.py
```

- 预期最后一行：`PASS: production baseline confirmed for 16 files (read-only)`。
- 中间可能出现：
  - `endings`：内容相同，只是换行符不同，脚本已把线上真实摘要写进 `manifest.json`。属于正常情况。
  - `wording CHANGELOG.md`：线上更新日志的文字和仓库不同，会显示差异。本批会用仓库版本替换它，记下差异即可。
- 出现 `STOP` 时停止发布，把完整输出发给用户。原因是线上有本批没有基于的代码，比如期间有别的发布。

## 3. 发布前检查

```bash
TMPDIR=/tmp .venv/bin/python deploy/check-release.py deploy/releases/saki-annual-report-20261211/manifest.json deploy/releases/saki-annual-report-20261211/files
```

预期最后一行：`PASS: offline core regression, payload and production hashes (16 files)`。会先跑离线核心回归，需要一两分钟。失败就停下。

## 4. 安装

```bash
.venv/bin/python deploy/releases/saki-annual-report-20261211/deploy_release.py install
```

这一步上传安装包，并在服务器上以 systemd 单元 `saki-annual-report-20261211-install` 启动安装器，随后立即返回。安装器依次执行：

1. 确认 jieba / Janome 可用；
2. 核对 16 个文件的线上摘要；
3. 备份到 `/var/backups/sakiglobal/saki-annual-report-20261211`；
4. 写入文件；
5. 重启网页服务和后台任务服务；
6. 检查公网登录页、三语指南、导出脚本，以及未登录时 API 返回 401；
7. 运行合成数据探针。

任一步失败都会自动回滚。网页会有几秒钟的重启中断。

## 5. 查看安装结果

```bash
.venv/bin/python deploy/releases/saki-annual-report-20261211/deploy_release.py status
```

大约每 30 秒查看一次，直到 `ActiveState=inactive` 或 `failed`。全程最多约 5 分钟：安装成功后，安装器还会等最多 3 分钟，读取用户 1 的预览计算结果。

- **成功**：`Result=success`，日志里有：
  - `PASS keyword libraries…`、`PASS start-up preview…`、`PASS floating entry…`、`PASS report page and API…`；
  - `RELEASE_OK annual report 2026: …`；
  - `TASK_LOG [Annual Report] preview 2026: {'refreshed': 1, 'skipped': 0, 'failed': 0}`：用户 1 的报告已算好；
  - `MemoryCurrent=…`：后台任务的内存，记进回执。
- **成功，但预览有问题**（不回滚）：
  - `PREVIEW_PENDING`，或 `TASK_LOG` 里 `failed` 不为 0、`refreshed` 为 0：把这几行告诉用户。用户 1 的入口要等当晚 04:30 的计算。
  - `[Annual Report] user 1 failed: <错误类型>`：说明用户 1 的真实数据计算出错，这是重要信息，原样告诉用户。
- **失败**：`Result=exit-code`，日志里有 `ROLLBACK_OK` 或 Python 错误。线上已恢复原样。停下，把日志最后 50 行发给用户。

## 6. 安装后复核

```bash
TMPDIR=/tmp .venv/bin/python deploy/check-release.py deploy/releases/saki-annual-report-20261211/manifest.json deploy/releases/saki-annual-report-20261211/files --installed
```

预期：`PASS: … (16 files)`，说明线上 16 个文件的摘要与本批 after 一致。

## 7. 记录（只改仓库，不再上传）

1. 新建 `deploy/releases/saki-annual-report-20261211/receipt.md`，格式参照 `deploy/releases/saki-tts-tail-20261211/receipt.md`，写明：
   - 北京时间、批次；
   - 第 2 步有没有更新 `manifest.json`、更新了哪些文件；
   - 第 3、6 步的结果；
   - 安装日志里的 PASS 行、`RELEASE_OK`、`TASK_LOG` 预览行、`MemoryCurrent`；
   - 备份位置；
   - 是否触发回滚；
   - 回滚方式：按清单恢复 8 个既有文件，删除 8 个新增文件，重启 `sakiglobal` 与 `sakiglobal-task`。
2. 更新 `docs/changes/CHG-20261211-003-annual-report.md`：
   - 状态行改为：“已发布；线上自动验收通过；用户 1 真实数据实测待完成；其他用户的入口在当晚 04:30 计算后出现”；
   - “发布”一节填上批次、时间、回执链接、备份位置和线上验收结果。
   - 不要写成“已验收”：用户 1 还要用真实数据看过。
3. 更新 `CHANGELOG.md`：把“新增 2026 年度报告…”这一条从 `[Unreleased]` 移到文件顶部一个新的日期小节 `## 2026-MM-DD · 2026 年度报告`（用实际发布日期），格式照现有的日期小节。
4. 提交：

```bash
git add deploy/releases/saki-annual-report-20261211 docs/changes/CHG-20261211-003-annual-report.md CHANGELOG.md
git commit -m "记录 2026 年度报告发布回执"
```

## 8. 合并与推送

```bash
git fetch origin
git switch codex/global-beta
git pull --ff-only
git merge --ff-only annual-report-2026 || git merge --no-ff annual-report-2026 -m "合并 2026 年度报告"
git push origin codex/global-beta annual-report-2026
git switch annual-report-2026
```

合并出现冲突时执行 `git merge --abort`，停下，告诉用户哪些文件冲突。不要强推。

## 9. 告诉用户

用中文简短汇报：
- 实际结果：上线时间、第 2 步有没有更新清单、预览行、内存、推送是否完成；
- 下面这段，请用户自己检查。

> 用户 1 现在刷新花期任意页面，边缘就会出现“2026”悬浮按钮。请用手机检查：
> 1. 10 页是否都一屏放得下；
> 2. 画作和数据看起来对不对：主角、每月主角、奖项、聊天时间、关键词、转账和电话、群聊和朋友圈；
> 3. 右上角“保存图片”能否生成图片，长按或下载能否存到相册，图片里的头像是否正常；
> 4. 中日英三种语言是否都正常。
>
> 其他用户在今晚 04:30 统一计算后，明天才会看到入口。明天上午可以让 agent 运行下面的命令，查看每晚计算的 failed 数：
>
> `.venv/bin/python deploy/releases/saki-annual-report-20261211/deploy_release.py report-log`

## 附：之后查看每晚计算

```bash
.venv/bin/python deploy/releases/saki-annual-report-20261211/deploy_release.py report-log
```

只读输出最近两天任务日志里的年度报告行，比如 `[Annual Report] nightly 2026: {'refreshed': N, 'skipped': 0, 'failed': M}`，以及每个失败账号的编号和错误类型。M 不为 0 时，这些账号看不到入口；要修复，需要回到开发环境处理。
