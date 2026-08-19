# 02 防火墙与 SSH 隧道

防火墙的目标不是“把所有端口都关掉”，而是明确谁可以通过哪个协议访问哪个服务。远程修改防火墙最重要的原则是：先保留管理通道和回滚手段，再应用新策略。

> 本章包含系统级变更命令。第一次练习应使用可重建的虚拟机，并确保拥有虚拟控制台或云平台串行控制台。不要直接在唯一的生产 SSH 会话里试验。

## 学习目标

- 理解云安全组、主机防火墙、服务监听和应用鉴权的职责边界。
- 在 Ubuntu 上安全查看和管理 UFW，在 RHEL 系上管理 firewalld。
- 看懂 nftables 的规则集，但不混用多个规则管理器。
- 使用 SSH 本地、远程和动态端口转发。
- 在防火墙变更前验证 SSH 端口，并制定回滚方案。

## 1. 四道不同的访问控制关卡

一条公网请求常会经过：

```text
云安全组/网络 ACL
  ↓
Linux 主机防火墙
  ↓
程序监听地址和端口
  ↓
应用认证与授权
```

它们不能互相替代：

- **云安全组**位于云平台网络边界，包可能还没到主机就被丢弃。
- **主机防火墙**由 Linux 内核执行，保护单台主机。
- **监听地址**决定程序接受哪些本地接口上的连接。
- **应用鉴权**决定连上服务之后能做什么。

例如，程序只监听 `127.0.0.1:8000` 时，即使放行防火墙的 8000 端口，其他主机仍不能直接访问。反过来，程序监听 `0.0.0.0:8000` 也不代表公网一定可达。

## 2. 防火墙的基本概念

防火墙通常根据以下字段匹配数据包：

- 方向：入站（input）、转发（forward）、出站（output）。
- 协议：TCP、UDP、ICMP 等。
- 源地址、目标地址。
- 源端口、目标端口。
- 连接状态与入/出接口。

常见动作：

- `accept`/`allow`：允许。
- `drop`/`deny`：静默丢弃，客户端常表现为超时。
- `reject`：明确拒绝，客户端较快收到错误。

`nftables` 是现代 Linux 内核防火墙框架；UFW 和 firewalld 是更易操作的管理层，通常会生成底层 nftables 规则。`iptables` 是旧教程常见的管理方式，现代系统可能通过兼容层落到 nftables。

> 不要同时用 UFW、firewalld、`nft` 和 `iptables` 修改同一台机器的规则。先确定谁是权威管理器，否则规则可能互相覆盖或在重启后消失。

## 3. 变更前的只读盘点

以下命令不修改规则：

```bash
sudo ss -ltnp                         # ss 常用助记 socket statistics；查看 TCP 监听地址、端口和进程
sudo ss -lunp                         # -u=UDP；查看 UDP 监听；注意不是 -d，-d 在 ss 中表示 DCCP
systemctl is-active ufw               # systemctl=system+ctl，ctl 是 control 惯例缩写；is-active=查询 UFW 服务是否活动
systemctl is-active firewalld         # firewalld=动态防火墙守护进程；查询是否活动
command -v ufw                        # command 不是缩写；-v=返回命令路径，判断 UFW 是否安装
command -v firewall-cmd               # firewall-cmd=firewall command；判断 firewalld 客户端是否安装
sudo nft list ruleset                 # nft 是 nftables 命令名，不是严格缩写；list ruleset=只读列出当前规则集
```

`nft list ruleset` 的输出可能包含容器平台、VPN 或云代理创建的规则。不要因为看不懂就清空规则集。

盘点时回答四个问题：

1. 当前 SSH 服务到底监听哪个端口和地址？
2. 云安全组允许哪些来源访问该端口？
3. 主机使用哪个防火墙管理器？
4. 是否存在不应暴露到公网的数据库、缓存或调试端口？

## 4. Ubuntu：UFW

`UFW` 是 *Uncomplicated Firewall*，即简化防火墙。它提供相对直观的规则管理接口。

### 4.1 先查看，不修改

```bash
sudo ufw status verbose               # status=状态；verbose=详细，查看启用状态、默认策略和规则
sudo ufw status numbered              # numbered=为规则显示编号；这是删除指定规则前的正确查看方式
sudo ufw show added                    # show added=显示通过 UFW 添加的规则声明；只读
```

如果显示 `Status: inactive`，说明 UFW 未启用；但系统仍可能存在 firewalld、nftables、云安全组或其他策略。

### 4.2 远程启用的安全顺序

