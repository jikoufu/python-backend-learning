# 02 防火墙与 SSH 隧道

## 概念：云安全组与主机防火墙是两层

云服务器通常同时有云平台安全组和操作系统防火墙；流量必须同时通过。最小暴露原则：公网通常只开放 `22/SSH`（最好限制来源 IP）、`80/HTTP`、`443/HTTPS`；数据库、Redis、内部管理端口应仅私网或本机可访问。

## Ubuntu：UFW 安全操作顺序

```bash
sudo ufw status verbose
sudo ufw allow from 203.0.113.5 to any port 22 proto tcp # 示例办公出口 IP
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw numbered
```

远程启用 UFW 之前**先**放行当前 SSH 来源和端口；保持当前 SSH 会话，在新终端确认仍可连接。删除规则使用编号：`sudo ufw delete 编号`，避免删除错规则。

RHEL 系通常使用 firewalld：

```bash
sudo firewall-cmd --list-all
sudo firewall-cmd --add-service=https --permanent
sudo firewall-cmd --reload
```

不要同时混用 ufw、firewalld 和手写 iptables/nftables 规则，先确认系统正在使用哪一个管理工具。

## SSH 隧道：安全访问内部服务

```bash
# 本地 13306 转发到远程主机本机 MySQL 3306
ssh -N -L 13306:127.0.0.1:3306 deploy@server.example.com

# 经跳板机访问内网 db.internal:5432
ssh -N -L 15432:db.internal:5432 deploy@bastion.example.com
```

之后在本机连接 `127.0.0.1:13306`。`-N` 表示不执行远程命令，仅建立隧道。隧道减少了数据库对公网暴露的需要；但仍应使用数据库账号、强密码和访问控制。

## 动手练习

1. 在实验机读取当前 UFW 状态；若无 UFW，不要为了练习在生产机安装。
2. 画出“浏览器 → 443 → Nginx → 127.0.0.1:8000 应用”的流量路径，并标出每层应允许什么。
3. 解释为什么不能仅靠把 SSH 改成非 22 端口来保证安全。

## 本节重点

- 先允许必要流量，再启用防火墙；远程变更必须有回滚入口。
- SSH 隧道是访问内网数据库/管理端口的常用安全方式。
