# 03 Nginx、域名与 HTTPS

> 适用环境：公网域名、Ubuntu 24.04 LTS、Nginx、Certbot。
>
> 最近核对：2026-08-12。证书签发工具和 Nginx 指令会演进，实际操作前应再次核对 Certbot 与 Nginx 官方文档，并以服务器上的 `nginx -v` 和 `certbot --version` 为准。

## 1. 本章目标

完成本章后，你应该能够：

- 解释域名、DNS、TCP、TLS、HTTP 和反向代理的先后关系。
- 正确配置 A/AAAA 记录，并识别错误 IPv6 记录造成的间歇性失败。
- 在不暴露 Uvicorn 端口的前提下开放 Nginx 的 80/443。
- 用 Certbot 申请证书，并验证自动续期而不只验证首次签发。
- 在每次 Nginx 变更前备份、变更后语法检查，并能恢复上一份配置。
- 按分层证据定位 404、413、502、重定向循环和证书错误。

## 2. 一次 HTTPS 请求经历什么

```text
1. DNS：app.example.com → 公网 IP
2. 网络：客户端连接公网 IP 的 TCP 443
3. TLS：Nginx 出示与域名匹配、在有效期内的证书
4. HTTP：客户端发送 Host、路径、方法和请求头
5. 代理：Nginx 转发到 127.0.0.1:8000
6. 应用：Uvicorn 把 ASGI 请求交给 Python 应用
```

排障也应遵循这个顺序。DNS 尚未指向当前服务器时，反复重启 Uvicorn不会解决证书签发失败；本机 Uvicorn 未监听时，修改 DNS 也不会解决 502。

## 3. 命令与术语英语

| 命令或术语 | 英语来源 | 含义 |
| --- | --- | --- |
| `DNS` | **D**omain **N**ame **S**ystem | 把域名解析为地址等记录 |
| `A` 记录 | address record | 域名到 IPv4 地址 |
| `AAAA` 记录 | IPv6 address record | 域名到 IPv6 地址，名称源于地址长度扩展 |
| `CNAME` | canonical name | 一个名称指向另一个规范名称 |
| `TTL` | time to live | DNS 缓存可存活时间 |
| `dig` | 工具名；常用助记 *domain information groper* | 查询 DNS 记录；重点记“挖出 DNS 信息” |
| `TLS` | **T**ransport **L**ayer **S**ecurity | HTTPS 使用的传输层安全协议 |
| `HTTPS` | HTTP Secure | HTTP over TLS |
| `CA` | **C**ertificate **A**uthority | 签发和验证证书的机构 |
| `SNI` | **S**erver **N**ame **I**ndication | TLS 握手时携带目标域名，使多域名共用 IP |
| `openssl` | OpenSSL toolkit | 检查证书、TLS 和加密材料 |
| `certbot` | 项目名；可联想 *certificate bot*，仅作助记 | 自动申请和续期 ACME 证书的客户端名称 |
| `ACME` | **A**utomatic **C**ertificate **M**anagement **E**nvironment | 自动化证书管理协议 |

## 4. 配置和验证 DNS

### 4.1 记录应该怎么选

- 单台服务器有公网 IPv4：为 `app.example.com` 建立 A 记录。
- 服务器确实有可达公网 IPv6：同时建立 AAAA 记录。
- 没有配置 IPv6：不要保留旧 AAAA。部分客户端会优先走 IPv6，导致“有的人能访问、有的人超时”。
- CNAME 适合把一个域名指向另一个域名，通常不能把根域名随意设为 CNAME，具体受 DNS 提供商支持影响。
- 上线前可临时调低 TTL，稳定后再恢复；旧缓存仍会等原 TTL 到期。

从云控制台确认服务器公网地址，不要把 `ip address` 显示的私网地址误填为公网记录。安装 DNS 查询工具并检查解析：

