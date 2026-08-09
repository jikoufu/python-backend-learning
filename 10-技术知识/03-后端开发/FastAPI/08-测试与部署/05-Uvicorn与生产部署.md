# 05 Uvicorn、反向代理与生产部署

## 本节目标

这一节把“容器能启动”推进到“服务能长期、安全地接收真实流量”。

你需要掌握：

- 区分开发命令和生产命令。
- 理解 Uvicorn 单 worker 与多 worker 的进程模型。
- 计算多 worker 对内存、数据库连接池和 lifespan 的影响。
- 在反向代理后正确传递并信任 Forwarded Header。
- 处理 HTTPS、路径前缀和 `root_path`。
- 设计存活、就绪、启动、重启和回滚流程。
- 按上线核对表验证服务，而不是只看进程是否存在。

## 典型生产拓扑

```text
客户端
  ↓ HTTPS :443
Nginx / Caddy / Traefik / 云负载均衡
  ↓ 内网 HTTP
Uvicorn worker（一到多个）
  ↓
FastAPI 应用
  ↓
MySQL / Redis / 外部服务
```

TLS 通常在反向代理或云负载均衡终止。Uvicorn 只在回环地址、容器内部网络或受防火墙保护的内网端口监听，不应绕过代理直接暴露管理接口和未加密流量。

## 开发命令与生产命令

开发：

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

生产单进程：

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

生产多 worker：

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

也可以使用 FastAPI CLI：

```bash
fastapi run app/main.py --host 0.0.0.0 --port 8000 --workers 4
```

`fastapi` 命令不是只安装任意最小运行依赖后就一定存在。项目应在锁文件中安装并固定兼容的 `fastapi[standard]`，或显式固定相容的 `fastapi-cli[standard]`；如果生产依赖只有基础 `fastapi` 与 `uvicorn`，就使用前面的 `uvicorn` 命令，不要让部署在启动时才发现 CLI 缺失。

`--reload` 用于开发，会启动文件监视和重载机制；它不能与 `--workers` 同时使用，也不应在生产环境启用。

## 一个 worker 内发生什么

一个 Uvicorn worker 是一个独立操作系统进程。它包含：

- 一个导入后的 FastAPI 应用实例。
- 自己的事件循环。
- 自己的全局变量和 `app.state`。
- 自己创建的数据库连接池、HTTP 客户端和缓存客户端。
- 自己执行的一次 lifespan 启动与关闭流程。

异步 I/O 让一个 worker 在等待数据库、网络等 I/O 时处理其他请求，但它不会让纯 Python CPU 密集计算自动并行。CPU 密集任务会阻塞事件循环，应优化、移到线程/进程池或独立任务系统，并通过压测验证。

普通 `def` 路由和同步依赖通常由 Starlette 在线程池中执行，但这不意味着可以无限增加阻塞任务；线程池、数据库池和下游服务仍有容量上限。

## 多 worker 的关键影响

多个 worker 之间不共享 Python 内存：

```text
worker 1：app、缓存、连接池、定时任务
worker 2：app、缓存、连接池、定时任务
worker 3：app、缓存、连接池、定时任务
worker 4：app、缓存、连接池、定时任务
```

因此：

- 进程内字典不能作为跨请求共享的可靠缓存或会话存储。
- 进程内锁不能阻止另一个 worker 同时执行同一操作。
- lifespan 中加载的大模型或大文件通常每个 worker 都占一份内存。
- lifespan 中启动的定时任务会每个 worker 启动一份，可能重复执行。
- 每个 worker 都有数据库连接池。4 个 worker、每池上限 10，理论连接需求不是 10，而可能接近 40，加上溢出连接和其他服务还会更多。

需要全局唯一的定时任务应放到独立调度器或任务 worker，并用数据库唯一约束、分布式锁或幂等设计保护，不能依赖“应用只启动一次”。

## worker 数量没有万能公式

不要机械套用固定公式。选择过程应是：

1. 先测单 worker 的延迟、吞吐、CPU、内存和数据库连接。
2. 在相同负载下逐步增加 worker。
3. 观察吞吐是否增长，尾延迟、内存和数据库压力是否恶化。
4. 为系统和代理保留资源余量。
5. 按生产请求特征重新验证，不用“Hello World”结果代替真实业务。

