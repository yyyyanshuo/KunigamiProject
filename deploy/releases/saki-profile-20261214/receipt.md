# 2026-12-14 个人主页
包 e97493eaa1fef4d58ce2ad2e222116a2deda386a7dc0aa2b7a8f8a32cfa868af。线上清单、主题与模型脚本、三语指南、登录页通过。Nginx 配置新增 profile_page/persona/usage/theme_presets，哈希 f6012d07c7a79c41d2802cd444d057de3b299d87a7a7b4c3cd6d6283c776a91e。三服务及 Nginx active。57 秒内监测 9 个 200，个人页匿名 302 正常，无已登录主页样本。
Chrome 合成数据测试（人设附加延迟850ms、主题650ms），API 13→9，显示名就绪 1319→382ms（复访），绿色首次 882ms、复访 312ms、切号 864ms。模拟 2300ms 主题延迟先中性色后绿色，503 中性色。展开日志与色板通过。
备份 /var/backups/sakiglobal/saki-profile-20261214。回退先核对哈希，按 manifest 恢复原文件并移除本批新增文档，重启 sakiglobal；nginx.before 恢复站点配置并 nginx -t 后 reload。