```bash
sudo apt install dnsutils                         # advanced package tool：安装包含 dig 的 DNS 工具包
dig app.example.com A +short                     # dig 常用 domain information groper 助记；只显示 IPv4 A 记录
dig app.example.com AAAA +short                  # 查询 IPv6 AAAA；未部署 IPv6 时应为空
dig app.example.com CNAME +short                 # 查询是否还有 CNAME 链
dig app.example.com A                            # 显示完整应答、TTL、状态和使用的递归解析器
getent ahosts app.example.com                    # get entries：按系统实际名称解析链查看地址
```

`app.example.com` 是保留的示例域名，实际执行时替换为自己的域名。DNS 变更尚未传播时，可以用文档示例 IP `203.0.113.20` 演示 `--resolve` 的语义；真实测试必须替换为自己的服务器 IP：

```bash
curl --verbose --resolve app.example.com:80:203.0.113.20 http://app.example.com/health  # curl 名称含 Client for URLs / see URL 文字游戏；跳过 DNS
```

`--resolve` 只影响这一次 `curl`，不会改系统 DNS，也不能证明公网 DNS 已生效。

## 5. 安全开放 80 和 443

前置条件：第二章的本机 Nginx 请求已经成功，8000 只监听 `127.0.0.1`，SSH 新会话仍正常。

```bash
sudo ufw app info 'Nginx Full'        # uncomplicated firewall：查看该应用配置实际包含哪些端口
sudo ufw status numbered              # 变更前记录现有规则及编号
sudo ufw allow 'Nginx Full'           # allow：放行 Nginx 声明的 HTTP 80 与 HTTPS 443
sudo ufw status verbose               # 变更后确认规则和默认策略
ss -lntp | grep -E ':(80|443|8000) '  # ss 常用助记 socket statistics；查看三个关键端口的监听地址
```

同时在云安全组放行 TCP 80/443。云安全组操作无法由通用 Linux 命令覆盖，应在变更单中记录规则 ID、来源范围、验证和回滚方法。

初次配置失败、尚未对外提供业务时，可删除刚添加的 UFW 规则；上线后删除会立即中断访问，必须走维护流程：

```bash
sudo ufw delete allow 'Nginx Full'     # delete rule：仅用于撤销本次尚未上线的新增规则
sudo ufw status verbose               # 验证回滚后规则状态
```

注意：开放 80/443 不应影响 SSH，但任何防火墙变更仍应保留旧 SSH 会话和云控制台作为恢复路径。

## 6. 申请证书前的五项检查

```bash
dig app.example.com A +short                              # DNS：A 记录必须指向当前服务器公网 IPv4
dig app.example.com AAAA +short                           # DNS：存在 AAAA 时必须确认当前服务器 IPv6 真正可达
curl --fail --silent --show-error http://app.example.com/health  # HTTP：公网域名的 80 端口能够到达 Nginx
sudo nginx -t                                             # Nginx test：完整配置语法必须通过
systemctl is-active nginx                                 # 单独确认 Nginx active；多 unit 查询不能证明每个都 active
systemctl is-active myapp                                 # 单独确认应用 active
```

ACME HTTP-01 验证通常需要 CA 从公网访问 80。若公司策略禁止 80，应评估 DNS-01 验证，使用对应 DNS 插件并保护 API 凭据，不能简单照搬 HTTP-01 步骤。

## 7. 用 Certbot 获取和安装证书

Certbot 有发行版包、Snap 等安装渠道。应选择官方当前推荐且受本机环境支持的一种，不要混装多个渠道。本教程用 Ubuntu 仓库包演示，不固定具体版本：

```bash
sudo apt update                                      # package index update：获取当前仓库元数据
sudo apt install certbot python3-certbot-nginx      # 安装 Certbot 与 Nginx 插件，不手工固定过时版本号
certbot --version                                    # version：记录实际安装版本
nginx -v                                             # version：记录 Nginx 版本供配置兼容性判断
sudo cp --archive /etc/nginx/sites-available/myapp /etc/nginx/sites-available/myapp.before-tls  # copy archive：备份签发前站点配置
sudo certbot --nginx -d app.example.com              # 使用 Nginx 插件完成 ACME 验证、安装证书并按交互选择重定向
```

