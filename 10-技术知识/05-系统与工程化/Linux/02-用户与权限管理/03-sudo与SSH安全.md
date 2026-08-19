# 03 `sudo` 与 SSH 安全登录

## 学习目标

- 理解 `su`、`sudo` 和 root Shell 的差别。
- 使用 `visudo` 设计、验证最小 sudo 权限。
- 理解 SSH 的客户端、服务端、主机密钥和用户密钥。
- 安全生成、安装和管理 SSH 密钥。
- 按可回滚顺序加固 SSH，避免把自己锁在服务器外。

## `sudo` 的真实含义

`sudo` 历史上常被解释为 *superuser do*，但它实际能按策略以其他用户执行命令，默认目标通常是 root。把它理解为“按 sudoers 策略以替代用户执行”更准确。

```bash
sudo -l                  # -l=list，列出当前用户被允许执行的规则
sudo -u myapp id         # -u=user，以 myapp 身份执行只读 id
sudo -k                  # -k=kill cached credentials，使当前认证时间戳失效
```

`sudo --preserve-env=NAME command` 是保留指定环境变量的语法形式，其中 `NAME` 和 `command` 都必须替换；它可能带来注入风险，因此不放进可直接复制的代码块，也不应把整个环境无条件传给高权限程序。

## `su`、`sudo` 与 root Shell

| 方式 | 含义 | 适用场景 | 风险 |
| --- | --- | --- | --- |
| `su - user` | 切换为目标用户并加载登录环境 | 调试目标用户环境 | 会打开新的长期 Shell |
| `sudo command` | 以策略允许的身份执行一条命令 | 日常系统管理 | 作用范围较小、可审计 |
| `sudo -i` | 打开 root 登录 Shell | 少量需要连续 root 操作的维护场景 | 容易忘记自己仍是 root |

日常优先使用单条 `sudo`，命令前先确认路径和变更范围。

## 为什么必须用 `visudo`

`visudo` 是 *vi sudoers* 的历史组合命名，作用重点不是编辑器，而是锁定文件并在保存时检查语法。

```bash
sudo visudo -c                     # -c=check，检查主 sudoers 及包含文件
sudo visudo -f /etc/sudoers.d/deploy-myapp  # -f=file，安全编辑单独规则文件
```

不要直接用普通编辑器修改 `/etc/sudoers`；语法错误可能让所有 sudo 权限失效。

## 最小授权示例

假设部署用户只需要查看和重启一个固定服务：

```sudoers
# /etc/sudoers.d/deploy-myapp
Cmnd_Alias MYAPP_CONTROL = /usr/bin/systemctl status myapp.service, \
                           /usr/bin/systemctl restart myapp.service
deploy ALL=(root) MYAPP_CONTROL
```

配置后验证：

```bash
sudo visudo -cf /etc/sudoers.d/deploy-myapp  # -c=check，-f=file，只校验该规则
sudo -l -U deploy                            # -U=user，查看 deploy 的最终规则；需相应权限
```

重要边界：如果 `deploy` 能修改 `myapp.service`、`ExecStart` 指向的脚本、环境文件或可执行程序，那么“只允许重启服务”仍可能等价于提权。最小授权必须同时保护完整执行链。

`NOPASSWD` 不是自动化的默认答案。确需使用时只允许不可注入的精确命令，并完成安全评审。

## SSH 中的四个角色

SSH 是 *Secure Shell*。

| 对象 | 所在位置 | 用途 |
| --- | --- | --- |
| SSH 客户端 | 本地电脑 | 发起连接 |
| SSH 服务端 `sshd` | 远程服务器 | 接受和认证连接 |
| 主机密钥 host key | 远程服务器 | 证明“这台服务器是谁” |
| 用户密钥 user key | 私钥在客户端、公钥在服务端 | 证明“登录者拥有对应私钥” |

第一次连接显示的主机指纹用于防止中间人攻击，不应无脑输入 yes。对重要服务器，应通过云控制台、管理员或可信渠道核对指纹。

## 生成用户密钥

`ssh-keygen` 是 SSH key generator。

在自己的客户端执行：

```bash
ssh-keygen -t ed25519 -a 100 -C 'laptop-2026'  # -t=type；-a=KDF rounds；-C=comment
```

交互时：

- 保存到默认路径或明确的专用路径。
- 为私钥设置高质量口令。
- `.pub` 是公钥，可以安装到服务器。
- 无 `.pub` 后缀的是私钥，绝不能上传、提交 Git 或发送给别人。

查看公钥指纹：

```bash
ssh-keygen -lf ~/.ssh/id_ed25519.pub  # -l=list fingerprint，-f=file
```

## 安装公钥

`ssh-copy-id` 表示把身份公钥复制到远端授权文件：

```bash
ssh-copy-id -i ~/.ssh/id_ed25519.pub deploy@server.example.com  # -i=identity file；首次通常需现有认证
ssh -i ~/.ssh/id_ed25519 deploy@server.example.com              # -i=identity file，测试密钥登录
```

域名是示例，替换为自己的测试服务器。安装后先保持原会话不关，再打开第二个终端测试。

服务端权限通常应为：

```bash
chmod 700 ~/.ssh                  # owner=rwx，其他人无权限
chmod 600 ~/.ssh/authorized_keys  # owner=rw，其他人无权限
ls -ld ~/.ssh ~/.ssh/authorized_keys  # 验证目录和文件权限
```

这些命令应以被登录用户身份执行；错误 owner 也会导致公钥认证失败。

