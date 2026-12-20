# CHG-20261220-001：修复角色广场滑到底部时角色卡片露不完整

- 日期：2026-12-20（Asia/Shanghai）
- 状态：已发布、已验收（发布批次 `saki-square-bottom-scroll-20261220`，具体验收证据见发布回执）
- 需求来源与范围：用户反馈“角色广场页滑到底角色没有露完整”（附移动端截图）。本次为缺陷修复，并按用户后续指令上线并推送 GitHub。
- 关联：[发布回执](../../deploy/releases/saki-square-bottom-scroll-20261220/receipt.md)

## 为什么改

在移动端访问角色广场（`/square`）并滑到底部时，最后一行角色卡片会被底部固定导航栏（`.tab-bar`）及右下角悬浮入口（`.fab-upload` 与 `tabbar.html` 中的 `.kaiser-float-entry`）遮挡，无法完整显示：

1. `templates/square/index.html` 仅设置 `body { height: 100vh; overflow: hidden; }`，未设置 `html, body { height: 100%; }` 和 `height: 100dvh;`，在移动端动态视口高度小于 `100vh` 时，页面容器会延伸到固定底栏下方。
2. `.main-container`、`.sidebar`、`.content` 缺少 `min-height: 0;`。
3. `.content` 底部内边距仅 `15px`，缺少针对右下角悬浮按钮及 `env(safe-area-inset-bottom)` 的滚动留白；`.sidebar` 与 `.fab-upload` 也没有适配底部安全区。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| `html, body` 视口高度 | 仅 `body { height: 100vh; overflow: hidden; }` | 新增 `html, body { height: 100%; overflow: hidden; }`，`body` 使用 `height: 100vh; height: 100dvh;` |
| `.main-container` | `display: flex; flex: 1; overflow: hidden;` | 增加 `min-height: 0;` |
| `.sidebar` | `padding: 15px 0;` | 增加 `min-height: 0;`、`-webkit-overflow-scrolling: touch;`，底部留白改为 `calc(24px + env(safe-area-inset-bottom, 0px))` |
| `.content` 角色网格 | `padding: 15px;` | 增加 `min-height: 0;`、`-webkit-overflow-scrolling: touch;`，底部留白改为 `calc(96px + env(safe-area-inset-bottom, 0px))` |
| `.fab-upload` 上传按钮 | `bottom: 80px;` | `bottom: calc(80px + env(safe-area-inset-bottom, 0px));` |

- 仅修改 `templates/square/index.html` 的 `<style>` 区块；未修改 `templates/tabbar.html`、接口或数据结构。
- 默认值、搜索/筛选/收藏/我的发布交互逻辑均保持不变。
- 本次不包含：悬浮球（年度报告入口）或凯撒入口的显示策略调整。

## 影响与兼容

- 受影响页面：`/square`（`templates/square/index.html`）。
- 接口、提示词、存储、权限及迁移：不适用。
- 兼容性：`height: 100vh;` 保留在 `height: 100dvh;` 之前作为旧浏览器回退；`env(safe-area-inset-bottom, 0px)` 在无刘海/手势条设备上回退为 `0px`。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| 移动端 `390x844` 滑到底部后，最后一行 `.char-card` 底边完整位于 `.tab-bar`、`.fab-upload` 和 `.kaiser-float-entry` 之上 | Playwright 临时脚本（`verify_square_layout.cjs`）内联渲染 `templates/square/index.html` + `templates/tabbar.html` 样式与 24 张卡片并滚动到底部（使用本机 `codex-primary-runtime` 自带 Playwright，因仓库内 `node_modules/playwright` 不存在） | **通过**：`scrollTop=1198`、`scrollHeight=1932`、`clientHeight=734`、`bodyHeight=844`、`gridBottom=789`、`lastCardBottom=693`、`fabTop=714`、`kaiserTop=740`、`tabBarTop=789`、`paddingBottom=96px`（最后一行卡片底边位于上传按钮之上 `21px`、凯撒入口之上 `47px`、底栏之上 `96px`） |
| 核心 Python 回归测试 | WSL 中通过 `deploy/check-release.py` 执行 `scripts/check_core.py` | 见发布回执 `deploy/releases/saki-square-bottom-scroll-20261220/receipt.md` |

- 未验证范围：真实 iOS/Android 移动设备上的动态地址栏伸缩及 `env(safe-area-inset-bottom)` 实机表现待真机确认。

## 使用文档与更新日志

- 中文指南：不适用（仅修复移动端角色广场布局与滚动遮挡缺陷，不改变功能流程、选项或规则）
- 日文指南：不适用（同上）
- 英文指南：不适用（同上）
- `CHANGELOG.md`：已添加 2026-12-20 条目

## 发布

- 是否涉及上线及当前授权范围：用户已授权上线并推送 GitHub
- 发布批次、时间（Asia/Shanghai）、文件清单与回执：`saki-square-bottom-scroll-20261220`，详见 [receipt.md](../../deploy/releases/saki-square-bottom-scroll-20261220/receipt.md) 与 [manifest.json](../../deploy/releases/saki-square-bottom-scroll-20261220/manifest.json)
- 备份、回滚方式与实际执行结果：备份位于 `/var/backups/sakiglobal/saki-square-bottom-scroll-20261220`，详情见发布回执
- 线上功能、服务与三语指南验收结果：详情见 [verification.txt](../../deploy/releases/saki-square-bottom-scroll-20261220/verification.txt) 与发布回执
