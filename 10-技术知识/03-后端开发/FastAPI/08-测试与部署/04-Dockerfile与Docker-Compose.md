# 04 Dockerfile 与 Docker Compose

## 本节目标

这一节把 FastAPI 应用构建成容器镜像，并用 Docker Compose 组合应用和 MySQL。

你需要掌握：

- 编写可缓存、可停止、非 root 用户运行的 Dockerfile。
- 使用 `.dockerignore` 减少构建上下文。
- 通过环境变量传入配置，不把密钥写入镜像。
- 理解容器内 `localhost` 与 Compose 服务名的区别。
- 使用数据库健康检查和 `depends_on: condition: service_healthy`。
- 在启动应用前单独执行 Alembic 迁移。
- 使用构建、日志、进入容器和配置展开命令排障。

## 示例项目结构

```text
project/
├── app/
│   ├── __init__.py
│   └── main.py
├── alembic/
├── alembic.ini
├── tests/
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── compose.yaml
└── .env.example
```

示例假设应用对象的导入路径是 `app.main:app`，监听端口为 `8000`。如果项目使用应用工厂或其他入口，必须相应修改启动命令。

## 准备依赖文件

生产镜像应从项目锁定的依赖安装。例如 `requirements.txt` 中至少包含实际运行依赖：

```text
fastapi==<项目锁定版本>
uvicorn==<项目锁定版本>
SQLAlchemy==<项目锁定版本>
asyncmy==<项目锁定版本>
alembic==<项目锁定版本>
```

`<项目锁定版本>` 是占位符，不能原样执行。应由项目当前已经验证的版本或锁文件生成，不要为了复制示例而猜一个版本。

pytest 等测试工具可以放在独立开发依赖中，避免生产镜像安装不需要的工具。

## Dockerfile

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 10001 appuser

COPY --chown=appuser:appuser ./app ./app
COPY --chown=appuser:appuser ./alembic ./alembic
COPY --chown=appuser:appuser ./alembic.ini ./alembic.ini

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 每一部分的作用

- `python:3.12-slim`：使用官方 Python 的精简 Linux 基础镜像。项目应选择自己支持的 Python 版本。
- `PYTHONDONTWRITEBYTECODE=1`：不在容器内生成 `.pyc`。
- `PYTHONUNBUFFERED=1`：让标准输出及时进入容器日志。
- 先复制依赖文件再复制源码：源码改变时可以复用依赖安装层缓存。
- `--no-cache-dir`：不保留 pip 下载缓存，减少镜像内容。
- `USER appuser`：应用进程不以 root 身份运行。
- `EXPOSE`：记录容器预期端口，不会自动发布宿主机端口。
- JSON 数组形式的 `CMD`：让 Uvicorn 成为容器主进程并直接接收停止信号，便于执行优雅关闭和 lifespan 清理。

如果依赖需要本地编译器，应使用多阶段构建，或在安装完成后移除构建工具。不要为了方便把完整开发目录、SSH 密钥或云凭据复制进镜像。

### 关于基础镜像固定

固定 `python:3.12-slim` 只固定了 Python 次版本系列，镜像内容仍会随标签更新。更严格的生产环境可同时固定补丁版本或镜像 digest，并建立定期升级和漏洞修复流程；完全不升级也会错过安全更新。

## .dockerignore

```gitignore
.git
.gitignore
.venv
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
htmlcov/
.env*
!.env.example
*.log
```

本学习链路保留 `tests/` 在构建上下文中，供后面的 `Dockerfile.test` 复制；上面的生产 Dockerfile 只精确复制 `app/`、`alembic/` 和 `alembic.ini`，所以生产镜像仍不包含测试文件。若项目为生产和测试使用完全独立的远程构建上下文，可以再采用 Dockerfile 专用 ignore 文件，但必须分别验证实际发送了哪些文件。

使用 `.env*` 排除 `.env`、`.env.test`、`.env.production` 等所有环境文件，再用 `!.env.example` 只放行可提交的占位模板。这样能避免新增另一种 `.env` 文件名后意外进入镜像层；即使之后删除文件，秘密也可能仍存在于旧层中。

## 构建与本地运行

在项目根目录执行：

```bash
docker build -t fastapi-study:local .
docker run --rm -p 8000:8000 --env-file .env fastapi-study:local
```

然后访问：

```text
http://127.0.0.1:8000/docs
```

查看镜像配置：

```bash
docker image inspect fastapi-study:local
```

如果服务只监听 `127.0.0.1` 容器内部地址，宿主机端口映射无法正常访问。容器内应用通常要监听 `0.0.0.0`。

## 健康检查端点

建议区分：

- 存活检查 `/health/live`：只判断进程能否响应，不依赖数据库。
- 就绪检查 `/health/ready`：判断应用是否能处理业务，可检查数据库等必要依赖。

最小存活接口：

```python
@app.get("/health/live", include_in_schema=False)
def live():
    return {"status": "ok"}
```