如果单个进程已经把数据库打满，增加 worker 只会让排队位置转移甚至加剧故障。

## 一个容器多个 worker，还是多个容器

### 单台服务器或简单 Compose

可以在一个容器中使用 Uvicorn `--workers N`，由 Uvicorn 管理子进程。仍需 Compose、systemd 或平台负责机器重启后的自动启动和容器级重启。

### Kubernetes 或有副本管理的平台

通常让每个容器运行一个 Uvicorn 进程，由平台通过多个容器副本完成复制、健康检查和滚动更新。这样资源、失败和扩容边界更清晰。

两种方式都不是绝对规则，应根据平台能力和实际测试决定。不要同时把容器副本和容器内 worker 都开得很大，导致连接数与内存成倍增长。

## Gunicorn 的当前定位

旧教程经常使用 Gunicorn 加 `uvicorn.workers.UvicornWorker`。截至 2026-08-09：

- Uvicorn 官方已将内置的 `uvicorn.workers` 模块标记为弃用，未来会移除。
- 必须使用 Gunicorn 的 Linux 环境，应使用独立的 `uvicorn-worker` 包，并按其当前文档配置，例如 `-k uvicorn_worker.UvicornWorker`。
- 新项目没有既有 Gunicorn 需求时，可以直接使用 Uvicorn/FastAPI CLI 的 `--workers`，减少一层组件。
- 旧 `tiangolo/uvicorn-gunicorn-fastapi` 基础镜像已经被 FastAPI 官方弃用，不应作为新项目默认镜像。

Gunicorn 本身不是 Windows 的通用部署方案。开发者在 Windows 本机学习时使用 Uvicorn，生产容器通常运行 Linux。

## 反向代理最小配置

下面只展示已有 Nginx HTTPS `server` 块中的代理部分，证书申请和完整安全配置应由服务器或平台规范负责：

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;

    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;

    proxy_connect_timeout 5s;
    proxy_read_timeout 60s;
}
```

这个最小示例假设 Nginx 是客户端直接到达的边缘代理，因此用 `$remote_addr` **覆盖**客户端可能自带的 `X-Forwarded-For`。不要在随后信任全部代理头的同时改成 `$proxy_add_x_forwarded_for`；该变量会把来请求中的同名 Header 原样保留在链首，客户端便可能把伪造地址注入可信链。若 Nginx 前面还有云负载均衡，应先按其文档只信任明确的上游地址，并用 Real-IP 配置还原客户端地址，再由 Nginx 向应用发送清洗后的值。

Nginx 在宿主机运行、API 映射为 `127.0.0.1:8000` 时可以使用上面的 upstream。Nginx 与 API 都在 Compose 中时，`proxy_pass` 应使用 API 服务名和容器端口，例如 `http://api:8000`。

如果使用 WebSocket，需要在对应 location 额外配置 Upgrade 和 Connection Header，并验证代理空闲超时。普通 HTTP API 不要无理由复制所有 WebSocket 配置。

## 只信任真正的代理

截至本文核对日期，Uvicorn 的代理头中间件使用 `X-Forwarded-For` 还原客户端地址，并使用 `X-Forwarded-Proto` 还原协议。`--forwarded-allow-ips` 校验的是与 Uvicorn **直接建立连接的对端**，不是最终客户端白名单。以 FastAPI CLI 为例：

```bash
fastapi run app/main.py \
  --host 0.0.0.0 \
  --port 8000 \
  --proxy-headers \
  --forwarded-allow-ips="127.0.0.1"
```

上例只有在 Uvicorn 看到的直接对端确实是回环地址时才正确。如果代理来自内部容器网络，应先观察实际对端，再配置该代理的准确 IP 或最小 CIDR；不要因为“都在 Docker 里”就猜成 `127.0.0.1`。

只有同时满足下面两个边界时，才考虑 `--forwarded-allow-ips="*"`：Uvicorn 端口从网络上只能由清洗代理访问，并且最后一跳代理覆盖来自客户端的 `X-Forwarded-For` 与 `X-Forwarded-Proto`。不能把通配信任与保留客户端链的 `$proxy_add_x_forwarded_for` 组合使用。错误配置会允许客户端伪造原始 IP 或协议；业务授权也不应仅依据客户端 IP Header。