不要在 DNS 未生效时连续重试；CA 可能有失败次数限制。失败后先阅读 Certbot 输出和日志，修复根因再重试。

签发后检查：

```bash
sudo certbot certificates                            # 列出 Certbot 管理的证书名称、域名、有效期和路径
sudo nginx -t                                        # 确认证书路径写入后完整配置仍合法
sudo systemctl reload nginx                          # 语法通过后平滑重载 Nginx
curl --fail --silent --show-error --dump-header - https://app.example.com/health  # 使用 GET 健康检查并同时打印响应头
openssl s_client -connect app.example.com:443 -servername app.example.com </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates  # 用 SNI 获取叶子证书并显示主题、签发者和有效期
```

`openssl s_client` 中 `-servername` 明确发送 SNI；省略后，多域名服务器可能返回另一个站点的默认证书。

## 8. 理解 Certbot 修改后的 Nginx 配置

不要在证书文件尚不存在时手工复制下面的证书路径。先让 Certbot 成功签发，再阅读它生成的配置。典型结构如下，具体辅助文件以实际安装结果为准：

```nginx
# HTTP 入口只做 HTTPS 重定向。
server {
    # 接收 IPv4 HTTP 请求。
    listen 80;

    # 服务器启用 IPv6 时接收 IPv6 HTTP 请求。
    listen [::]:80;

    # 仅匹配自己的真实域名。
    server_name app.example.com;

    # 308 会保留原请求方法和请求体；上线前需验证客户端兼容性。
    return 308 https://app.example.com$request_uri;
}

# HTTPS 入口终止 TLS 并反向代理。
server {
    # 使用 SSL 监听 IPv4 443。
    listen 443 ssl;

    # 服务器启用 IPv6 时使用 SSL 监听 IPv6 443。
    listen [::]:443 ssl;

    # 证书必须覆盖该域名。
    server_name app.example.com;

    # 这两个文件由 Certbot 管理，不手工改写私钥内容。
    ssl_certificate /etc/letsencrypt/live/app.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.example.com/privkey.pem;

    # Certbot 安装可能生成集中维护的 TLS 选项文件。
    include /etc/letsencrypt/options-ssl-nginx.conf;

    # 减少响应中暴露的 Nginx 版本信息。
    server_tokens off;

    # 默认上传上限按业务调整；过小会返回 413，过大增加资源风险。
    client_max_body_size 10m;

    # 这是低风险通用安全响应头；CSP 需要按前端资源单独设计。
    add_header X-Content-Type-Options "nosniff" always;

    # 只把业务请求代理到本机 Uvicorn。
    location / {
        # 保留原始 URI 并访问 loopback 上游。
        proxy_pass http://127.0.0.1:8000;

        # 显式选择代理侧 HTTP/1.1，避免依赖版本默认值。
        proxy_http_version 1.1;

        # 传递原始主机、地址链和协议。
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # 限制连接上游和等待上游输出的时间。
        proxy_connect_timeout 5s;
        proxy_read_timeout 60s;
    }
}
```

`308` 会保留 POST 等方法，而 `301` 在不同客户端上可能发生方法变化。无论选哪种，都要用应用真实请求验证。若使用 CDN 或负载均衡器，还需重新定义可信代理链，不能继续假设只有 `127.0.0.1`。

### 8.1 HSTS 为什么不能一开始就开很久

HSTS 是 **HTTP Strict Transport Security**。浏览器记住后会强制走 HTTPS，即使你已经回滚 Nginx 配置；因此它具有客户端缓存带来的“难回滚”属性。

在证书续期、所有页面和子资源 HTTPS 都稳定后，先用短周期测试：

```nginx
# 仅在 HTTPS server 中启用；先使用短周期验证，不急于加入 includeSubDomains 或 preload。
add_header Strict-Transport-Security "max-age=300" always;
```

确认无误后再按安全策略逐步增加 `max-age`。加入 `includeSubDomains` 前必须保证全部子域支持 HTTPS；提交 preload 列表前必须理解其长期影响。