就绪检查可执行轻量的 `SELECT 1`。失败时返回 `503`，日志记录内部原因，但响应不要泄露数据库地址或异常堆栈。

不要让存活检查依赖数据库。数据库短暂故障时，反复重启本来健康的应用进程通常不会解决问题。

## 环境变量示例

仓库可以提交 `.env.example`，只写变量名和占位值：

```dotenv
BLOG_ENVIRONMENT=production
BLOG_DATABASE_URL=mysql+asyncmy://fastapi_app:replace-me@db:3306/fastapi_app?charset=utf8mb4
BLOG_JWT_SECRET=replace-with-a-random-secret
MYSQL_DATABASE=fastapi_app
MYSQL_USER=fastapi_app
MYSQL_PASSWORD=replace-me
MYSQL_ROOT_PASSWORD=replace-me-too
```

前三项直接对应上一模块 `Settings` 的 `env_prefix="BLOG_"` 与字段 `environment`、`database_url`、`jwt_secret`。`MYSQL_*` 只供官方 MySQL 镜像初始化数据库，不是应用 Settings 字段。这里使用 `mysql+asyncmy://`，与贯穿项目的 SQLAlchemy 异步 Engine 一致；若项目明确选择同步栈，应同时把驱动依赖、URL 和 Engine 改成同一套方案，不能只替换 URL。

真实 `.env` 不提交。更正式的环境应使用部署平台的 secret 管理能力，并限制读取权限。密码进入数据库 URL 前必须进行 URL 编码；示例占位密码不代表生产密码格式。

## Compose 组合应用和 MySQL

下面使用现代 Compose 文件格式，不需要顶层 `version` 字段：

```yaml
services:
  db:
    image: mysql:8.4
    environment:
      MYSQL_DATABASE: ${MYSQL_DATABASE}
      MYSQL_USER: ${MYSQL_USER}
      MYSQL_PASSWORD: ${MYSQL_PASSWORD}
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD}
    volumes:
      - mysql_data:/var/lib/mysql
    healthcheck:
      test: ["CMD-SHELL", "mysqladmin ping -h 127.0.0.1 -u root -p\"$$MYSQL_ROOT_PASSWORD\" --silent"]
      interval: 5s
      timeout: 3s
      retries: 20
      start_period: 20s
    restart: unless-stopped

  api:
    build:
      context: .
    environment:
      BLOG_ENVIRONMENT: ${BLOG_ENVIRONMENT}
      BLOG_DATABASE_URL: ${BLOG_DATABASE_URL}
      BLOG_JWT_SECRET: ${BLOG_JWT_SECRET}
    ports:
      - "127.0.0.1:8000:8000"
    depends_on:
      db:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=2)"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 10s
    restart: unless-stopped

volumes:
  mysql_data:
```

要点：

- `BLOG_*` 是应用真正读取的变量；仅设置 `APP_ENV`、`DATABASE_URL` 或 `SECRET_KEY` 不会命中上一模块带 `BLOG_` 前缀的 Settings。
- `api` 的 `BLOG_DATABASE_URL` 中主机名是 Compose 服务名 `db`，不是 `localhost`。
- `$$MYSQL_ROOT_PASSWORD` 中的双美元符号让变量在数据库容器内展开，而不是被 Compose 预先替换。
- `depends_on` 的短写法只保证启动顺序；配合 `service_healthy` 才会等待数据库健康检查通过。
- `127.0.0.1:8000:8000` 只把端口发布到宿主机回环地址，适合宿主机 Nginx 再代理。纯本地学习若需要局域网访问，可按风险改成 `8000:8000`。
- 命名卷保存 MySQL 数据。`docker compose down` 默认保留命名卷，`docker compose down -v` 会删除卷中的数据库数据，不应作为普通停止命令。

贯穿项目的配置只接受一个 `BLOG_DATABASE_URL`，因此示例直接传入完整、经过 URL 编码的连接地址。`MYSQL_*` 负责初始化容器，二者的库名、用户和密码必须一致；生产环境更适合由 secret 管理平台生成并注入这些值，避免人工维护两份时漂移。

## 启动前先验证配置

```bash
docker compose config
```

该命令会解析变量并展开最终配置，适合检查缩进、服务名和端口。输出可能包含已展开的敏感值，不要把完整结果贴到公开日志或提交到仓库。

## 迁移与启动顺序

数据库进程就绪后，先运行一次迁移，再启动或更新应用：

```bash
docker compose build api
docker compose up -d db
docker compose run --rm api alembic upgrade head
docker compose up -d api
docker compose ps
```

这些命令假设 `alembic/env.py` 已按 SQLAlchemy 异步模板配置，能够使用 `BLOG_DATABASE_URL` 中的 `mysql+asyncmy://` 和异步 Engine。若项目的迁移环境仍使用同步 `engine_from_config()`，必须为迁移进程单独注入同步 URL（例如 `ALEMBIC_DATABASE_URL=mysql+pymysql://...`），在锁定依赖中安装对应同步驱动，并让 `env.py` 明确只读取该迁移变量；不能把 `mysql+asyncmy://` 直接交给同步 Engine，也不能为了迁移把应用的异步 URL 偷换成另一种含义。

