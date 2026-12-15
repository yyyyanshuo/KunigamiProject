# 共同浏览发布回执

2026-12-15 北京时间 12:10–12:11，CHG-20261215-002，批次 saki-shared-browser-20261215。

- 发布包 SHA-256 为 a36a1ebb714e234ee895e21b9bd2406f8ee7c89421dcb59c8983cb425f9416b9。14 个文件的清单和前后 SHA-256 见 [manifest.json](manifest.json)。已保留线上独有的模板与文档。上传校验和安装后复核均匹配。
- 预检通过 246 项核心、32 个子测试和 2 项安全测试。14 项浏览器测试、10 项前端与生命周期测试以及 Chromium 手机接管测试通过。
- sakiglobal 与 sakiglobal-agent 分别于 12:10:30、12:10:31 恢复 active，定时任务 active。生产安装代码隔离验收通过表情与 ASK 标签、私有套接字预览、暂停、接管、点击调试面板、过期帧拦截、交还及一次性确认。公开 Kaiser 页面 200，闭眼与强风画面均为 1280 × 800 JPEG，头部区域 RGB 平均绝对差约 63、57、47。未使用真实用户账号或调用付费模型。
- 公网 /guide 中日英请求均返回 200，页面语言、web-agent-vision 锚点和交还说明均匹配。前端 JS 与 CSS 公网响应 SHA-256 一致。
- 备份 /var/backups/sakiglobal/saki-shared-browser-20261215。未回滚。回退时确认无活动任务并核对 after，按备份原权限恢复旧文件，仅移除本批 before 为空的新增文件，重启网页和浏览器服务，复核 before 与健康状态。
