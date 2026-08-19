# 03 DNS、HTTP 与 TLS 排障

当 `curl https://example.com` 失败时，一行报错可能来自三个不同系统：DNS 负责找到地址，TLS 负责验证身份并建立加密通道，HTTP 负责请求和响应。把三层拆开验证，才能避免用“重装证书”去修 DNS，或用“改 DNS”去修 HTTP 404。

> 本章示例域名使用 `example.com`，它是文档保留域名。涉及公司内网域名、请求头和证书输出时，分享前必须脱敏。

## 学习目标

- 理解 DNS 记录、递归解析、本机名称服务和缓存。
- 用 `getent`、`resolvectl`、`dig` 区分系统解析结果与指定 DNS 服务器结果。
- 看懂 HTTP 方法、状态码、请求头、响应头和重定向。
- 用 `curl` 分别定位 DNS、TCP、TLS 和 HTTP 阶段。
- 用 `openssl s_client` 检查 SNI、证书链、有效期和主机名。

## 1. DNS：域名如何变成地址

`DNS` 是 *Domain Name System*，即域名系统。应用通常需要把 `api.example.com` 解析成 IPv4 或 IPv6 地址后才能建立连接。

常见 DNS 记录：

| 类型 | 英文含义 | 作用 |
| --- | --- | --- |
| `A` | Address | 域名映射到 IPv4 地址 |
| `AAAA` | IPv6 Address record | 域名映射到 IPv6 地址；名称不是四个单词的缩写 |
| `CNAME` | Canonical Name | 当前名称指向另一个规范名称 |
| `MX` | Mail Exchange | 邮件服务器 |
| `TXT` | Text | 文本验证、邮件策略等 |
| `NS` | Name Server | 指定权威 DNS 服务器 |
| `PTR` | Pointer | IP 到名称的反向解析 |
| `SOA` | Start of Authority | 区域权威信息和序列号等 |

`TTL` 在 DNS 中是 *Time To Live*，表示解析结果可缓存的时间。它与 IP 包头中的 TTL 同名，但语义场景不同。

### 1.1 一次解析可能经过的组件

```text
应用程序
  ↓ getaddrinfo 等系统接口
/etc/nsswitch.conf 指定的名称服务顺序
  ├── /etc/hosts
  ├── systemd-resolved / NetworkManager 缓存与代理
  └── 配置的递归 DNS 服务器
        ↓
      根、顶级域、权威 DNS（通常由递归服务器代查）
```

因此，`dig` 直接查询 DNS 与应用实际使用的系统解析结果可能不同。排查应用时先看 `getent`，再用 `dig` 研究 DNS 细节。

## 2. 查看系统实际解析结果

### 2.1 getent：遵循系统名称服务顺序

`getent` 可记为 *get entries*，即从系统管理数据库获取条目。它遵循 `/etc/nsswitch.conf`，比只查 DNS 更接近普通应用的行为。

```bash
getent hosts example.com              # hosts=主机数据库；按系统 NSS 顺序返回常用地址，可能偏向一种地址族
getent ahosts example.com             # ahosts=all hosts；列出供套接字使用的 IPv4/IPv6 结果和类型
getent hosts localhost                # 验证本机 hosts/NSS 基础路径；通常应解析出回环地址
grep '^hosts:' /etc/nsswitch.conf      # grep 名源于 ed 的历史命令 g/re/p；查看 hosts 数据库的查询顺序
```

`NSS` 是 *Name Service Switch*。`hosts:` 行可能包含 `files`、`dns`、`resolve` 等来源，具体顺序决定 `/etc/hosts`、systemd-resolved 和 DNS 谁先参与。

预期解释：

- `getent hosts example.com` 有结果：系统名称服务链路能够给应用返回地址。
- 无结果但 `dig` 有结果：可能是 NSS 配置、systemd-resolved、容器环境或应用沙箱问题。
- `getent` 与 `dig` 地址不同：先检查 `/etc/hosts`、搜索域、缓存、分流 DNS 和查询的服务器是否一致。

### 2.2 hosts 与 resolv.conf

