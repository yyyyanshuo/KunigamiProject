# 关系图谱提示词发布回执

北京时间 2026-12-08 17:09 +08:00 已发布并验收。批次 `saki-relationship-prompt-20261208`，关联[变更记录](../../../docs/changes/CHG-20261208-004-relationship-prompt-user-and-unknown.md)和[十个文件的安装前后摘要](manifest.json)。

关系图谱提示词专项隔离回归（`tests/test_relationship_reverse_editor.py`、`tests/test_saki_prompt_locales.py`）通过 21 项，`tests/test_saki_guide.py` 通过 1 项；发布门禁 `deploy/check-release.py`（发布前基线校验及 `--installed` 安装后复核）均通过 232 项、32 个子测试及 2 项安全隔离检查。生产环境使用隔离临时数据与模拟模型运行 `probe.py`，核对“我的视角”复制与 AI 生成 Prompt 纳入当前用户名字并补充“不认识的人不用写关系”，“他人视角”排除用户并补充“不认识的人不用写关系”，三语模板及空对象 `{}` 返回均正常处理；未调用真实在线大模型。

安装前已备份至 `/var/backups/sakiglobal/saki-relationship-prompt-20261208`。`sakiglobal.service` 和 `sakiglobal-task.service` 已重启，网页、定时和 Agent 三个服务均为 `active`。公网登录页、中/日/英三语 `/guide` 第 5 节第 6 条（`#characters`）及全部十个安装文件的 SHA-256 核验通过。未触发回滚。