### 8.2 WebSocket 是可选配置

只有应用实际使用 WebSocket 时才添加升级头。`map` 必须位于 `http` 上下文，可单独放入 `/etc/nginx/conf.d/myapp-websocket-map.conf`：

```nginx
# 根据客户端是否请求升级，生成合法的 Connection 值。
map $http_upgrade $connection_upgrade {
    # 有 Upgrade 头时要求连接升级。
    default upgrade;

    # 没有 Upgrade 头时关闭升级语义。
    '' close;
}
```

然后在站点的 `location` 中增加：

```nginx
# 把 WebSocket 协议升级请求传给上游。
proxy_set_header Upgrade $http_upgrade;

# 使用 map 生成的连接值，不能把它误放到不支持的上下文。
proxy_set_header Connection $connection_upgrade;
```

每次修改仍需执行 `nginx -t` 后才能 reload。

## 9. 验证自动续期

“今天能签发”不等于“三个月后不会过期”。不同安装渠道可能使用 systemd timer、Snap timer 或其他调度方式，因此先观察实际机制：

```bash
systemctl list-timers --all | grep -i certbot       # list timers：查看 systemd 是否调度 Certbot 续期
systemctl list-timers --all | grep -i snap          # Snap 安装时查看可能由 Snap 提供的续期调度
sudo certbot renew --dry-run                        # renew dry run：使用测试 CA 模拟全部受管证书续期
journalctl --since '7 days ago' | grep -i certbot   # journal+ctl（control 惯例缩写）：检查近期调度日志
```

`--dry-run` 成功后仍需监控：证书剩余天数、续期任务退出状态、Nginx reload 是否成功。DNS、端口和插件配置在未来变化都可能让续期失败。

## 10. Nginx 配置的安全变更与回滚

每次变更遵循固定流程：

```bash
sudo cp --archive /etc/nginx/sites-available/myapp /etc/nginx/sites-available/myapp.rollback  # copy archive：保存最后已知正常版本
sudoedit /etc/nginx/sites-available/myapp                                            # sudo edit：修改工作副本
sudo nginx -t                                                                        # test：语法失败就停止，不 reload
sudo systemctl reload nginx                                                          # reload：语法通过后加载新配置
systemctl is-active nginx                                                            # 验证主服务仍 active
curl --fail --silent --show-error https://app.example.com/health                     # 从 HTTPS 入口验证业务健康
```

若新配置导致业务失败：

```bash
sudo cp --archive /etc/nginx/sites-available/myapp.rollback /etc/nginx/sites-available/myapp  # copy archive：恢复最后正常配置
sudo nginx -t                                                                                   # 回滚配置也必须重新检查语法
sudo systemctl reload nginx                                                                     # 加载回滚配置
curl --fail --silent --show-error https://app.example.com/health                                # 验证恢复结果
```

证书私钥位于 `/etc/letsencrypt`，不要复制到仓库或普通用户目录；Nginx 配置备份通常只包含路径，不包含私钥本身。

## 11. 常见故障分层排查

### 11.1 域名打不开或有时能打开

```bash
dig app.example.com A +short                  # 查看 IPv4 是否正确
dig app.example.com AAAA +short               # 查找可能错误或不可达的 IPv6
getent ahosts app.example.com                 # 查看本机解析顺序与所有地址
curl -4 --verbose https://app.example.com/health  # force IPv4：只走 IPv4 对比
curl -6 --verbose https://app.example.com/health  # force IPv6：只走 IPv6 对比；无 IPv6 时失败属于预期
```

### 11.2 502 Bad Gateway

```bash
systemctl is-active myapp                                 # 应用进程是否 active
ss -lntp | grep ':8000 '                                  # 8000 是否只在 loopback 监听
curl --verbose http://127.0.0.1:8000/health               # 绕开 Nginx 测上游
sudo tail -n 100 /var/log/nginx/error.log                 # 查看 connect refused、timeout 等上游错误
```

### 11.3 413 Request Entity Too Large

