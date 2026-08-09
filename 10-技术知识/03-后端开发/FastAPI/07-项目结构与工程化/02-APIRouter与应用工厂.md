# 02 APIRouter 与应用工厂

## 本节目标

这一节学习：

- 如何用 `APIRouter` 按业务主题拆分接口。
- 如何聚合 `/api/v1` 路由，并统一设置前缀、标签和依赖。
- 如何使用应用工厂集中组装 FastAPI 应用。
- 如何避免路由重复、循环导入和版本目录失控。

## 1. APIRouter 是什么

`APIRouter` 可以理解为一个可组合的“小型 FastAPI”。它支持路径操作、依赖、响应说明、标签等配置，最后通过 `include_router()` 加入主应用。

文章路由可以单独放在 `app/api/v1/endpoints/articles.py`：

```python
from fastapi import APIRouter, status

from app.schemas.articles import ArticleCreate, ArticleOut

router = APIRouter(prefix="/articles", tags=["articles"])


@router.get("", response_model=list[ArticleOut])
async def list_articles() -> list[ArticleOut]:
    ...


@router.post(
    "",
    response_model=ArticleOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_article(payload: ArticleCreate) -> ArticleOut:
    ...


@router.get("/{article_id}", response_model=ArticleOut)
async def get_article(article_id: int) -> ArticleOut:
    ...
```

这里使用空字符串 `""` 表示集合路径 `/articles`，使用 `/{article_id}` 表示单个资源。

## 2. 路由聚合

不要让 `main.py` 逐个导入所有 endpoint 文件。先在版本内部聚合：

```python
# app/api/v1/router.py
from fastapi import APIRouter

from app.api.v1.endpoints import articles, auth, users

router = APIRouter()
router.include_router(auth.router)
router.include_router(users.router)
router.include_router(articles.router)
```

再在 API 总入口增加版本前缀：

```python
# app/api/router.py
from fastapi import APIRouter

from app.api.v1.router import router as v1_router

api_router = APIRouter()
api_router.include_router(v1_router, prefix="/v1")
```

主应用只需要加入一次：

```python
app.include_router(api_router, prefix="/api")
```

最终路径为：

```text
/api/v1/auth/token
/api/v1/users/me
/api/v1/articles
```

前缀只在一个层级声明一次。不要同时在 endpoint、版本 Router 和主应用重复写 `/api/v1`。

## 3. Router 级配置

### 统一依赖

如果整个后台管理路由都要求管理员权限，可以声明 Router 级依赖：

```python
from fastapi import APIRouter, Depends

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)
```

这种写法只要求依赖成功执行，不会把返回值传给接口函数。如果接口还需要使用当前管理员对象，应在接口参数中显式声明依赖。

### 统一错误说明

Router 可以复用 OpenAPI 响应说明：

```python
COMMON_AUTH_RESPONSES = {
    401: {"description": "未登录或凭证无效"},
    403: {"description": "权限不足"},
}

router = APIRouter(
    prefix="/articles",
    tags=["articles"],
    responses=COMMON_AUTH_RESPONSES,
)
```

这只是在 OpenAPI 中声明接口契约，不会自动生成实际异常处理逻辑。实际响应仍需由业务代码和异常处理器保证。

### 标签

标签应按客户端能够理解的业务资源命名，例如 `articles`、`users`、`auth`。不要使用 `router1`、`module-a` 这类只描述代码位置的名称。

## 4. 路由顺序与路径设计

静态路径应放在动态路径之前：

```python
@router.get("/me")
async def get_me():
    ...


@router.get("/{user_id}")
async def get_user(user_id: int):
    ...
```

如果动态路由先注册，请求 `/users/me` 可能先匹配 `/{user_id}`，再因为 `me` 不能转换为整数而得到校验错误。

同一项目应统一以下风格：

- 集合使用 `/articles` 还是 `/articles/`。
- 更新使用 `PUT`、`PATCH`，还是两者分别表达全量与部分更新。
- URL 使用复数资源名，不把动作写成 `/getArticles`。
- 由状态码表达结果，不在所有路径末尾增加 `success`。

FastAPI 对尾部斜杠可能产生重定向。不要让客户端依赖这种重定向来弥补不一致的路径设计。

## 5. API 版本