```bash
grep -vE '^[[:space:]]*(#|$)' /etc/hosts # -v=反选；-E=扩展正则；隐藏注释和空行，查看静态名称映射
ls -l /etc/resolv.conf                # ls 源自 list 的截短；-l=long；确认 resolv.conf 是否是符号链接
cat /etc/resolv.conf                  # cat=concatenate；只读查看 nameserver/search/options 线索
```

`resolv.conf` 中常见字段：

- `nameserver`：查询的 DNS 服务器地址。
- `search`：解析短主机名时尝试追加的域后缀。
- `options`：解析器选项，例如超时和尝试次数。

> 不要看到 `/etc/resolv.conf` 不符合预期就直接覆盖。Ubuntu 上它常由 systemd-resolved、Netplan 或 NetworkManager 生成；RHEL 系通常由 NetworkManager 管理。直接编辑可能立即失效或在重启后被覆盖。

## 3. systemd-resolved 与 resolvectl

`resolvectl` 是 systemd-resolved 的控制命令，名称由 *resolve control* 组合而来，不是严格首字母缩写。

```bash
resolvectl status                     # status=状态；查看每个链路使用的 DNS 服务器、搜索域和协议
resolvectl query example.com          # query=查询；通过 systemd-resolved 解析并显示协议、接口及缓存信息
resolvectl statistics                 # statistics=统计；查看事务和缓存计数，不修改配置
resolvectl flush-caches               # 系统级变更：flush caches=清空 resolved 的 DNS 缓存；仅在有证据怀疑旧缓存时使用
```

`flush-caches` 只清 systemd-resolved 的缓存，不会清浏览器、Java、容器内或上游 DNS 的缓存。清缓存也不是修复错误权威记录的方法。

如果 `resolvectl` 不存在或服务未运行，系统可能使用 NetworkManager、dnsmasq、容器自带解析器或其他方案。

## 4. dig：查询 DNS 记录细节

`dig` 是 DNS 查询工具名，常用 *domain information groper* 帮助记忆，但不把它声明为唯一正式全称。Ubuntu/Debian 常由 `dnsutils` 包提供，RHEL 系常由 `bind-utils` 提供。

```bash
dig example.com A                     # A=IPv4 地址记录；查看响应状态、ANSWER、TTL 和实际查询服务器
dig example.com AAAA                  # AAAA=IPv6 地址记录；判断目标是否发布 IPv6
dig example.com CNAME                 # CNAME=canonical name；查看是否存在别名记录
dig example.com MX                    # MX=mail exchange；查看邮件交换记录
dig +short example.com A              # +short=简洁输出；适合人工读取地址，但会隐藏状态和权威信息
dig @1.1.1.1 example.com A            # @server=直接询问指定公共解析器；用于对比，不代表系统应用实际使用它
dig +trace example.com A              # +trace=从根逐级追踪委派；会发出多次公网查询，仅在获准网络中低频使用
```

重点字段：

- `status: NOERROR`：查询协议成功，不保证一定有目标类型的答案。
- `NXDOMAIN`：名称不存在（*Non-Existent Domain*）。
- `SERVFAIL`：解析服务器无法完成查询，可能涉及 DNSSEC、上游故障或委派问题。
- `ANSWER SECTION`：最终答案。
- `SERVER`：本次真正询问的解析器，比较结果时必须记录。
- `Query time`：本次查询耗时，单次慢不代表长期故障。

指定公共 DNS 只适合判断“本机默认解析器是否有差异”。内网域名、分流 DNS 和 VPN 域名本来就可能只能由内部解析器回答。

## 5. DNS 的分层排障方法

```bash
getent ahosts example.com             # 第 1 步：验证应用通常使用的系统解析路径
resolvectl status                     # 第 2 步：若使用 systemd-resolved，确认接口、DNS 服务器和路由域
dig example.com A                     # 第 3 步：记录默认解析服务器的状态、答案和 TTL
dig @1.1.1.1 example.com A            # 第 4 步：在允许访问公共 DNS 时做对照；内网域名不适用
grep -n 'example.com' /etc/hosts      # 第 5 步：-n=line number；检查静态覆盖，示例域名按目标替换
```

常见现象：

