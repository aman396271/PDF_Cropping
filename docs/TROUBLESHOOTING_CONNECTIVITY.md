# 连接故障排查手册

> 本文档记录 MirrorScore 项目实际踩坑经验，适用于 Claude + Codex + Aliyun ECS 协作场景。

---

## 一、SSH 断连 / 无法连接

### 症状识别

| 现象 | 可能原因 |
|------|---------|
| `ssh` 命令挂起，无任何输出 | SSH 密钥权限被污染（Codex 沙盒写入） |
| `Bad permissions ... CodexSandboxUsers` | Codex 沙盒用户组污染了 `~/.ssh/id_ed25519` |
| `Connection closed by remote host` | 服务器安全组/fail2ban 临时封禁，或 SSH 超时 |
| `Permission denied (publickey,password)` | 当前 shell（Git Bash）的密钥与服务器不匹配 |
| wezterm pane 命令有输入无输出 | MOTD 占满视口，输出被 scroll 到不可见区域 |
| `~C` `~.` 出现在 pane 中 | 误触 SSH 逃逸序列，导致 SSH 进入命令模式 |

---

### 修复方法

#### 1. SSH 密钥权限被 Codex 沙盒污染

```powershell
# 检查当前权限
icacls C:\Users\%USERNAME%\.ssh\id_ed25519

# 移除所有继承权限，仅保留当前用户
icacls C:\Users\%USERNAME%\.ssh\id_ed25519 /remove:g "FCL25606\CodexSandboxUsers" /inheritance:r
icacls C:\Users\%USERNAME%\.ssh\id_ed25519 /grant:r "%USERNAME%:(F)"

# 验证：只应有当前用户的 (F) 权限
icacls C:\Users\%USERNAME%\.ssh\id_ed25519
```

> **根因**：Codex 以 `CodexSandboxUsers` 沙盒用户身份运行，若 Codex 任务访问了 `~/.ssh/` 目录（如通过 git 操作），会给密钥文件添加沙盒用户权限，导致 OpenSSH 拒绝使用该密钥。

#### 2. 从 Git Bash 无法 SSH（密钥不匹配）

Git Bash 的密钥与 Windows 原生 SSH 使用不同的 agent。**正确做法**：

```bash
# 错误：从 Git Bash 直接 ssh（密钥不同）
ssh root@47.111.24.34  # → Permission denied

# 正确：通过 wezterm cmd.exe pane 使用 Windows SSH
wezterm cli send-text --pane-id <ID> "ssh -o ServerAliveInterval=60 -o ServerAliveCountMax=120 root@47.111.24.34
"
```

或用 Python subprocess（Windows SSH 有密钥，Git Bash 没有）：
```python
import subprocess
proc = subprocess.Popen(
    ['ssh', '-o', 'StrictHostKeyChecking=no', '-o', 'ConnectTimeout=30',
     'root@47.111.24.34', 'your_command'],
    stdout=subprocess.PIPE, stderr=subprocess.PIPE
)
out, err = proc.communicate(timeout=60)
```

> **注意**：Python `subprocess` 调用的是 Windows `ssh.exe`（`C:\Windows\System32\OpenSSH\ssh.exe`），使用 `~/.ssh/id_ed25519`，与 wezterm cmd.exe pane 一致，但与 Git Bash 的 ssh 不同。

#### 3. wezterm pane 命令有输入无输出

```bash
# 问题：MOTD 占满 59 行视口，命令输出 scroll 到视口外
# 解决：先 clear，再发命令
wezterm cli send-text --pane-id <ID> "clear
"
sleep 2
wezterm cli send-text --pane-id <ID> "your_command
"
sleep 5
wezterm cli get-text --pane-id <ID> 2>&1 | grep -v "^[[:space:]]*$" | tail -10
```

#### 4. 误触 SSH 逃逸序列 `~C` / `~.`

```bash
# 现象：pane 中出现 ~C 或 ~. 标记
# ~C = SSH command channel（无害，按 Enter 退出）
# ~. = 断开 SSH（如果成功，会回到 cmd.exe prompt）

# 发送真正的 Ctrl+C（中断远程进程）：
printf '\003' | wezterm cli send-text --pane-id <ID>

# 注意：`$'\003'` 在 bash 中正确扩展为 Ctrl+C 字节
# 但 wezterm send-text 通过 stdin 接收时，用 printf 更可靠
```

#### 5. 创建新的干净 SSH pane

```bash
# 创建新 tab 的 cmd.exe pane
NEW_PANE=$(wezterm cli spawn -- cmd.exe)
echo "New pane: $NEW_PANE"

# 等待 cmd.exe 就绪后再 SSH
sleep 2
wezterm cli send-text --pane-id $NEW_PANE "ssh -o ServerAliveInterval=60 -o ServerAliveCountMax=120 -o StrictHostKeyChecking=no root@47.111.24.34
"
sleep 12  # 等待 MOTD 显示完毕

# 验证连接
wezterm cli get-text --pane-id $NEW_PANE 2>&1 | grep -v "^[[:space:]]*$" | tail -5
```

---

## 二、服务器部署

### gitclone.com 镜像延迟问题

**症状**：`git pull` 返回 "Already up to date"，但 GitHub 上有新 commit。