## `ssh-agent`：避免反复输入私钥口令

```bash
eval "$(ssh-agent -s)"           # 启动 agent 并让当前 Shell 导入环境；只执行本机可信输出
ssh-add ~/.ssh/id_ed25519        # 把解锁后的密钥加入 agent
ssh-add -l                       # -l=list fingerprints，查看已加载密钥
ssh-add -D                       # -D=delete all，从 agent 移除全部密钥
```

桌面系统可能已经自动提供 agent。转发 agent（`ssh -A`）会扩大远程主机滥用本地身份的风险，除非理解信任边界，否则不要默认启用。

## 客户端配置

```sshconfig
# ~/.ssh/config
Host my-vps
    HostName server.example.com
    User deploy
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
    ServerAliveInterval 30
```

字段说明：

- `Host`：本地别名。
- `HostName`：真实域名或 IP。
- `User`：远端用户名。
- `IdentityFile`：私钥路径。
- `IdentitiesOnly yes`：只尝试明确配置的身份，避免 agent 中密钥过多。
- `ServerAliveInterval`：客户端定期发送保活消息的秒数。

```bash
chmod 600 ~/.ssh/config  # 限制客户端配置权限
ssh my-vps               # 使用别名连接
ssh -G my-vps | less     # -G=print configuration，查看展开后的最终客户端配置
```

## 主机指纹与 `known_hosts`

SSH 客户端把已接受的主机密钥记录在 `~/.ssh/known_hosts`。服务器重装、域名指向变化或中间人攻击都可能触发指纹变化警告。

```bash
ssh-keygen -F server.example.com  # -F=find，查找已记录主机条目
ssh-keygen -R server.example.com  # -R=remove，移除旧条目；仅在可信渠道确认服务器确已换钥后执行
```

不要把删除条目当作处理指纹告警的第一步。先核实为什么改变。

## SSH 客户端排错

```bash
ssh -v deploy@server.example.com    # -v=verbose，显示连接和认证摘要
ssh -vv deploy@server.example.com   # 更详细；输出可能含用户名、路径和主机信息，分享前脱敏
ssh -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 deploy@server.example.com  # 明确只用一个私钥
```

调试顺序：DNS/IP → TCP 端口 → 主机指纹 → 用户名 → 私钥权限/口令 → 服务端授权文件 → 服务端日志。

## 服务端配置加固

OpenSSH 服务端主配置常在 `/etc/ssh/sshd_config`，也可能加载 `/etc/ssh/sshd_config.d/*.conf`。

变更前：

1. 保留当前 SSH 会话。
2. 确认云控制台/救援入口。
3. 确认普通用户密钥已能在第二个终端登录。
4. 备份配置。

```bash
sudo cp -a /etc/ssh/sshd_config /etc/ssh/sshd_config.bak  # 备份并保留属性
sudoedit /etc/ssh/sshd_config.d/10-hardening.conf         # 编辑独立 drop-in；目录/支持情况需先确认
```

示例配置：

```sshconfig
# 只有确认密钥登录可靠后才启用
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
```

生效前检查与回滚：

```bash
sudo sshd -t                         # -t=test mode，语法错误时不输出成功信息而返回非零
sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication) '  # -T=effective config
sudo systemctl reload ssh            # Ubuntu/Debian 常见 unit 名称；reload 避免中断现有连接
sudo systemctl reload sshd           # RHEL 系常见 unit 名称；不要两条都盲目执行
```

按自己的发行版只执行对应 service。随后立即在新终端验证密钥登录；失败则利用保留会话恢复备份或修正 drop-in。

修改端口只能减少扫描噪声，不是核心安全措施。密钥认证、禁用直接 root 登录、限制来源、防火墙、及时更新和日志监控更重要。

## 常见错误

- `Permission denied (publickey)`：用户名错误、未使用正确私钥、公钥未安装、目录/文件 owner 或 mode 错误、服务端策略拒绝。
- `Too many authentication failures`：agent 提供太多密钥；配置 `IdentitiesOnly yes` 和明确 `IdentityFile`。
- `REMOTE HOST IDENTIFICATION HAS CHANGED`：先通过可信渠道核对主机是否重装/换钥，不要直接删除记录。
- 修改配置后新连接失败：使用保留会话查看 `journalctl -u ssh` 或 `journalctl -u sshd`，修正后再次 `sshd -t`。

## 动手练习

1. 用 `sudo -l` 阅读自己的授权范围。
2. 在本机生成专用测试密钥，并识别私钥、公钥和指纹。
3. 为测试服务器配置 SSH 别名，用 `ssh -G` 查看最终配置。
4. 用 `ssh -v` 观察 DNS、连接、主机验证和用户认证阶段。
5. 在练习服务器按“备份 → 编辑 drop-in → `sshd -t` → reload → 第二会话验证”完成一次安全变更。

## 自测

1. 为什么“允许重启一个服务”仍可能造成提权？
2. 主机密钥和用户密钥分别证明什么？
3. 为什么私钥应设置口令，而公钥可以放到服务器？
4. 为什么 SSH 加固时要保留原会话？
5. 修改 SSH 端口为什么不能替代真正的安全措施？

## 本节重点

- sudo 最小授权必须保护从规则到可执行文件的完整链路。
- SSH 安全同时依赖服务器身份验证和用户身份验证。
- SSH/防火墙变更固定遵循“保留会话、语法检查、reload、新连接验证、可回滚”。
