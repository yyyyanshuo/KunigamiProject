# 头像上传与保存发布回执

北京时间 2026-12-25 11:55:25 至 11:55:31，saki-avatar-20261225 发布 [用户头像上传](../../../docs/changes/CHG-20261225-002-user-avatar.md) 和 [上传期间暂停保存](../../../docs/changes/CHG-20261225-003-avatar-save.md)。

- [清单](manifest.json)记录 10 个文件的生产基线和安装摘要。按线上文件打补丁，保留已有指南和更新日志差异。变更记录在安装后于仓库补记验收状态。
- deploy/check-release.py 通过，252 项核心测试、37 项子测试、2 项安全边界测试通过。Node 延迟响应测试两项通过。安装前改用项目规定的 /tmp/saki-* 临时目录，待发布版本预演通过。
- release-saki-avatar-20261225 退出码 0。安装器备份并比对旧文件，备份目录 /var/backups/sakiglobal/saki-avatar-20261225，新增文档见清单 before 为空的项目。只重启网页服务，网页、任务、Agent、迁移服务均 active。安装后摘要一致，未触发回滚。
- 生产机隔离账号使用临时存储，验证空文件名、固定文件名、用户和角色上传及读回、角色配置写入、无效图片拒绝与旧头像保留。未使用真实账号、真实手机或生产 COS 写入。公网登录页正常，三语 /guide 的 Content-Language、页面语言和 profile-settings、characters 两节更新文案均通过。