**解决**：临时切换回 GitHub 直连：
```bash
cd /opt/mirror-score
git remote set-url origin https://github.com/aman396271/mirror-score.git
git pull origin main
# 拉完后可改回镜像（中国服务器用）：
# git remote set-url origin https://gitclone.com/github.com/aman396271/mirror-score.git
```

### git pull 报本地修改冲突

**症状**：`error: Your local changes to the following files would be overwritten by merge`

**解决**：强制覆盖（适用于服务器，本地改动无需保留）：
```bash
cd /opt/mirror-score
git reset --hard HEAD
git clean -fd
git pull origin main
```

### docker compose 容器命名冲突

**症状**：`Error response from daemon: Conflict. The container name "..." is already in use`

**解决**：先 down 再 up：
```bash
cd /opt/mirror-score
docker compose down
docker compose up -d
```

### docker-compose.yml 环境变量丢失

`git reset --hard` 后本地修改（包括 env 变量）会丢失。**解决**：从运行中的旧容器提取：
```bash
docker exec mirror-score-backend-1 env | grep -E "DASHSCOPE|ALIPAY"
```

然后用 base64 写回 docker-compose.yml（避免特殊字符转义问题）：
```python
import base64, subprocess
compose_content = "..."  # 含 env vars 的完整 yaml
b64 = base64.b64encode(compose_content.encode()).decode()
cmd = f"python3 -c \"import base64; open('/opt/mirror-score/docker-compose.yml','wb').write(base64.b64decode('{b64}')); print('OK')\""
subprocess.run(['ssh', 'root@47.111.24.34', cmd], capture_output=True, timeout=30)
```

### 绕过 nohup 超时执行长时间构建

```bash
# 通过 Python subprocess 在后台启动构建
nohup bash -c "cd /opt/mirror-score && docker compose up -d --build" > /tmp/deploy.log 2>&1 &

# 查看构建日志
tail -f /tmp/deploy.log
```

---

## 三、Codex 通信规则

### 标准调用方式（必须同步）

```bash
CCB_CALLER=manual ask codex "你的指令"
```

> **严禁**后台异步方式（`ask codex ... &` 或 `Start-Process`），必须阻塞等待结果。

### Codex 超时 / 无响应处理

```bash
# 1. 删除临时 session 文件
rm -f .ccb/.codex-session.tmp

# 2. 重启 Codex 会话
autonew codex
sleep 10

# 3. 重试一次
CCB_CALLER=manual ask codex "你的指令"

# 4. 仍失败则自己直接完成，不再等 Codex
```

### 查看 Codex 最新输出

```bash
# 方法 1：pend（CCB 标准命令）
pend codex

# 方法 2：直接读 pane 0
wezterm cli get-text --pane-id 0 | tail -30

# 方法 3：读 task output 文件
cat <output-file-path>
```

### Codex 文件写入常见问题

- Codex 会话在 Windows 路径下运行，文件路径用 `\` 但项目用 `/`，二者等价
- 大文件一次性写入可能失败（patch 拒绝），Codex 会自动拆分成多次追加
- Codex 生成代码含中文时，**必须验证文件编码**：

```bash
python3 -c "
with open('backend/main.py', 'rb') as f:
    content = f.read()
try:
    content.decode('utf-8')
    print('UTF-8 OK')
except UnicodeDecodeError:
    print('ENCODING ERROR - need base64 transfer')
"
```

---

## 四、文件安全传输（base64 方案）

当含中文的文件被 Windows GBK 环境污染时，用 base64 绕过编码问题：

```python
# 本地：生成 base64
import base64
with open('backend/main.py', 'rb') as f:
    b64 = base64.b64encode(f.read()).decode()

# 服务器：解码写入（通过 Python subprocess SSH）
cmd = f"python3 -c \"import base64; open('/opt/mirror-score/backend/main.py','wb').write(base64.b64decode('{b64}')); print('written OK')\""
subprocess.run(['ssh', 'root@47.111.24.34', cmd], ...)

# 验证语法
subprocess.run(['ssh', 'root@47.111.24.34',
    "python3 -c \"import ast; ast.parse(open('/opt/mirror-score/backend/main.py').read()); print('syntax OK')\""], ...)
```

---

## 五、SSH 标准连接命令

```bash
# 每次操作前必须使用（防止长时间操作断连）
ssh -o ServerAliveInterval=60 -o ServerAliveCountMax=120 root@47.111.24.34
```

- `ServerAliveInterval=60`：每 60 秒发送一次 keepalive 包
- `ServerAliveCountMax=120`：最多允许 120 次无响应（共 2 小时）

---

## 六、快速诊断清单

```
□ SSH 密钥权限 → icacls 检查，移除 CodexSandboxUsers
□ 连接来源     → 必须从 Windows cmd.exe pane (wezterm) 或 Python subprocess
□ pane 输出    → clear 后再发命令；或用 | grep -v "^[[:space:]]*$" | tail -10
□ git 状态     → reset --hard + clean -fd + pull（服务器）
□ 容器环境变量 → docker exec <container> env 提取后 base64 写入 compose
□ Codex 断联   → rm .ccb/.codex-session.tmp + autonew codex
```
