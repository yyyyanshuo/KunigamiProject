# 迁移手册：旧站账号 262 → 新站

给在用户 Windows 电脑上执行的 agent。迁移的原因、阶段和边界见 [变更记录](../../../docs/changes/CHG-20261212-009-user-migration-262.md)。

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

盘点已于 2026-12-12 完成：`INVENTORY_OK old=262 new=19`。

## 后面几步共同的规则

- 每次执行前先按上面的“更新”拉取最新提交。
- `drive.py` 会把 `migrate.py` 上传到服务器（核对 SHA-256），以网站服务的用户身份作为一个独立的服务器任务运行，然后在本机跟着显示它的日志。**连接断了任务也会继续运行**：按它启动时打印的命令查看，**不要重新启动同一步**。

```bash
python3 deploy/migrations/user-262/drive.py status <启动时打印的任务名>
```

- 每一步的成功标志都有两条：脚本最后一行的 `…_OK`，以及紧接着的 `Result=success ExecMainStatus=0`。缺一条就算没成功。
- 看到以 `STOP` 开头的行就停下，把完整输出交给用户，不要重试，也不要换别的办法。

> 2026-12-15 已完成：第 2 至 4 步都已执行，采用批次 `user-262-to-19-20261215-204616`，21:06 提交，复核 `VERIFY_OK`。除非用户要求回退，否则不要再运行下面的命令。

## 第 2 步：暂存（两站都不停）

授权范围：只在服务器的私有批次目录里写文件，并在新站的云端桶里**新增** `users/19/` 下的对象；不改动旧站和新站正在使用的数据，也不停服务。

```bash
cd /mnt/d/program/KunigamiChat/SakiMigration
git pull --ff-only
python3 deploy/migrations/user-262/drive.py stage
```

- 大约一到三分钟。
- **成功**：出现 `STAGE_OK batch=user-262-to-19-<时间>`，随后是 `Result=success ExecMainStatus=0`。把批次名记下来，后面要用。
- 输出里的“中转线路地址”和“与两站相关的定时器”两行要交给用户看。可以重复暂存：每次生成新批次，已复制且内容一致的云端对象会直接复用；提交时只用最新的批次名。
- 如果停在“旧站个人目录一直在变化”，说明她可能正在用旧站，或旧站后台在写她的数据。不要重试，交给用户。

## 第 3 步：正式提交（新站停服约一分钟）

**只有用户在当次明确交代“现在提交”时才执行。**这一步会让新站全体用户中断大约一分钟。

```bash
python3 deploy/migrations/user-262/drive.py apply <第 2 步的批次名> --confirm-downtime
```

- **成功**：出现 `APPLY_OK batch=…`，随后是 `Result=success ExecMainStatus=0`。
- 如果停在“定时任务正在运行或 10 分钟内要运行”，说明两站的备份等定时任务正在运行或即将运行，这时新站没有停服，也没有任何改动。等它跑完、离下次运行还有 10 分钟以上时再提交。
- 如果停在“旧站数据在暂存后有变化”，说明暂存之后她或旧站后台又写了数据，这时新站没有停服，也没有任何改动。用户若交代过“暂存后立刻提交”，可以先重新执行第 2 步，再立刻用新的批次名执行本步；否则交给用户。
- 其他 `STOP` 都要原样交给用户。提交中途失败时，脚本会把新站账号目录放回原样，并重新启动服务；输出里会写明是否已放回。
- 既没有 `APPLY_OK` 也没有 `STOP`（例如任务被中断）：先执行第 4 步复核，看实际状态，**不要重新提交**。脚本在停服期间会先把目录和服务恢复到一致状态，然后才响应中断。

## 第 4 步：复核（只读）

```bash
python3 deploy/migrations/user-262/drive.py verify <批次名>
```

- **成功**：出现 `VERIFY_OK batch=…`。完整输出交给用户。

## 回退（只在用户要求时）

把新站账号恢复成迁移前的空目录。迁入的目录留在批次目录里，云端对象保留。同样会让新站停服约一分钟。

```bash
python3 deploy/migrations/user-262/drive.py rollback <批次名> --confirm-downtime
```