Uvicorn 当前不会用 `X-Forwarded-Host` 重写 ASGI `Host`。公开域名来自代理转发的普通 `Host` Header，边界应单独建立：Nginx 使用明确的 `server_name` 并让默认虚拟主机拒绝未知 Host，应用再用 Starlette/FastAPI 的 `TrustedHostMiddleware` 设置允许域名。不要把 `--forwarded-allow-ips` 当成 Host 校验，也不要为了兼容旧教程无条件转发 `X-Forwarded-Host`。

## HTTPS 重定向错误

外部请求是 HTTPS，但代理到 Uvicorn 的连接通常是 HTTP。如果 Uvicorn 不信任代理的 `X-Forwarded-Proto: https`，自动补斜杠或登录跳转可能生成：

```text
http://internal-host:8000/path/
```

正确设置普通 `Host`、`X-Forwarded-Proto` 和可信代理后，应用才能生成外部的 HTTPS URL。不要通过硬编码生产域名掩盖代理配置错误。

## 路径前缀与 root_path

假设外部地址是：

```text
https://example.com/api/v1/items
```

代理去掉 `/api/v1` 后把 `/items` 交给 FastAPI，此时启动 Uvicorn/FastAPI CLI 时设置：

```bash
fastapi run app/main.py --root-path /api/v1
```

`root_path` 告诉 ASGI 应用外部挂载前缀，使 OpenAPI、Swagger UI 和 URL 生成理解公开路径。它不会让 Uvicorn 自动在内部新增 `/api/v1` 路由；路径是否剥离由代理配置负责。

常见错误是代理保留了一次前缀，应用路由又写一次，最后出现重复 `/api/v1/api/v1`。先画清楚外部路径、代理转发路径和应用内部路径再配置。

## 启动、就绪与流量切换

一个安全的发布流程应区分：

1. 构建并标记不可变镜像。
2. 在独立步骤执行数据库迁移。
3. 启动新版本实例。
4. 等待 startup 和 `/health/ready` 成功。
5. 再把真实流量切给新版本。
6. 观察错误率、延迟和资源。
7. 旧实例停止接收新请求，完成在途请求后退出。

简单 `docker compose up` 不自动提供完整滚动发布。需要零停机时，要使用负载均衡、至少两个实例和明确的健康/排空机制，或使用具备滚动更新能力的平台。

## lifespan 与优雅关闭

停止容器时，主进程应收到终止信号，Uvicorn 停止接收新请求，等待在途请求到合理期限，然后执行 lifespan 的关闭部分。

关闭逻辑应：

- 关闭数据库池和 HTTP 客户端。
- 停止后台任务并等待必要清理。
- 设置上限，避免外部服务不可用时无限卡住。
- 不在进程即将结束时开始新的长任务。

部署平台的终止宽限期必须大于应用正常清理时间，否则平台会强制杀死进程。

## 生产配置核对

### 网络与 HTTPS

- 域名解析到正确入口。
- 443 使用有效证书，证书能自动续期。
- HTTP 是否按预期跳转到 HTTPS。
- Uvicorn 端口不直接暴露公网。
- 代理覆盖不可信 Forwarded Header，Uvicorn 只信任已知直接代理，Host 另有允许列表。

### 应用

- `BLOG_ENVIRONMENT` 是 `production`，`BLOG_DEBUG=false`。
- 不使用 `--reload`。
- CORS 只允许需要的来源、方法和 Header；使用凭据时不能随意允许所有来源。
- 文档端点是否公开经过明确决策，而不是误配置。
- 密钥、数据库密码和第三方 Token 来自 secret 管理，不在镜像与日志中。
- 请求体大小、上传大小和必要的速率限制在代理或应用层有边界。

### 数据库

- 数据库不对公网开放。
- 应用账号使用最小权限，不用 root。
- Alembic 迁移已单次成功执行。
- worker 数乘以连接池上限不超过数据库容量。
- 备份与恢复流程实际演练过，而不是只存在一条配置。

### 可观测性