假设当前 SSH 端口是 `22`，可信管理来源示例为文档专用地址 `203.0.113.5`。必须换成自己的固定公网出口地址；动态 IP 场景应先设计 VPN、跳板机或控制台恢复方案。

```bash
sudo ss -ltnp 'sport = :22'           # 只读确认 sshd 当前确实监听 TCP 22；若端口不同必须替换
sudo ufw allow from 203.0.113.5 to any port 22 proto tcp # 系统变更：仅允许示例来源访问 TCP 22；先换成真实可信来源
sudo ufw status numbered              # 只读复核规则编号、来源、端口和协议是否正确
sudo ufw enable                       # 系统变更：启用 UFW；远程执行可能断联，必须已有控制台和回滚入口
sudo ufw status verbose               # 只读确认启用状态、默认策略和实际规则
```

启用后保持当前会话不关闭，另开一个终端验证可以重新登录。只有新会话成功后才结束旧会话。

如果无法限制来源，但业务确实需要从变化的地址管理，最低限度可以放行实际 SSH 端口：

```bash
sudo ufw allow 22/tcp                  # 系统变更：允许任意来源访问 TCP 22；暴露面较大，应配合密钥认证和禁用密码登录
```

不要机械照抄 `22`。先从 `ss` 和 SSH 服务配置确认端口。

### 4.3 放行业务端口

```bash
sudo ufw allow 80/tcp                  # 系统变更：允许 HTTP 的 TCP 80 入站
sudo ufw allow 443/tcp                 # 系统变更：允许 HTTPS 的 TCP 443 入站
sudo ufw allow from 10.0.0.0/8 to any port 5432 proto tcp # 系统变更：仅允许示例私网访问 PostgreSQL 5432；按真实网段调整
sudo ufw status numbered              # 只读复核规则；正确语法是 status numbered，不是 ufw numbered
```

数据库端口通常不应对整个公网开放。更合适的方式是私网、VPN、SSH 隧道或受控跳板机。

### 4.4 删除规则与回滚

先获取编号，再删除；删除后编号会重新排列，所以每次只删一条并重新查看：

```bash
sudo ufw status numbered              # 只读列出当前编号；记录要删除规则的完整来源、端口和协议
sudo ufw delete 3                     # 系统变更：删除当前编号 3；示例编号不得直接照抄
sudo ufw status numbered              # 只读重新获取编号，确认目标规则已删除且其他规则仍在
```

也可以按完整规则表达式删除，适合规则唯一且确认无误时：

```bash
sudo ufw delete allow 80/tcp           # 系统变更：删除允许 TCP 80 的匹配规则；执行前确认没有同类 IPv4/IPv6 差异
```

紧急回滚可在云控制台而非失效的 SSH 会话中执行：

```bash
sudo ufw disable                       # 系统变更：禁用 UFW 作为临时恢复手段；恢复连接后应修正规则并重新启用
```

`ufw reset` 会删除已有 UFW 规则并恢复默认状态，影响范围较大，本教程不把它作为常规练习命令。

## 5. RHEL 系：firewalld

firewalld 不是缩写，名称意为 firewall daemon（防火墙守护进程）。`firewall-cmd` 是它的命令行客户端。

firewalld 用 zone（区域）表达接口或来源的信任级别，并区分：

- **runtime**：当前运行配置，重载或重启后可能丢失。
- **permanent**：持久配置，需要 reload 后进入运行配置。

### 5.1 只读检查

```bash
sudo firewall-cmd --state             # --state=查看 firewalld 是否运行
sudo firewall-cmd --get-active-zones  # --get-active-zones=查看活动 zone 及绑定接口/来源
sudo firewall-cmd --get-default-zone  # --get-default-zone=查看默认 zone
sudo firewall-cmd --list-all          # --list-all=列出默认 zone 的接口、服务、端口和来源
sudo firewall-cmd --zone=public --list-all # --zone=public=指定区域；查看 public zone 完整规则
```

先确认网卡属于哪个 zone；修改了错误的 zone，规则看似存在却不会作用于目标流量。

### 5.2 安全添加规则

建议先添加 runtime 规则并验证，再写入 permanent：

```bash
sudo firewall-cmd --zone=public --add-service=https # 系统变更：运行时允许预定义 HTTPS 服务；重载后消失
sudo firewall-cmd --zone=public --query-service=https # 只读查询运行时规则是否允许 HTTPS；成功通常输出 yes
sudo firewall-cmd --zone=public --add-service=https --permanent # 系统变更：把 HTTPS 写入持久配置，尚未自动改变其他规则
sudo firewall-cmd --reload            # 系统变更：重新载入持久配置；远程操作前确认 SSH 规则已持久化
sudo firewall-cmd --zone=public --list-all # 只读复核重载后的最终状态
```

