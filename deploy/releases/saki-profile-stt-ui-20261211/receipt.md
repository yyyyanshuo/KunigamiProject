# 个人主页语音词表设置区样式发布回执

北京时间 2026-12-11 20:13:44，批次 `saki-profile-stt-ui-20261211` 上线并通过生产验收。[功能变更](../../../docs/changes/CHG-20261211-003-stt-vocabulary.md)和[单文件安装前后摘要](manifest.json)随批次留存。

- 预检通过。安装前以只读方式核对生产 `templates/profile.html` 的 SHA-256 为 `6e4118399cda836a70220358e0261526737144e23b05ca3caf9d3009a68e4992`，与清单 `before` 一致，等于批次 `saki-stt-vocabulary-20261211` 的安装结果；安装器写文件前再次核对基线。
- 本批只替换个人主页模板，把语音识别词表设置区从浏览器默认控件改为站内开关组件，并复用卡片的输入框、提示和主色按钮样式。保存逻辑、接口、词表数据格式均未改动。
- 生产验收：安装器以隔离临时数据根运行探针，设置持久化、账号隔离、四条 STT 路由、重复 keyterms 与关闭全部通过；公网中、日、英指南 `#voice` 章节通过。安装后文件摘要等于清单 `after`（`84d5f07dd310e1ea387dc352a112b879b063ffdbf0c41e9876b30fe651d1b4cb`），`sakiglobal` 与 `sakiglobal-agent` 均为 active，公网登录页返回 200，安装器输出 `RELEASE_OK profile STT UI`。
- 回滚备份位于 `/var/backups/sakiglobal/saki-profile-stt-ui-20261211`，其中 `templates/profile.html` 为上一版 `6e4118…`。安装正常退出，未触发回滚。回滚时恢复该文件并重启网页服务即可。
- 样式已在隔离账号上核对 360、390 宽度与中文、日文、英文文案，无溢出；正式页面由用户在登录后目验。

验收使用合成数据，无真实用户请求或外部计费。