在多副本环境中，不要让每个 Uvicorn worker 或每个容器在启动时同时执行迁移。迁移应由一个独立 job、发布步骤或明确的单次命令完成，失败时停止发布。

迁移是否能与旧版本应用并存，需要在发布设计中考虑。删除列、改名和收紧约束等破坏性变更通常需要“先兼容、再切换、后清理”的多阶段迁移。

## 常用 Compose 命令

启动并重新构建：

```bash
docker compose up --build -d
```

查看状态和日志：

```bash
docker compose ps
docker compose logs --tail=200 api
docker compose logs -f api db
```

在运行中的应用容器执行诊断：

```bash
docker compose exec api python --version
docker compose exec api python -c "from app.main import app; print(app.title)"
```

停止并保留数据卷：

```bash
docker compose down
```

不要把 `docker compose exec` 里的诊断命令写成会打印全部环境变量的形式，日志中可能出现数据库密码和密钥。

## 开发 Compose 与生产 Compose 的差异

开发环境常见：

- 绑定挂载源码。
- 使用 `--reload`。
- 暴露文档和调试日志。
- 直接发布数据库端口方便本机工具连接。

生产环境常见：

- 运行不可变镜像，不绑定挂载源码。
- 不使用 `--reload`。
- 数据库不对公网发布端口。
- 镜像由 CI 构建、标记并推送，服务器部署同一个镜像。
- 设置资源限制、健康检查、日志采集、重启与回滚策略。

不要把为了开发方便的源码卷挂载和空密码复制到生产配置。

## 关于旧 FastAPI 基础镜像

旧教程常见 `tiangolo/uvicorn-gunicorn-fastapi`。FastAPI 官方已经将该镜像标记为弃用，当前建议从官方 Python 镜像自行构建，并直接使用 Uvicorn 或 FastAPI CLI 的 worker 能力。

本文 Dockerfile 不依赖旧镜像。进程数量和 Gunicorn 迁移说明见 [Uvicorn、反向代理与生产部署](./05-Uvicorn与生产部署.md)。

## 常见问题

### 宿主机能连数据库，API 容器不能

容器中的 `127.0.0.1` 指向容器自己。Compose 中应使用 `db:3306`，并确认两个服务位于同一网络。

### api 比数据库先失败

单纯 `depends_on: [db]` 不等待 MySQL 接受连接。给数据库配置正确的 `healthcheck`，并使用 `condition: service_healthy`。应用本身仍应对短暂连接失败有合理重试或错误处理。

### 镜像构建很慢

确认先复制锁定依赖文件再复制源码，`.dockerignore` 排除了虚拟环境和 Git 历史，并观察究竟是哪一层失去缓存。

### 容器立即退出

查看：

```bash
docker compose ps
docker compose logs --tail=200 api
```

容器只在主进程运行时存活。常见原因是导入路径错误、依赖缺失、配置校验失败或数据库迁移未完成。

### 停止容器很慢

确认 `CMD` 使用 JSON 数组形式，并且没有通过 shell 脚本吞掉停止信号。应用的 lifespan 清理也应有超时，不能无限等待外部服务。

## 建议练习

1. 为一个现有 FastAPI 项目编写 Dockerfile 和 `.dockerignore`。
2. 构建镜像，用 `docker run --rm` 启动并访问 `/health/live`。
3. 检查容器内进程不是 root 用户。
4. 用 Compose 启动应用和 MySQL，确认 API 使用 `db` 作为数据库主机。
5. 临时让数据库健康检查失败，观察 API 是否被延后启动。
6. 从空命名卷执行 Alembic 迁移，再完成一次 CRUD。
7. `docker compose down` 后重新启动，验证数据仍在；理解但不要随意执行 `down -v`。

## 本节验收标准

- 镜像可以构建，容器以非 root 用户运行并响应健康检查。
- Dockerfile 的依赖层能复用缓存，生产镜像不包含测试代码，任何真实 `.env*` 都不会被错误复制。
- 配置和密钥在运行时注入，不出现在 Dockerfile 与 Git 中。
- API 使用 Compose 服务名连接数据库。
- 数据库未健康时 API 不会提前启动。
- Alembic 迁移作为独立单次步骤执行，不由每个 worker 并发执行。
- 能通过 `config`、`ps`、`logs` 和 `exec` 收集排障证据。

## 参考资料

- [FastAPI：FastAPI in Containers - Docker](https://fastapi.tiangolo.com/deployment/docker/)
- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/)
- [Docker Compose：Control startup and shutdown order](https://docs.docker.com/compose/how-tos/startup-order/)
- [Docker Compose：Services](https://docs.docker.com/reference/compose-file/services/)