`/api/v1` 表示对外契约版本，不代表每次内部重构都要创建新版本。

适合创建 `v2` 的情况：

- 删除或重命名客户端依赖的字段。
- 修改字段语义或类型。
- 改变现有接口的认证方式或主要行为。
- 无法通过向后兼容方式演进。

不需要创建 `v2` 的情况：

- Router 移动了文件位置。
- Service 或 Repository 被重构。
- 修复了不符合原契约的缺陷。
- 新增可选字段或新资源，且旧客户端仍可正常工作。

版本目录只隔离 HTTP 契约。Service、Repository 等内部逻辑可以被多个版本复用，不要复制整个项目目录。

## 6. 应用工厂

把应用创建过程放入函数，可以让测试、脚本和不同运行环境创建独立实例：

```python
# app/factory.py
from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.lifespan import lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        debug=settings.debug,
        lifespan=lifespan,
    )
    application.state.settings = settings

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(api_router, prefix="/api")
    return application
```

单独保留一个 ASGI 入口：

```python
# app/main.py
from app.factory import create_app

app = create_app()
```

启动命令：

```bash
python -m uvicorn app.main:app --reload
```

`app = create_app()` 保留了 Uvicorn 默认的模块导入入口。测试应从 `app.factory` 导入 `create_app`，而不是导入会立即创建默认应用的 `app.main`；这样测试才能先传入隔离配置。也可以使用 `uvicorn app.factory:create_app --factory`，但团队应只选一种清晰入口并写进项目 README。

应用工厂应该负责“组装”，不应该在函数中：

- 执行耗时数据库查询。
- 自动创建生产数据库表。
- 启动无法关闭的后台线程。
- 导入真实业务数据。

这些有生命周期的工作应由 `lifespan` 管理。

## 7. 注册函数

当 `create_app()` 变长时，可以按职责拆成注册函数：

```python
def register_routes(app: FastAPI) -> None:
    app.include_router(health_router)
    app.include_router(api_router, prefix="/api")


def register_middlewares(app: FastAPI) -> None:
    app.add_middleware(...)


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.settings = settings

    register_middlewares(app)
    register_exception_handlers(app)
    register_routes(app)
    return app
```

注册函数直接接收 `app`，比在 endpoint 模块中反向导入全局 `app` 更容易理解，也能避免循环导入。健康检查不属于版本化业务 API，因此示例把 `health_router` 注册在根路径，把业务 `api_router` 放在 `/api` 下。

## 8. 常见错误

### endpoint 导入主应用

错误方向：

```python
from app.main import app
```

endpoint 应导出 `router`，由主应用主动包含它。否则 `main.py` 导入 endpoint、endpoint 又导入 `main.py`，很容易发生循环导入。

### 路由被包含两次

如果 `/articles` 在版本 Router 和主应用各 `include_router()` 一次，OpenAPI 和运行时都会出现重复操作。保持唯一聚合链：

```text
endpoint router → v1 router → api router → FastAPI app
```

### 在导入阶段连接外部资源

模块导入应该尽量只声明类、函数和路由。数据库连接池、HTTP 客户端等资源放入 `lifespan`，否则测试在收集模块时就可能连接外部系统。

## 建议练习

1. 把 `users`、`auth`、`articles` 拆成三个 endpoint Router。
2. 创建 `api/v1/router.py` 聚合三个 Router。
3. 创建 `api/router.py` 添加 `/v1` 前缀。
4. 编写 `create_app()`，统一注册路由和异常处理器。
5. 给管理员 Router 添加 Router 级权限依赖。
6. 打开 `/docs`，检查路径、标签和响应说明。

## 验收标准

- `main.py` 不再逐个声明业务接口。
- 每个路径只注册一次，前缀没有重复。
- `/users/me` 等静态路径不会被 `/{user_id}` 抢先匹配。
- endpoint 文件只导出 Router，不导入全局 `app`。
- 导入 `app.factory` 不会创建默认 Settings、应用实例或外部连接。
- 测试可以调用 `create_app(test_settings)` 创建独立应用。
- 能解释哪些变化需要新 API 版本，哪些只是内部重构。

## 参考资料

- [FastAPI：Bigger Applications - Multiple Files](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- [FastAPI：APIRouter Reference](https://fastapi.tiangolo.com/reference/apirouter/)
