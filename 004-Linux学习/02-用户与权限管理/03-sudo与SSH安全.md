# 03 sudo 与 SSH 安全登录

## sudo：最小权限，而非免密 root

使用 `visudo` 编辑 sudo 规则，它会在保存时校验语法；不要直接用普通编辑器改 `/etc/sudoers`。

```bash
sudo visudo
# 允许 deploy 仅重启指定服务（示例；路径应以 command -v systemctl 确认）
deploy ALL=(root) /usr/bin/systemctl restart myapp, /usr/bin/systemctl status myapp
```

`NOPASSWD` 只在自动化确实需要且命令范围足够窄时使用。允许 `ALL` 等于把 root 权限交出去，不能称为最小权限。

## SSH 密钥登录的原理

密钥对包含：私钥留在客户端，公钥放在服务器 `~/.ssh/authorized_keys`。服务器用公钥验证客户端是否拥有对应私钥，因此私钥绝不能上传或发送给别人。

```bash
# 在自己的本地电脑生成（不要在服务器生成后把私钥下载回来）
ssh-keygen -t ed25519 -a 100 -C "laptop-2026"

# 将公钥安装到服务器（首次仍需密码）
ssh-copy-id -i ~/.ssh/id_ed25519.pub deploy@server.example.com
ssh deploy@server.example.com
```

## 服务器端权限与配置

```bash
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys
sudo sshd -t                       # 修改配置后先做语法检测
sudo systemctl reload ssh           # Ubuntu 服务通常叫 ssh
```

配置文件常在 `/etc/ssh/sshd_config` 或 `/etc/ssh/sshd_config.d/*.conf`。确认密钥可用、保留当前会话后，再考虑：

```text
PermitRootLogin no
PasswordAuthentication no
```

修改 SSH 端口不是安全的核心；密钥认证、禁用 root 密码登录、限制防火墙来源、及时更新才更重要。若需更改端口，要先放行新端口并在第二个终端验证登录成功，最后才关闭旧端口。

## 客户端配置减少出错

```sshconfig
# ~/.ssh/config
Host my-vps
  HostName 203.0.113.10
  User deploy
  IdentityFile ~/.ssh/id_ed25519
  IdentitiesOnly yes
```

然后使用 `ssh my-vps`。`203.0.113.10` 是文档保留地址，替换成自己的服务器地址。

## 动手练习

1. 在练习机生成一个 ed25519 密钥，查看 `.pub` 与私钥文件的差异。
2. 用 `ssh -v 主机` 观察认证过程（注意输出里不要分享敏感路径以外的信息）。
3. 在一台测试服务器上验证 `sshd -t`，再 reload，而不是先 restart。

## 本节重点

- 先验证密钥登录，再禁用密码；始终保留一条可用会话。
- `visudo`、`sshd -t` 是两项关键的变更前检查。