| 现象 | 可能原因 | 下一步 |
| --- | --- | --- |
| `getent` 与默认 `dig` 都失败 | DNS 服务器不可达、配置错误或名称不存在 | 看 `resolvectl status`、`dig` 状态和路由 |
| 默认 `dig` 失败，指定公共解析器成功 | 默认解析器、VPN 或上游故障 | 核对实际 DNS 来源，不要盲目永久改为公共 DNS |
| `dig` 成功，`getent` 失败 | NSS、本机代理、应用环境差异 | 看 `/etc/nsswitch.conf` 和 resolved 状态 |
| 解析出旧地址 | TTL/缓存、权威记录未更新、命中了 hosts | 比较不同解析器和权威结果 |
| 只有 AAAA，机器无 IPv6 路由 | 地址族与网络能力不匹配 | 用 `ip -6 route` 和 `curl -4/-6` 对照 |

## 6. HTTP：请求与响应

`HTTP` 是 *Hypertext Transfer Protocol*，即超文本传输协议。`HTTPS` 是 HTTP over TLS：HTTP 报文通过 TLS 加密通道传输。

请求由方法、目标路径、请求头和可选正文组成。常见方法：

- `GET`：读取资源，通常不应改变服务器状态。
- `HEAD`：只请求与 GET 类似的响应头，不取响应正文。
- `POST`：提交数据或触发处理，通常不是幂等操作。
- `PUT`：整体替换或写入指定资源，设计上通常幂等。
- `PATCH`：局部修改。
- `DELETE`：删除资源；属于有副作用操作，不能在生产接口随意试验。

HTTP 状态码按首位分类：

| 范围 | 含义 | 常见例子 |
| --- | --- | --- |
| `1xx` | 信息响应 | `101 Switching Protocols` |
| `2xx` | 请求成功 | `200 OK`、`201 Created`、`204 No Content` |
| `3xx` | 重定向或缓存 | `301`、`302`、`304`、`307`、`308` |
| `4xx` | 客户端请求或权限问题 | `400`、`401`、`403`、`404`、`429` |
| `5xx` | 服务器或上游问题 | `500`、`502`、`503`、`504` |

状态码只是协议结果，具体业务成功与否还要结合响应体和接口约定。

## 7. curl 的 HTTP 诊断用法

### 7.1 查看响应头、重定向和时间

```bash
curl -I --connect-timeout 3 --max-time 10 https://example.com/ # -I=HEAD；连接限时 3 秒，总请求限时 10 秒
curl -i --max-time 10 https://example.com/ # -i=include，把响应头和正文一起显示；与 -I 不同
curl -L --max-redirs 5 --max-time 15 https://example.com/ # -L=location，跟随重定向；最多 5 次，避免循环
curl -sS -o /dev/null -w 'code=%{http_code} ip=%{remote_ip} connect=%{time_connect} tls=%{time_appconnect} total=%{time_total}\n' https://example.com/ # -w=write-out；输出阶段耗时和远端地址
```

参数与时间指标：

- `time_connect`：TCP 连接完成耗时。
- `time_appconnect`：TLS 等应用连接完成时刻；HTTPS 才有诊断价值。
- `time_total`：整个请求耗时。
- `remote_ip`：实际连接的目标 IP，可用于核对负载均衡或 DNS 结果。

### 7.2 详细输出的边界

```bash
curl -v --connect-timeout 3 --max-time 10 https://example.com/ # -v=verbose；观察解析、TCP、TLS、请求和响应头，输出可能含敏感信息
curl --trace-time --trace-ascii /tmp/curl-trace.txt --max-time 10 https://example.com/ # trace=跟踪并带时间写入临时文件；文件可能含凭据，使用后安全处置
```

`-v` 输出中通常以 `>` 表示发出的 HTTP 头、以 `<` 表示收到的 HTTP 头；`*` 行是 curl 自身的连接和 TLS 信息。

> 不要在包含真实 `Authorization`、Cookie 或表单数据的请求上留下公开 trace。不要将诊断文件提交到仓库或工单；先脱敏，并按组织规则删除临时敏感文件。

### 7.3 强制地址族与绕过 DNS 做对照

```bash
curl -4 -I --max-time 10 https://example.com/ # -4=仅使用 IPv4；用于判断 IPv6 路径是否异常
curl -6 -I --max-time 10 https://example.com/ # -6=仅使用 IPv6；机器没有 IPv6 地址/路由时预计失败
curl --resolve example.com:443:93.184.216.34 -I https://example.com/ # --resolve=临时指定域名、端口和 IP，同时保留 Host 与 TLS SNI；示例 IP 需替换为已确认地址
```

