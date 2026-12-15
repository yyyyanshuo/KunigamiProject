# 记忆页发布与监测 2026-12-13
六文件安装哈希通过，保留生产独有指南及更新日志。网页、定时、Agent 均 active。公网三语指南各三次通过。登录保护页面使用本地 Chrome 合成数据验收，未使用生产账号。
备份 /var/backups/sakiglobal/saki-memory-20261213，含 nginx-before-timing。回滚按 manifest 恢复原文件并撤下新增记录，重启网页。计时可单独恢复站点配置，nginx -t 后 reload。
/var/log/nginx/sakiglobal.timing.log 纳入现有轮转。字段为秒时间戳、路由类别、状态、响应体字节、总秒数、上游秒数。压缩指南公网一次 1.834s，136187 字节。初次采样仅指南，记忆真实用户耗时待积累。