- 日志写到标准输出或统一采集位置。
- 每条请求可通过 request ID/trace ID 关联，但不记录密码、Token 和完整敏感请求体。
- 监控请求率、错误率、延迟、CPU、内存、数据库池和下游错误。
- 存活与就绪检查含义不同，告警不会因短暂数据库故障制造重启风暴。

### 发布与恢复

- 镜像使用可追踪标签或 digest，不用无法确认内容的浮动 `latest` 作为唯一标识。
- 保存上一个可用镜像和配置。
- 数据库迁移与回滚策略兼容；代码回滚不代表破坏性迁移也能自动回滚。
- 发布负责人知道如何停止流量、回滚镜像和查看关键日志。

## 部署后冒烟检查

从真实入口，而不是服务器内部端口，执行：

```bash
curl --fail --silent --show-error https://api.example.com/health/live
curl --fail --silent --show-error https://api.example.com/health/ready
```

再验证：

- 一个公开只读接口。
- 注册或登录的测试账号流程。
- 一个需要认证的只读接口。
- 一次可安全回收的写入和读取。
- 重定向 Location 使用 HTTPS 和正确域名。
- 如果使用路径前缀，OpenAPI 和文档资源路径正确。

冒烟测试只使用专门测试账号和可清理数据，不操作真实用户记录。

## 常见问题

### 502 Bad Gateway

先检查 Uvicorn 是否存活、监听地址和端口是否与 `proxy_pass` 一致，再检查代理能否从自己的网络命名空间访问 upstream。不要先修改超时掩盖连接拒绝。

### 504 Gateway Timeout

查看应用日志、慢查询、外部调用和连接池等待。`proxy_read_timeout` 变大只能改变等待时间，不能修复慢请求根因。

### 增加 worker 后内存暴涨

每个 worker 重新加载应用状态。统计单 worker 基线和大对象，减少 worker、外置缓存或拆分内存密集服务。

### 定时任务重复执行

每个 worker 都运行了 lifespan 或 startup 中的调度器。将调度器移为单独服务，并保证任务幂等。

### 客户端 IP 都是代理 IP

检查代理是否设置 `X-Forwarded-For`，Uvicorn 是否只信任该代理。不要直接信任公网传来的同名 Header。

### 文档在子路径下打不开

核对代理是否剥离前缀、`root_path` 是否与外部前缀一致，以及 OpenAPI 的 server URL。避免在 Router、代理和 root_path 三处重复添加前缀。

## 建议练习

1. 启动 1 个和 2 个 Uvicorn worker，记录不同 PID，并观察 lifespan 启动次数。
2. 在 `app.state` 放一个计数器，证明多个 worker 不共享它。
3. 计算当前数据库池配置在 4 个 worker 下的最大连接需求。
4. 使用 Nginx 代理到 FastAPI，验证 HTTPS 重定向的 Location。
5. 把应用挂在 `/api/v1`，正确配置代理剥离和 `root_path`。
6. 模拟就绪检查失败，确认代理或平台不会把流量发送给未就绪实例。
7. 演练一次回滚：切回上一个镜像，并确认数据库结构仍兼容。

## 本节验收标准

- 能解释一个 worker 内的异步并发与多个进程的差异。
- 能说明 worker 增加后内存、连接池、lifespan 和定时任务如何变化。
- 生产环境没有 `--reload`，worker 数量来自测量而非固定公式。
- Uvicorn 只信任真实代理的 Forwarded Header。
- HTTPS、域名、重定向和子路径文档都从真实入口验证。
- 发布流程包含单次迁移、就绪、流量切换、观察和回滚。
- 能从 502/504 的网络链路和应用证据开始排查。

## 参考资料

- [FastAPI：Run a Server Manually](https://fastapi.tiangolo.com/deployment/manually/)
- [FastAPI：Server Workers](https://fastapi.tiangolo.com/deployment/server-workers/)
- [FastAPI：Deployment Concepts](https://fastapi.tiangolo.com/deployment/concepts/)
- [FastAPI：Behind a Proxy](https://fastapi.tiangolo.com/advanced/behind-a-proxy/)
- [FastAPI：About HTTPS](https://fastapi.tiangolo.com/deployment/https/)
- [Uvicorn：Deployment](https://www.uvicorn.org/deployment/)
- [Uvicorn：Settings](https://www.uvicorn.org/settings/)
- [Nginx：HTTP proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
