# 群聊频率行固定高度与图标发布回执

北京时间 2026-12-10 18:25（+08:00）已发布并验收。批次 `saki-group-frequency-row-20261210`，关联[变更记录](https://github.com/yyyyanshuo/KunigamiProject/blob/codex/global-beta/docs/changes/CHG-20261210-005-group-active-per-member.md)和[安装前后摘要](manifest.json)。

## 变更内容

- `templates/group_memory.html`：移除频率行与“主动消息”行的高度同步脚本。桌面与移动端频率行都保持自身固定高度，不再因主动消息行换行而变高。
- 频率行标题前增加 ⏱️，与其它设置行的图标风格一致；三语标题和折叠摘要仍由现有本地化目录正常翻译。
- 保存频率成功后立即刷新折叠摘要，不再需要刷新页面才显示新倍率。
- 本次不改变操作步骤，三语指南无需改文案。

## 验收结果

- 定向回归：`tests/test_group_active_messaging.py`、`tests/test_heartbeat_databases.py`、`tests/test_voice_call_active_messaging.py` 共 33 项通过。
- 全量核心回归：235 passed，另 32 个子测试通过。
- 发布预检：`PASS: offline core regression, payload and production hashes (1 files)`。
- 生产探针：`PASS group frequency row fixed height, emoji and immediate summary refresh`。
- 安装后复核：`PASS: offline core regression, payload and production hashes (1 files)`；生产模板含 ⏱️，旧 `syncGroupActiveFrequencyRowHeight` 已不存在；网页、定时、Agent 三个服务均为 `active`。
- 本地浏览器验收：
  - 768 视口主动消息/频率/置顶三行均 70px。
  - 390 视口主动消息 87.6px，频率与置顶均 70px，频率行不再跟随主动消息行。
  - 折叠时 `aria-expanded=false`、面板隐藏、滑杆不可见；展开后滑杆和数值输入可见。
  - 5.5 保存后折叠摘要立即更新为 5.5，刷新后仍为 5.5 并恢复折叠。
  - zh-CN / en / ja 标题分别为“⏱️ 主动消息频率”“⏱️ Proactive message frequency”“⏱️ 自発的メッセージの頻度”。

## 安装过程与回滚记录

- 备份目录：`/var/backups/sakiglobal/saki-group-frequency-row-20261210`，保存安装前模板和清单。
- 安装单元 `saki-group-frequency-row-20261210-install.service` 一次通过，输出 `PASS group frequency row fixed height, emoji and immediate summary refresh` 和 `RELEASE_OK group frequency row fixed height and emoji`，未触发回滚。

## 回滚方式

用 `/var/backups/sakiglobal/saki-group-frequency-row-20261210/templates/group_memory.html` 覆盖 `/var/www/sakiglobal/templates/group_memory.html`，然后重启 `sakiglobal.service` 与 `sakiglobal-task.service`。
