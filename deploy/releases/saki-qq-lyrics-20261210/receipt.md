# QQ 音乐歌词发送发布回执

2026-12-10 北京时间 13:39 确认发布成功并完成验收。批次 `saki-qq-lyrics-20261210`，变更 CHG-20261210-001、CHG-20261210-002。

安装前完成离线核心回归（235 项、32 项子测试、2 项安全边界测试），发送交互及气泡导出测试通过。门禁核对 11 个文件的生产基线与包内摘要。保留生产更新日志和语言表的已有差异。

原文件和清单已备份到 `/var/backups/sakiglobal/saki-qq-lyrics-20261210`。安装器完成原子替换，重启网页服务。网页、定时及 Agent 服务均为 active。未触发回滚。以下文件的上线内容与 [manifest.json](manifest.json) 的 after 摘要一致。

- `CHANGELOG.md`
- `blueprints/chat.py`
- `blueprints/group.py`
- `services/qq_music.py`
- `static/locales/ui.json`
- `templates/chat.html`
- `templates/guide/zh-CN.html`
- `templates/guide/ja.html`
- `templates/guide/en.html`
- `docs/changes/CHG-20261210-001-qq-music-lyrics.md`
- `docs/changes/CHG-20261210-002-wait-for-music-lyrics.md`

在生产源码上以隔离合成账号分别验证单聊与群聊。模拟取词失败时发送返回 422、聊天历史不变；取词成功时保存卡片，清除歌词缓存后，角色上下文仍可读取随消息保存的歌词。另以网页服务用户从生产网络实际解析反馈短链并读取到正确歌曲的非空多行歌词。未访问真实聊天记录或调用真实角色模型。

公网登录页正常。独立按 zh-CN、ja、en 请求公网 /guide，核对每版页面语言与 chat-music-share 章节中的取词提示。独立安装单元退出码为 0。
