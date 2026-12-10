# 中期记忆客观记录发布回执

北京时间 2026-12-10 15:29（+08:00）已发布并验收。批次 `saki-factual-medium-memory-20261210`，关联[变更记录](https://github.com/yyyyanshuo/KunigamiProject/blob/codex/global-beta/docs/changes/CHG-20261210-004-medium-memory-factual.md)和[安装前后摘要](manifest.json)。

## 变更内容

- `services/memory.py`：mid-term（每日归纳）提示词的中/英/日三语规则改为只记录资料明示的人物、行动、决定、承诺、条件、结果和未完成事项；有逐字依据时才短引必要措辞；不得推断或整理心理变化、动机和关系感受。用户消息中的压缩优先级同步改为决定、约定、关系边界、健康安全、未完成事项和有依据的事实。500 字硬上限与“不限制事件数量”不变。
- `tests/test_memory_summary_prompts.py`：断言新事实规则，移除旧的“心理线索/更新后的预期”优先断言。
- 三语站内指南“记忆何时整理”补充一句：中期记忆同样只记录事件、决定和待办。
- `CHANGELOG.md` 与 `docs/changes/CHG-20261210-004-medium-memory-factual.md` 记录本次变更。

## 验收结果

- 专项回归：`tests/test_memory_summary_prompts.py` 22 项通过；全量 `scripts/check_core.py` 235 passed，另 32 个子测试通过。
- 生产探针（隔离数据根 + 模型替身）：三种语言的中期总结请求均携带新事实规则，且不含旧的心理整理规则，输出 `PASS`。
- 公网登录页 HTTP 200；中日英指南记忆章节均包含中期记忆只记事件的说明。
- 6 个安装文件 SHA-256 与 [manifest.json](manifest.json) 一致。
- 网页、定时、Agent 三个服务均为 `active`，网页服务启动时间 15:29:43。

## 安装过程与回滚记录

- 备份目录：`/var/backups/sakiglobal/saki-factual-medium-memory-20261210`。
- 第一次安装单元（15:15）在写入并重启后，因安装脚本遗漏读取清单变量而在最终哈希复核时报 `NameError`；安装脚本按清单自动回滚，线上 6 个文件恢复到基线哈希（`services/memory.py` 5ec4c33…，文档文件删除），服务重启并恢复可用。
- 修正发布包（补上清单读取、允许重跑与备份目录存在）后，第二次安装单元于 15:29 返回 `RELEASE_OK`，安装后哈希与清单一致，未再触发回滚。
- 发布完成后，把验收结果补入变更记录文件并同步到线上，`sha256sum` 复核为 b2ac6e5…，同时更新了发布包中的该文件副本与清单哈希；应用代码与其他文档未再改动。

## 回滚方式

`/var/backups/sakiglobal/saki-factual-medium-memory-20261210` 保存了变更前文件。回滚时用备份文件覆盖 `/var/www/sakiglobal/` 下对应路径并删除本次新增的变更记录文件，然后重启 `sakiglobal.service` 与 `sakiglobal-task.service`。