检查 `client_max_body_size` 是否小于真实上传需求；同时检查应用服务器和业务代码自己的限制。不要为了消除 413 直接设置无限制。

```bash
sudo nginx -T | grep -n 'client_max_body_size'  # Nginx test dump：显示所有配置中的上传限制及行号
```

### 11.4 HTTPS 重定向循环

常见于应用没有正确识别 `X-Forwarded-Proto=https`，或前面还有 CDN/负载均衡但可信代理链设置错误。

```bash
curl --verbose --location --max-redirs 5 --output /dev/null https://app.example.com/  # curl 名称含 Client for URLs / see URL 文字游戏；观察重定向
journalctl -u myapp -n 100 --no-pager                            # 查看应用是否持续生成同一跳转
```

### 11.5 证书不匹配或已过期

```bash
openssl s_client -connect app.example.com:443 -servername app.example.com </dev/null 2>/dev/null | openssl x509 -noout -ext subjectAltName -dates  # 查看 SAN 和有效期
sudo certbot certificates                                                                                                                # 对比 Certbot 本机记录
sudo nginx -T | grep -nE 'ssl_certificate(_key)? '                                                                                        # 查看实际站点引用的证书路径
```

## 12. HTTPS 上线验收

- [ ] A 记录正确；只有确实可达时才存在 AAAA 记录。
- [ ] 公网 80 能完成 ACME 验证，443 能提供业务；8000 未在公网开放。
- [ ] `nginx -t` 通过，Nginx 与 `myapp` 均为 active。
- [ ] HTTP 会按设计跳转 HTTPS，方法保留行为经过实际请求验证。
- [ ] 证书 SAN 包含目标域名，证书链、签发者和有效期正确。
- [ ] `certbot renew --dry-run` 成功，实际续期调度和失败告警已确认。
- [ ] Uvicorn 只信任真实代理来源，不信任任意代理头。
- [ ] Nginx 配置有最后正常副本，回滚和健康检查命令明确。
- [ ] HSTS 尚未启用，或已按短周期到长周期逐步验证。

## 13. 练习

1. 画出从 DNS 到应用的六层请求路径，并为每一层写一个检查命令。
2. 使用 `curl --resolve` 验证一个尚未切换 DNS 的实验站点，说明它没有验证什么。
3. 比较 `curl -4` 与 `curl -6`，解释错误 AAAA 为什么可能表现为“偶发超时”。
4. 在实验配置中把 `proxy_pass` 端口改错，观察 502 和 error log 后恢复。
5. 将 HSTS 设置为 300 秒完成实验，并写出为什么不能一开始提交 preload。

## 14. 自测

1. TLS 证书为什么必须与客户端访问的域名匹配，而不仅是服务器 IP 正确？
2. `nginx -t` 通过是否证明应用健康？
3. 为什么首次签发成功后仍必须执行续期 dry-run？
4. `X-Forwarded-For` 为什么不能无条件信任？
5. 502、413 和证书错误分别最先检查哪一层？

答案要点：证书身份以名称和 SAN 验证；语法正确不代表上游可用；未来续期走独立调度、插件和挑战流程；客户端可以自行伪造代理头；502 先查上游，413 查 Nginx 与应用请求大小限制，证书错误先查 SNI、SAN、有效期和实际引用路径。

## 15. 官方核对入口

- [NGINX HTTP proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
- [NGINX HTTPS configuration](https://nginx.org/en/docs/http/configuring_https_servers.html)
- [Certbot documentation](https://eff-certbot.readthedocs.io/)
- [Let's Encrypt challenge types](https://letsencrypt.org/docs/challenge-types/)

## 16. 本章重点

- 先验证 DNS 和 HTTP 可达，再申请证书；不要靠反复重试碰运气。
- 8000 永远只在 loopback，公网仅开放 Nginx 的 80/443。
- Nginx 变更必须“备份、语法检查、reload、健康检查、可回滚”。
- HTTPS 交付包括自动续期和告警，不只是今天浏览器出现一把锁。