允许自定义端口：

```bash
sudo firewall-cmd --zone=public --add-port=8443/tcp # 系统变更：运行时允许 TCP 8443，适合先验证
sudo firewall-cmd --zone=public --add-port=8443/tcp --permanent # 系统变更：将 TCP 8443 写入持久配置
```

删除规则：

```bash
sudo firewall-cmd --zone=public --remove-port=8443/tcp # 系统变更：从运行时配置删除 TCP 8443
sudo firewall-cmd --zone=public --remove-port=8443/tcp --permanent # 系统变更：从持久配置删除 TCP 8443
```

`--reload` 以持久配置重建运行配置。如果你只添加了 runtime SSH 放行，却随后 reload，可能导致远程断联。

## 6. nftables：看懂底层规则

`nft` 是 nftables 的用户态命令名，并非需要背诵的英文缩写。其核心层次是：

```text
table（表）
└── chain（链，挂接 input/output/forward 等处理点）
    └── rule（按顺序匹配的数据包规则）
```

安全的只读命令：

```bash
sudo nft list ruleset                 # list ruleset=列出完整规则集；只读但可能包含内部网络信息
sudo nft list tables                  # list tables=只列出现有表，先了解规则由谁创建
```

本教程不提供直接追加或清空 nftables 规则的练习，因为 UFW、firewalld、Docker、Kubernetes 和 VPN 都可能管理这些规则。尤其不要执行 `nft flush ruleset`：它会清空整套规则，可能造成服务暴露或远程断联。

## 7. 为什么开放规则后仍然访问不了

按以下顺序查证：

```bash
sudo ss -ltnp 'sport = :443'          # 第 1 步：确认目标主机真的有进程监听 TCP 443，以及监听地址
sudo ufw status numbered              # Ubuntu 第 2 步：确认 UFW 是否启用及规则是否匹配来源和协议
sudo firewall-cmd --get-active-zones  # RHEL 第 2 步：确认网卡属于哪个 firewalld zone
sudo firewall-cmd --zone=public --list-all # RHEL 第 3 步：只查看目标 zone，public 必须替换为真实活动 zone
curl -vk --connect-timeout 3 https://127.0.0.1/ # 第 4 步：仅本机临时诊断；-k 跳过证书校验，不应作为正常客户端配置
```

然后在另一台获授权的主机测试目标地址，并核对云安全组。若本机回环成功、远端超时，优先检查监听地址、主机防火墙、云安全组和网络路径。

> `curl -k` 中 `-k`/`--insecure` 会关闭证书可信性校验。这里只用于区分“服务是否回应”和“证书是否可信”；排障结束后必须移除，绝不能把它当作证书修复。

## 8. SSH 隧道的三个方向

`SSH` 是 *Secure Shell*。端口转发把一端的 TCP 监听安全地穿过 SSH 连接，送到另一端可访问的目标。它不是 VPN，默认只转发明确指定的 TCP 连接。

### 8.1 本地转发：`-L`

把**本机**端口映射到 SSH 服务器一侧能访问的目标。`-L` 可记为 *local forwarding*：

```bash
ssh -N -L 127.0.0.1:15432:db.internal:5432 deploy@bastion.example.com # -N=不执行远程命令；-L=本地转发；仅监听本机回环 15432
```

数据流：

```text
本机程序 → 127.0.0.1:15432 → SSH 加密连接 → 跳板机 → db.internal:5432
```

随后本机数据库客户端连接 `127.0.0.1:15432`。目标名 `db.internal` 通常由 SSH 服务器一侧解析，而不是本机解析。

