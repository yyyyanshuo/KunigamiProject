# 聊天多选长按修复发布回执

北京时间 2026-12-18 21:04:54，saki-selection-touch-20261218 已发布并验收。[变更记录](../../../docs/changes/CHG-20261218-003-chat-selection-touch.md)和 [7 个文件清单及安装前后哈希](manifest.json)。

- 发布包 SHA-256 为 093e82ad273618ccdbb6f7ca0ab7ad43a5209d9888e4c01c79e55644fdc29738。预检通过，246 个核心测试、32 个子测试和 2 个安全边界测试通过。
- 发布包 Chrome 合成消息验证通过。显式移动 3 像素后第 1 至 5 条均选中，静止长按、滚动、卡片点击、退出恢复及多图流程通过。未用真实账号，手机原生文字选区尚待真机验证。
- 备份 /var/backups/sakiglobal/saki-selection-touch-20261218 已核验。仅重启网页服务，三服务 active，登录页及安装后哈希通过，无回滚。见[安装记录](installation.txt)。
- 公网 /guide#chat-records 中日英语言、锚点和触摸说明均通过，/static/chat-batch.js?v=20261218-touch 哈希匹配。见[线上验收](verification.txt)。
