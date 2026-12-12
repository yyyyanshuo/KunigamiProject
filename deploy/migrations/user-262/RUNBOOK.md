# 迁移手册：旧站账号 262 → 新站

给在用户 Windows 电脑上执行的 agent。迁移的原因、阶段和边界见 [变更记录](../../../docs/changes/CHG-20261212-008-user-migration-262.md)。

迁移分阶段进行，**每次只执行用户当次交代的那一步**。脚本输出与预期不符就停下，把输出原样交给用户，不要自行修改脚本、重试其他办法或绕过检查。

## 规则

- **只在 WSL 里执行**，不要用 Windows 的 Git Bash/MSYS：仓库的 `.git` 指针和私钥路径都是 WSL 形式。需要能访问 GitHub 和 SSH 到服务器；如果沙箱禁止联网，停下告诉用户。
- **不动用户正在开发的工作区**（例如 `SakiGlobal`，里面有未提交的改动）：不切换分支、不 stash、不提交。迁移包放在单独的工作树 `SakiMigration` 里。
- 不读取、不输出私钥、服务器 `.env` 或任何用户数据。脚本只打印账号编号、计数、大小、表结构名和状态；如果输出里出现邮箱、昵称、密钥或聊天内容，立即停止并告诉用户。
- 除本手册写明的命令外，不在服务器上执行其他命令。
- 私钥和 known_hosts 用以往发布的默认路径（`/mnt/c/itoshirin.pem`、`/mnt/c/Users/96980/.ssh/known_hosts`）。

## 准备：单独的迁移工作树（只需做一次）

在 WSL 中执行。`KunigamiProject` 是 `SakiGlobal` 等工作树共用的主仓库，路径以实际为准（Windows 下是 `D:\program\KunigamiChat\KunigamiProject`）。

```bash
cd /mnt/d/program/KunigamiChat/KunigamiProject
git fetch origin user-migration-262
git worktree add ../SakiMigration -b user-migration-262 origin/user-migration-262
cd ../SakiMigration
git status --short
git log --oneline -1
```

- `git worktree add` 只新建 `SakiMigration` 目录，不改动其他工作树。如果提示分支或目录已存在，说明之前准备过，改为执行下面的“更新”。
- `git status --short` 必须为空。`git log` 最上面一条应为本手册所在的提交。

以后每次执行新的一步之前，先更新：

```bash
cd /mnt/d/program/KunigamiChat/SakiMigration
git status --short
git pull --ff-only
```

## 第 1 步：只读盘点

授权范围：只读。脚本通过 SSH 标准输入传到服务器，以 `ubuntu` 身份运行；它不上传文件、不写文件、不停服务。

```bash
cd /mnt/d/program/KunigamiChat/SakiMigration
python3 deploy/migrations/user-262/drive.py inventory
```

- 盘点大约需要几十秒到几分钟：要扫描旧站个人数据，并列出云端对象。
- **成功**：最后一行是 `INVENTORY_OK old=262 new=<数字>`。
- **停止**：出现以 `STOP` 开头的行，或退出码不为 0。说明环境、账号、身份或配置与预期不符。

完成后，把**完整输出原样**交给用户，不要删改，也不要附加解读。输出里只有编号和计数。

后续步骤（暂存、正式提交、验收）会在用户看过盘点结果、确定范围之后补进本手册。
