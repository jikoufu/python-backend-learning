# 08 测试与部署

这一模块把已经能运行的 FastAPI 应用推进到“可验证、可交付、可排障”的阶段。重点不是记住一组命令，而是建立一条可重复的交付链路：自动化测试先证明核心行为，容器镜像固定运行环境，部署检查再确认真实流量能够安全到达应用。

## 适用范围

本文档于 **2026-08-09** 核对，面向：

- Python 3.10 及以上版本。
- 使用 Pydantic v2 的当前 FastAPI 项目。
- pytest、HTTPX、AnyIO 和 SQLAlchemy 2.x 的常用接口。
- 使用 `docker compose` 命令的现代 Docker Compose。
- 由 Uvicorn 运行 ASGI 应用的部署方式。

示例只展示关键结构，不替代项目自己的依赖锁定文件。FastAPI、Starlette 与 HTTPX 的测试客户端存在配套关系，项目应锁定并一起升级这些依赖；若项目版本与本文不同，以该版本的官方文档和变更记录为准。

### 2026-08 测试客户端兼容性提示

截至 2026-08，Starlette 的测试客户端正处于从 `httpx` 向 `httpx2` 迁移的阶段：较新的 Starlette 已支持并优先使用 `httpx2`，对普通 `httpx` 后端的兼容属于弃用路径；与此同时，FastAPI 的部分官方安装说明和依赖组合仍直接使用 `httpx`，本文的异步示例也使用 `httpx.AsyncClient` 与 `httpx.ASGITransport`。

因此不要只看到弃用提示就全局替换导入：

1. 先锁定并记录经过测试的 FastAPI、Starlette、`httpx`/`httpx2` 组合。
2. `fastapi.testclient.TestClient` 的底层客户端以锁定的 Starlette 版本为准。
3. 直接异步调用 ASGI 应用时，使用项目已验证的客户端包；本文代码以 `httpx` 为基线。
4. 升级其中任一项后，先运行完整测试并检查弃用警告，再更新锁文件和代码。

如果锁定的 Starlette 明确要求或推荐 `httpx2`，可以为 `TestClient` 增加匹配版本的 `httpx2`；不要在未验证时删除异步测试仍在导入的 `httpx`。

## 前置知识

开始前应能完成：

- 创建 FastAPI 应用并拆分 Router。
- 使用 `Depends` 注入数据库 Session 和当前用户。
- 使用 SQLAlchemy 完成 CRUD，并理解 Alembic 迁移。
- 通过环境变量加载数据库地址、密钥等配置。
- 区分开发配置、测试配置和生产配置。

pytest 和 Docker 的通用知识分别以 [pytest 专题](../../../06-测试与质量工程/pytest/README.md) 和 [Docker 专题](../../../05-系统与工程化/Docker/README.md) 为权威位置；本模块只讲它们如何用于 FastAPI。

## 学习顺序

1. [接口测试基础](./01-接口测试基础.md)：使用 pytest 和 `TestClient` 验证 HTTP 行为。
2. [依赖覆盖与数据库隔离](./02-依赖覆盖与数据库隔离.md)：替换认证、数据库和外部服务，避免测试互相污染。
3. [异步接口与数据库测试](./03-异步接口与数据库测试.md)：使用 HTTPX `AsyncClient`、AnyIO 和异步 Session。
4. [Dockerfile 与 Docker Compose](./04-Dockerfile与Docker-Compose.md)：构建镜像并组合应用与数据库。
5. [Uvicorn、反向代理与生产部署](./05-Uvicorn与生产部署.md)：理解进程模型、代理头、健康检查和上线核对。
6. [CI 基本流程与排障](./06-CI基本流程与排障.md)：让测试和镜像构建自动执行，并按证据定位失败。

建议先掌握同步测试。只有测试中需要直接 `await` 异步数据库或异步服务时，再切换到异步测试，不要为了“看起来更高级”同时维护两套测试风格。

## 测试层次

一个 FastAPI 项目通常至少需要三层检查：

| 层次 | 运行方式 | 主要验证 | 不负责验证 |
| --- | --- | --- | --- |
| 业务单元测试 | 直接调用函数或 Service | 分支、计算、权限规则 | Router、序列化和真实数据库 |
| API 集成测试 | `TestClient` 或 `AsyncClient` 调用 ASGI 应用 | 路由、依赖、校验、响应和数据库副作用 | Nginx、TLS、真实网络 |
| 部署冒烟测试 | 对已启动服务发送真实 HTTP 请求 | 镜像、端口、迁移、代理和环境配置 | 全部业务边界 |

API 测试很重要，但不能替代生产拓扑中的冒烟测试。`TestClient` 和 `ASGITransport` 都在进程内调用应用，不会经过真实 TCP、反向代理或 TLS。

## 建议的测试目录

```text
project/
├── app/
│   ├── main.py
│   ├── api/
│   ├── db/
│   └── services/
├── tests/
│   ├── conftest.py
│   ├── api/
│   │   ├── test_auth.py
│   │   └── test_articles.py
│   ├── services/
│   └── integration/
├── alembic/
├── Dockerfile
├── compose.yaml
└── requirements.txt
```

测试文件与业务模块保持大致对应即可，不需要为每个源文件机械创建一个测试文件。

## 最小测试依赖

根据项目的依赖管理方式，将测试依赖写入开发依赖组或独立文件。例如：

```bash
python -m pip install pytest httpx anyio
```

上面的命令对应本文直接使用 `httpx.AsyncClient` 的示例。`TestClient` 是否还需要匹配版本的 `httpx2`，应按前述版本组合和实际弃用警告决定。

异步测试如果需要自动执行应用的 `lifespan`，本文示例还使用：

```bash
python -m pip install asgi-lifespan
```

数据库驱动、SQLAlchemy 和 Alembic 应与应用实际使用的版本一致。不要让 CI 临时安装未锁定的“最新版”，否则相同提交可能在不同日期得到不同结果。

## 模块完成标准

完成本模块后，应能独立证明以下结果：

- `pytest` 能在不启动真实端口的情况下测试 FastAPI 接口。
- 注册、登录、鉴权失败、权限不足和至少一个 CRUD 流程都有正反例测试。
- 测试不会连接生产数据库，不依赖执行顺序，重复运行结果一致。
- 能正确清理 `app.dependency_overrides`，测试之间不会泄漏登录用户或 Session。
- 异步项目能在同一个事件循环中完成请求和数据库断言。
- 能构建非特权用户运行的应用镜像，并通过环境变量传入配置。
- Compose 能等待数据库健康后启动应用，数据库数据存入命名卷。
- 能解释一个 Uvicorn worker 与多个 worker 的差异，以及 `lifespan`、连接池和内存如何随 worker 变化。
- 能配置可信反向代理、HTTPS 转发信息和必要的 `root_path`。
- CI 至少执行依赖安装、测试和镜像构建；失败时能从第一条有效错误开始定位。

## 版本核对与参考资料

- [FastAPI：Testing](https://fastapi.tiangolo.com/tutorial/testing/)
- [FastAPI：Async Tests](https://fastapi.tiangolo.com/advanced/async-tests/)
- [FastAPI：FastAPI in Containers](https://fastapi.tiangolo.com/deployment/docker/)
- [FastAPI：Server Workers](https://fastapi.tiangolo.com/deployment/server-workers/)
- [pytest：How to use fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html)
- [Docker Docs：Control startup order](https://docs.docker.com/compose/how-tos/startup-order/)