更适合自动失败的写法：

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:15432:db.internal:5432 deploy@bastion.example.com # -o=option；端口绑定失败时立即退出，避免误以为隧道成功
```

### 8.2 远程转发：`-R`

让 SSH 服务器一侧的端口转发到客户端一侧可访问的目标。`-R` 可记为 *remote forwarding*：

```bash
ssh -N -R 127.0.0.1:18000:127.0.0.1:8000 deploy@server.example.com # -R=远程转发；远端仅回环监听 18000，转到本机 8000
```

这可用于临时让远程主机访问本地开发服务。远端能否绑定非回环地址还受 `sshd_config` 的 `GatewayPorts` 等配置约束。

### 8.3 动态转发：`-D`

在本机创建 SOCKS 代理。`-D` 可记为 *dynamic forwarding*：

```bash
ssh -N -D 127.0.0.1:1080 deploy@bastion.example.com # -D=动态转发；只监听本机回环 1080，避免向局域网暴露代理
curl --socks5-hostname 127.0.0.1:1080 https://example.com/ # --socks5-hostname=经代理解析域名；验证 SOCKS 隧道
```

SOCKS 是协议名，常解释为 *Socket Secure*。动态转发不是匿名工具，SSH 服务器和目标服务仍可能记录连接。

### 8.4 隧道的安全参数

```bash
ssh -N -T -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:15432:db.internal:5432 deploy@bastion.example.com # -T=不分配伪终端；每 30 秒发送保活；失败即退出
```

- 默认显式绑定 `127.0.0.1`，避免把转发端口暴露给局域网。
- 隧道只解决网络路径与传输保护，数据库仍需独立账号、最小权限和 TLS 策略。
- SSH 主机密钥校验不能随意关闭；首次连接应通过可信渠道核对指纹。
- 长期隧道需要受控服务管理和监控，不应用 `nohup` 随手常驻。

## 9. Ubuntu 与 RHEL 系差异

| 事项 | Ubuntu/Debian | RHEL/Rocky/AlmaLinux |
| --- | --- | --- |
| 常见防火墙前端 | UFW | firewalld |
| 常见底层框架 | nftables | nftables |
| SSH 服务 unit | 常见 `ssh.service` | 常见 `sshd.service` |
| SELinux | 通常未默认启用 | 通常默认 Enforcing |

RHEL 系中，即使防火墙允许端口，SELinux 也可能限制服务绑定非常规端口。不要用永久关闭 SELinux 作为修复；应查审计日志并配置正确的端口类型或策略。

只读检查：

```bash
getenforce                              # get enforce，不是严格缩写；显示 Enforcing、Permissive 或 Disabled
sudo ausearch -m AVC -ts recent         # ausearch=audit search；-m AVC=筛访问向量缓存拒绝；-ts recent=近期记录
```

## 10. 可控练习

### 练习 A：形成端口暴露清单

```bash
sudo ss -ltnp                         # 列出 TCP 监听；记录程序、地址和端口，不做任何删除或停止操作
sudo ss -lunp                         # 列出 UDP 监听；确认 -u 才是 UDP
```

为每个监听回答：业务是否需要、谁应访问、主机防火墙是否放行、云安全组是否放行、应用是否还需要鉴权。

### 练习 B：只读比较两套防火墙

在自己的发行版执行适用的一组，不存在的工具无需安装：

```bash
sudo ufw status verbose               # Ubuntu 常用：读取 UFW 状态和默认策略
sudo ufw status numbered              # Ubuntu 常用：读取带编号规则，确认正确子命令顺序
sudo firewall-cmd --get-active-zones  # RHEL 常用：读取活动 zone 与接口绑定
sudo firewall-cmd --list-all          # RHEL 常用：读取默认 zone 规则
```

### 练习 C：本地转发

仅在你拥有账号和授权的实验服务器上执行：

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18080:127.0.0.1:8000 user@lab-server # 将本机 18080 转发到实验服务器回环 8000；替换账号和主机
curl -i --max-time 3 http://127.0.0.1:18080/ # 从本机访问隧道；预期结果取决于远端是否有 HTTP 服务监听 8000
```

按 `Ctrl+C` 结束前台 SSH 隧道。

## 11. 自测题

1. 为什么安全组允许 443 后，服务仍可能无法从公网访问？
2. UFW 正确查看带编号规则的命令是什么？删除编号规则前为何要重新查看？
3. firewalld 的 runtime 和 permanent 配置有什么区别？
4. 为什么 `firewall-cmd --reload` 可能让远程管理员断联？
5. `ssh -L`、`-R`、`-D` 分别在哪一端创建什么能力？
6. 为什么本地转发应显式绑定 `127.0.0.1`？
7. 为什么不应该同时用 UFW 和 `nft` 手工管理同一套规则？

## 本章重点

- 开放端口前先确认服务、来源和业务必要性；数据库与管理端口优先走私网、VPN 或隧道。
- 远程修改防火墙必须先放行实际 SSH 端口、保留旧会话、从新终端验证，并准备控制台回滚。
- UFW 查看编号规则是 `ufw status numbered`；firewalld 修改时必须区分 runtime 与 permanent。
- SSH 隧道默认绑定回环、保留主机密钥校验，并继续使用应用自身的认证与最小权限。