`--resolve` 只影响这次 curl，不修改系统 DNS。它非常适合区分“DNS 指向错误”与“目标服务错误”，但指定地址必须来自可信配置；不能把测试成功直接当成永久修复。

### 7.4 接口请求

以下只针对你拥有或获授权的测试接口：

```bash
curl -sS --fail-with-body -H 'Accept: application/json' http://127.0.0.1:8000/health # -H=header；请求 JSON；4xx/5xx 返回非零退出码并保留正文
curl -sS --fail-with-body -H 'Content-Type: application/json' --data '{"name":"book"}' http://127.0.0.1:8000/items # --data=请求正文且默认使用 POST；会改变服务数据，只用于实验接口
```

`-X POST` 能强制方法，但 `--data` 已会选择 POST，通常无需重复。敏感 Token 应通过受控的凭据机制提供，不直接写入 Shell 历史、脚本或仓库。

## 8. TLS：证书不是加密的全部

`TLS` 是 *Transport Layer Security*，即传输层安全协议。它主要完成：

1. 协商协议版本和密码套件。
2. 由客户端验证服务器证书链和目标域名。
3. 建立会话密钥，保护后续数据的机密性和完整性。

证书校验通常至少包括：

- 当前时间在证书有效期内。
- 证书由受信任 CA 链签发。
- 访问域名匹配证书 SAN。
- 证书链完整，客户端拥有所需根证书。

`CA` 是 *Certificate Authority*；`SAN` 是 *Subject Alternative Name*；`SNI` 是 *Server Name Indication*。现代多域名服务器依赖 SNI 选择正确证书。

## 9. 用 openssl 检查 TLS

`OpenSSL` 是项目与工具名称，不是需要展开背诵的首字母缩写。`s_client` 是内置的通用 TLS 客户端。

### 9.1 建立握手并带上 SNI

```bash
openssl s_client -connect example.com:443 -servername example.com -brief </dev/null # -connect=目标；-servername=发送 SNI；-brief=简要握手结果；输入重定向避免等待
openssl s_client -connect example.com:443 -servername example.com -showcerts </dev/null # -showcerts=显示服务器发送的证书链；输出可能较长
```

不能省略 `-servername`：同一 IP 托管多个域名时，不发送正确 SNI 可能得到默认证书，从而误判主机名不匹配。

### 9.2 提取证书字段

```bash
openssl s_client -connect example.com:443 -servername example.com </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates -ext subjectAltName # s_client 获取叶证书；x509 只打印主题、签发者、有效期和 SAN
```

管道左侧 `openssl s_client` 建立连接，右侧 `openssl x509` 解析第一张 PEM 证书。`2>/dev/null` 会隐藏握手诊断，只适合专注查看字段；遇到问题时应去掉以保留错误证据。

### 9.3 核对系统时间

```bash
date -Is                               # date 不是缩写；-I=ISO 8601；s=秒精度，查看本地时间和时区偏移
timedatectl status                     # timedatectl=time/date control；查看时区、NTP 同步和系统时钟状态
```

系统时间严重错误会让尚未生效或已经过期的证书判断失真。`NTP` 是 *Network Time Protocol*。

## 10. 常见 TLS 错误如何解释

| 现象 | 常见原因 | 验证方向 |
| --- | --- | --- |
| 证书已过期/尚未生效 | 服务证书过期，或客户端系统时间错误 | `date -Is`、证书 `-dates` |
| 主机名不匹配 | 访问域名不在 SAN，或 SNI/虚拟主机错误 | `--resolve`、`-servername`、SAN |
| unable to get local issuer certificate | 服务端链不完整或客户端 CA 库缺失 | `-showcerts`、系统 CA 包 |
| handshake failure | TLS 版本、密码套件、客户端证书或策略不兼容 | `s_client -brief` 与服务端日志 |
| curl 使用 `-k` 才成功 | 证书验证确有问题 | 修复证书链、域名、时间或 CA，不保留 `-k` |

不要通过永久添加不可信根证书或全局关闭 TLS 校验来“解决”问题。这会把明确的身份验证失败变成中间人攻击风险。

## 11. 从报错到结论的完整流程

