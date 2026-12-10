# 群聊主动消息按成员计时与折叠频率发布回执

北京时间 2026-12-10 18:04（+08:00）已发布并验收。批次 `saki-group-active-members-20261210`，关联[变更记录](https://github.com/yyyyanshuo/KunigamiProject/blob/codex/global-beta/docs/changes/CHG-20261210-005-group-active-per-member.md)和[安装前后摘要](manifest.json)。

## 变更内容

- `memory_jobs.py`：群聊主动消息从“全群最后一条角色消息 + 随机选人”改为逐成员查询本人在该群最后一条消息；其他成员发言不重置计时。通过判断的成员里每群每轮最多选一位发起，首条消息由调度器指定的 `initiator_id` 发出。从未发言成员按 30 天沉默参与概率判断；空群、频率 0 不触发。
- `app.py`：`trigger_group_active_chat()` 增加必填关键字参数 `initiator_id`，第一轮强制该成员先说；后续接话与多轮机制不变。中、日、英开场提示改为“你有一阵子没在群里发言了”。
- `blueprints/group.py`：群配置新增 `active_frequency`，只接受有限数值 0～20；非法值返回 400 且不覆盖原配置；新建群写入默认 1。
- `templates/group_memory.html`：新增独立“主动消息频率”折叠行；折叠时与主动消息行同高，只显示当前倍率，展开后才显示 0～1（步长 0.01）/ 1～20（步长 0.1）两档、滑杆和数值输入；保留失败回滚与“已保存”状态。
- `static/locales/ui.json`、三份 `templates/guide/*.html`、`CHANGELOG.md` 与变更记录同步更新。

## 验收结果

- 定向回归：`tests/test_group_active_messaging.py`、`tests/test_heartbeat_databases.py`、`tests/test_voice_call_active_messaging.py` 共 33 项通过。
- 全量核心回归：235 passed，另 32 个子测试通过。
- 发布预检：`PASS: offline core regression, payload and production hashes (10 files)`。
- 生产探针：`PASS group member timing, never-spoken fallback, collapsible frequency UI and three guides`。
- 公网登录页 HTTP 200；`zh-CN`、`ja`、`en` 三种语言的 `/guide#groups` 均包含折叠频率说明，页面 `lang` 正确。
- 10 个安装文件 SHA-256 与 [manifest.json](manifest.json) 的 `after` 一致；网页、定时、Agent 三个服务均为 `active`。
- 本地浏览器验收：折叠时 `aria-expanded=false`、面板隐藏、滑杆不可见；展开后滑杆与数值输入可见。768 视口主动消息/频率/置顶三行均 70px；390 视口主动消息与频率行均 87.6px；8.5 保存后刷新仍为 8.5，0～1 档收敛为 1，1～20 档设 12.5 后显示“已保存”。

## 安装过程与回滚记录

- 备份目录：`/var/backups/sakiglobal/saki-group-active-members-20261210`。
- 第一次安装单元（18:01）在写入并重启后，生产探针读取 `GROUP_NEVER_SPOKEN_MINUTES = 24 * 60 * 30` 时使用了只支持字面量的 `ast.literal_eval`，因 `BinOp` 报错，安装脚本按清单自动回滚；复核线上 9 个既有文件均恢复为安装前哈希，三个服务保持 `active`。
- 修正探针支持常量算术后，第二次安装单元（18:04）返回 `RELEASE_OK`，安装后哈希与清单一致，未再触发回滚。发布完成后把本变更记录状态更新为“已发布”并同步到线上，最终 SHA-256 为 `27c496e8612914c5f9d385ef29473630f47dab22b1ff659b9cb569d0b94a357d`，同时更新了发布包副本与清单哈希。

## 回滚方式

`/var/backups/sakiglobal/saki-group-active-members-20261210` 保存了变更前文件。回滚时用备份文件覆盖 `/var/www/sakiglobal/` 下对应路径，删除本次新增的 `docs/changes/CHG-20261210-005-group-active-per-member.md`，然后重启 `sakiglobal.service` 与 `sakiglobal-task.service`。
