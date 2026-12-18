# CHG-20261218-004 通话语音

北京时间 2026-12-18 22:12:36，saki-call-v4-20261218 已安装并验收。生产版本以 [manifest.json](manifest.json) 的七个文件及 SHA-256 为准。线上指南和日志基于生产原件打补丁，保留工作区未提交的其他编辑。

- check-release 通过，246 项、32 个子测试、2 项安全边界测试通过。定向 ElevenLabs 和通话 API 测试 42 通过，1 项既有失败。test_call_model_defaults_to_gemini_25_pro 预期 2.5 Pro，当前默认 3.8 Flash，未改语言模型。
- 安装前复核基线，备份至 /var/backups/sakiglobal/saki-call-v4-20261218，原子安装并重启网页服务，安装后哈希一致，三个服务 active，无需回滚。
- [线上验证](verification.txt) 覆盖登录页健康、两个通话入口的模型配置、模拟合成与超时回退、公网三语 /guide #voice。未使用真实密钥拨号，未测真实音质、延迟和账单。
