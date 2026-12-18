# 群聊重试去重发布回执

北京时间 2026-12-18 15:24:14，saki-group-replay-20261218 已上线并验收。[变更说明](../../../docs/changes/CHG-20261218-001-group-replay.md)和 [7 文件清单](manifest.json)。

- 发布包 SHA-256 为 24d6b2c49d82841ceb331caaa7bad97db3aecd197c3d3b1c74eaac65a639f482。生产和 Git 分别以各自原文件应用同一补丁，保留既有差异。
- 前端断网重试测试和 69 项定向测试通过。发布预检通过 246 项核心测试、32 项子测试、2 项安全边界测试及全部生产基线校验。
- 备份 /var/backups/sakiglobal/saki-group-replay-20261218 已核对。仅重启网页服务，三服务 active，登录页正常，7 项安装后哈希一致。未触发回滚。
- 服务器 probe.py 从标准输入读取 tests/test_group_replay.py，在独立离线临时目录使用生产代码和模拟回复执行，返回 GROUP_REPLAY_OK。覆盖并发保存和生成、失败重试、部分完成与未确认状态。未调用真实模型或真实账号。公网 /guide#chat 中、日、英语言、锚点和更新内容均通过。
