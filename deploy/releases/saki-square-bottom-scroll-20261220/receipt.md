# 角色广场底部滚动遮挡修复发布回执

北京时间 2026-12-20 17:14:47，`saki-square-bottom-scroll-20261220` 已发布并验收。[变更记录](../../../docs/changes/CHG-20261220-001-square-bottom-scroll.md) 和 [3 个文件清单及安装前后哈希](manifest.json)。

- 发布包 SHA-256 为 `e4baf87a7b8557e7dd611895e1166c9d1f6b3e459e9821bd47832cc02b3be5b7`。
- 发布前 `deploy/check-release.py` 预检通过：246 个核心测试、32 个子测试和 2 个安全边界测试通过（34.65s / 12.754s），3 个文件包内与线上基准 SHA-256 匹配。
- 移动端布局验证（Playwright `390x844`，24 张合成卡片滑到底部）通过：`scrollTop=1198`、`scrollHeight=1932`、`clientHeight=734`、`bodyHeight=844`、`gridBottom=789`、`lastCardBottom=693`、`fabTop=714`、`kaiserTop=740`、`tabBarTop=789`、`paddingBottom=96px`。真机动态地址栏与 `env(safe-area-inset-bottom)` 实机表现待真机确认。
- 备份 `/var/backups/sakiglobal/saki-square-bottom-scroll-20261220` 已创建并校验。仅重启 `sakiglobal.service`，`sakiglobal.service` / `sakiglobal-task.service` / `sakiglobal-agent.service` 均为 `active`，无回滚。见[安装记录](installation.txt)。
- 安装后 `deploy/check-release.py --installed` 复核通过（246 个核心测试、32 个子测试、2 个安全边界测试通过，24.35s / 12.661s；3 个线上文件 SHA-256 与清单 `after` 一致）。
- 公网验收通过：`GET /login` 200，`GET /square` 未登录重定向 `/login`（302），`zh-CN` / `ja` / `en` 三语 `/guide#square` 均返回 200 且锚点可访问（本次仅修复布局遮挡，三语指南内容不适用变更）。见[线上验收](verification.txt)。
