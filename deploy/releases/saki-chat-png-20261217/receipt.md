# 单张聊天长图发布回执

2026-12-17 14:49:55 北京时间，saki-chat-png-20261217 已发布并完成服务、合成用例及三语指南验收。[变更记录](../../../docs/changes/CHG-20261217-001-chat-png.md)

- [10 文件清单及安装前后 SHA-256](manifest.json)，发布包 SHA-256 为 9848f39f333a54f1cb19ecb2e4416c91690c900b728cd40cd2941a007bc6be2d。
- check-release.py 通过，246 个测试、32 个子测试及 2 项安全边界测试通过。Chrome 使用发布包与合成消息验证 1、50、200 条单张输出、下载、模拟分享取消、切换隐藏名称及参考图差异。200 条输出 860 × 57132。未使用真实账号，手机相册和原生分享未实测。
- 生产安装前再次核验基线，备份核验通过，位置 /var/backups/sakiglobal/saki-chat-png-20261217。只重启网页服务，三服务 active，登录页正常，安装后全部文件哈希匹配。未触发回滚。
- 公网两个脚本哈希及 /guide#chat-records 中日英语言、锚点和内容通过。见 [安装](installation.txt) 和 [公网检查](verification.txt)。
