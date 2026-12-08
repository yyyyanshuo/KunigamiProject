# CHG-20261208-004：关系图谱提示词在我的视角加入用户名并双方补充不认识不写关系

- 日期：2026-12-08（Asia/Shanghai）
- 状态：已实现、待发布（实际发布与验收结果见发布回执）
- 需求来源与范围：用户请求修改关系图谱提示词，并授权本批次发布上线及推送 GitHub
- 关联：发布批次 `saki-relationship-prompt-20261208`，生产验收见[发布回执](../../deploy/releases/saki-relationship-prompt-20261208/receipt.md)

## 为什么改

角色记忆页的关系图谱支持“我的视角”和“他人视角”的 AI 生成与复制 AI Prompt。此前：
1. “我的视角”的复制 Prompt 允许列表和 AI 补全 Prompt 只列出其他角色，未把当前用户的名字明确纳入可生成对象，模型容易遗漏或不确定是否可以写角色对用户的关系。
2. 无论“我的视角”还是“他人视角”，都未明确提示“不认识的人不用写关系”，模型可能会为原本互不相识的角色强行编造关系。

## 改了什么

| 场景或条件 | 修改前 | 修改后 |
|---|---|---|
| “我的视角”复制 AI Prompt（`zh-CN` / `en` / `ja`） | 允许列表仅包含其他角色（`id`、`name`、`output_language`），标题为“允许使用的角色：”，未要求跳过不认识的人 | 允许列表加入当前用户的名字（`{"name": 用户显示名, "type": "user"}`）并与其他角色统一为 `{name, type}`，标题改为“允许使用的人物（角色与用户）：”（及对应英/日文）；指令明确说明可生成对用户及其他角色的关系，且“不认识的人不用写关系” |
| “我的视角”AI 补全关系（`/api/memory/ai_complete_relation`） | Prompt 仅提及补全缺失的关键角色，未包含当前用户名，也未声明不认识的人不用写关系 | Prompt 传入 `get_current_username()` 获取的当前用户名（非空时提示可生成对象包含该用户，且键使用用户的名字），并要求“不认识的人不用写关系，不要为不认识的人编造关系” |
| “他人视角”复制 AI Prompt（`zh-CN` / `en` / `ja`） | 允许列表仅含其他角色，未补充不认识不写关系规则 | 保持仅包含其他角色（不加入用户），在三语 `prompt.relation.keys_reverse` 中补充“不认识的人不用写关系” |
| “他人视角”AI 生成（`/api/<char_id>/relationship_reverse/ai_generate`） | 仅要求站在来源角色视角输出已选角色，未说明不认识不写关系 | 补充“不认识的人不用写关系；如果来源角色不认识目标角色，不要为其生成关系（都不认识时返回 {}）” |
| 关系 AI 预览弹窗空对象渲染（`templates/memory.html`） | 当 AI 返回 `{}` 时弹窗内容区空白 | 当 `relData` 键为空时在预览弹窗内显示本地化的“暂无数据”提示 |

边界与不包含项：
- 当“我的视角”仅有当前角色而无其他角色时，复制 AI Prompt 仍会将用户名字作为允许对象；若已有角色与用户同名，允许列表按名称去重避免重复项。
- 本次不包含广场投稿关系补全（`blueprints/square.py`，公开广场角色不包含私人用户名）及口袋版独立工具（`mini_tools/saki_pocket`）。
- 仅修改提示词、空预览提示及指南，不修改已有 `2_relationship.json` 数据或关系解析/保存格式。

## 影响与兼容

- 涉及文件：`static/locales/ui.json`、`core/generation_prompts.py`、`blueprints/chat.py`、`app.py`、`templates/memory.html`、`templates/guide/zh-CN.html`、`templates/guide/en.html`、`templates/guide/ja.html`、`tests/test_saki_prompt_locales.py`、`tests/test_relationship_reverse_editor.py`。
- 向后兼容：`prompt.relation.normal` 与 `prompt.relation.reverse` 保留既有前缀与 JSON schema，不影响既有文本粘贴解析与保存逻辑；`prompt.relation.allowed` 保留供他人视角继续使用。

## 验收与结果

| 验收条件 | 验证方法或命令 | 实际结果与证据 |
|---|---|---|
| `static/locales/ui.json` JSON 解析有效且新旧键完整 | 沙箱内 Python JSON 校验 | 通过（输出 `ui.json OK`，退出码 0） |
| 关系图谱提示词与三语模板测试通过 | WSL 离线隔离运行 `tests/test_relationship_reverse_editor.py` 与 `tests/test_saki_prompt_locales.py` | 通过（21 passed in 2.16s，退出码 0） |
| 三语 `/guide` 渲染及内容一致性通过 | WSL 离线隔离运行 `tests/test_saki_guide.py` 并渲染核对三语 `/guide` 页面正文 | 通过（`test_saki_guide.py` 1 passed in 11.044s；三语渲染输出 `GUIDE_RENDER_OK: zh-CN, en, ja`） |
| 核心离线回归通过 | WSL `.venv/bin/python scripts/check_core.py` | 通过（232 passed, 32 subtests passed in 31.96s；`SecurityBoundaryTests` 2 passed in 18.094s，退出码 0） |

未验证范围：未使用真实在线大模型执行实际生成，仅通过离线隔离夹具与模拟模型返回验证请求 Prompt 内容及空对象 `{}` 容错。

## 使用文档与更新日志

- 中文指南：[templates/guide/zh-CN.html](../../templates/guide/zh-CN.html#characters)（第 5 节第 6 条）
- 日文指南：[templates/guide/ja.html](../../templates/guide/ja.html#characters)（第 5 节第 6 条）
- 英文指南：[templates/guide/en.html](../../templates/guide/en.html#characters)（第 5 节第 6 条）
- `CHANGELOG.md`：`## 2026-12-08 · 关系图谱提示词`

## 发布

- 是否涉及上线及当前授权范围：已获授权上线并推送 GitHub
- 发布批次、时间（Asia/Shanghai）、文件清单与回执：批次 `saki-relationship-prompt-20261208`，实际发布时间、文件摘要与核验结果见[发布回执](../../deploy/releases/saki-relationship-prompt-20261208/receipt.md)
- 备份、回滚方式与实际执行结果：安装前自动备份至 `/var/backups/sakiglobal/saki-relationship-prompt-20261208`，失败自动回滚；实际执行结果见[发布回执](../../deploy/releases/saki-relationship-prompt-20261208/receipt.md)
- 线上功能、服务与三语指南验收结果：见[发布回执](../../deploy/releases/saki-relationship-prompt-20261208/receipt.md)