以 `https://example.com/health` 为例：

```bash
getent ahosts example.com             # DNS：按系统实际解析链获取地址
ip route get 93.184.216.34            # 路由：目标 IP 仅为示意，应换成 getent 返回的真实地址
curl -4 -v --connect-timeout 3 --max-time 10 https://example.com/health # TCP/TLS/HTTP：限制地址族和时间，保留分阶段证据
openssl s_client -connect example.com:443 -servername example.com -brief </dev/null # TLS：单独验证握手、证书验证结果和协议版本
```

根据停止位置判断：

- 没有解析地址：停在 DNS。
- 有地址但连接超时：查路由、防火墙、安全组与服务监听。
- TCP 建立但 TLS 失败：查时间、SNI、证书链、域名和协议兼容。
- TLS 成功但出现 HTTP 状态码：进入代理或应用层，不再把它描述为“网络完全不通”。

## 12. Ubuntu 与 RHEL 系差异

| 事项 | Ubuntu/Debian | RHEL/Rocky/AlmaLinux |
| --- | --- | --- |
| `dig` 软件包 | `dnsutils` | `bind-utils` |
| 本机 DNS 管理 | 常见 systemd-resolved，也可能由 NetworkManager 管理 | 常见 NetworkManager；部分环境启用 systemd-resolved |
| CA 证书包 | `ca-certificates` | `ca-certificates` |
| 网络连接配置 | Netplan/NetworkManager/systemd-networkd | NetworkManager、`nmcli` |

只读查看 NetworkManager 的 DNS 信息：

```bash
nmcli device show                     # nmcli=NetworkManager command-line interface；显示各设备的 DNS、网关和地址信息
nmcli connection show --active        # --active=只显示当前活动连接；先识别哪个配置在生效
```

## 13. 安全边界

- 只对自己管理或明确获授权的域名、接口和服务做诊断。
- `curl -v`、curl trace、DNS 输出和证书信息可能泄露内部架构与凭据，分享前脱敏。
- `--insecure`/`-k` 仅作短时诊断，不能进入应用配置、脚本或生产监控。
- 修改 `/etc/hosts`、DNS 服务器和系统 CA 属于系统变更；本章以只读排查为主。
- `POST`、`PUT`、`PATCH`、`DELETE` 可能改变业务数据，只在明确的实验接口执行。
- DNS 的 `+trace` 会产生多次外部查询，在受限网络或生产环境先确认许可。

## 14. 动手练习

1. 对 `example.com` 分别执行 `getent ahosts` 和 `dig A`，记录结果、查询服务器与 TTL，并解释两者视角为何不同。
2. 用 `curl -4` 和 `curl -6` 对比当前机器的 IPv4/IPv6 能力；失败时记录准确阶段，不把环境限制写成网站故障。
3. 用 curl 的 `-w` 输出状态码、目标 IP、连接时间、TLS 完成时间和总时间。
4. 用 `openssl s_client` 查看一个授权站点的 TLS 版本、证书主题、签发者、有效期和 SAN。
5. 设计三个故障案例：错误域名、关闭的本机端口、存在但错误的 HTTP 路径；写出它们分别应出现在哪一层。

## 15. 自测题

1. 为什么排查应用解析应优先看 `getent`，而不是只看 `dig`？
2. `NXDOMAIN`、`SERVFAIL` 和无目标类型答案有什么区别？
3. `/etc/resolv.conf` 为什么可能不应该直接编辑？
4. HTTP `401`、`403`、`404`、`502` 通常各说明什么？
5. `curl --resolve` 为什么既能绕过 DNS，又能保留正确的 HTTP Host 和 TLS SNI？
6. `openssl s_client` 为什么应提供 `-servername`？
7. `curl -k` 成功能证明什么，不能作为怎样的长期修复？

## 本章重点

- DNS 用 `getent` 验证系统视角，用 `resolvectl` 识别配置来源，用 `dig` 深入记录和服务器响应。
- curl 的错误发生在哪个阶段，比“能否打开”更有价值；使用超时避免诊断命令长期挂住。
- TLS 要同时检查系统时间、SNI、SAN、有效期、证书链和本地 CA 信任。
- HTTP 已返回状态码时，网络链路通常已基本建立，应继续查代理配置、应用路由、鉴权和日志。
