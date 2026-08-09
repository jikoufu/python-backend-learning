# 01 SQLAlchemy 模型、引擎与 Session

## 学习目标

学完本节，需要能够：

- 解释 Engine、连接池、Session 和 ORM 模型分别负责什么。
- 使用 SQLAlchemy 2.x 的 `DeclarativeBase`、`Mapped` 和 `mapped_column()`。
- 为 FastAPI 编写请求级数据库依赖。
- 区分 ORM 模型、Pydantic 请求模型和响应模型。
- 避免全局共享 Session、泄漏连接和返回敏感字段。

## 1. 安装依赖

同步连接 MySQL 的学习组合：

```powershell
python -m pip install "SQLAlchemy>=2,<3" pymysql
```

连接地址建议从环境变量读取：

```powershell
$env:DATABASE_URL = "mysql+pymysql://app_user:replace_me@127.0.0.1:3306/fastapi_study?charset=utf8mb4"
```

不要把真实账号密码写进 Git。学习环境也建议创建权限受限的应用用户，不要长期使用无密码的 `root`。

## 2. 四个核心概念

### Engine

Engine 保存数据库方言、驱动和连接池配置。它通常在一个应用进程中创建一次，而不是每个请求创建一次。

```python
import os

from sqlalchemy import create_engine

DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)
```

`pool_pre_ping=True` 会在借出连接时检测连接是否仍然有效，适合可能被数据库回收空闲连接的长期运行服务。它不能代替正确的超时、重试和数据库监控。

### 连接池

连接池复用数据库连接，避免每个请求都重新完成 TCP 和数据库认证。连接池属于 Engine；Session 会按需从池中获取连接并在关闭后归还。

### ORM 模型

ORM 模型描述 Python 类与数据库表之间的映射：

```python
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
```

重点：

- `Mapped[int]` 等类型提示描述 Python 属性类型。
- `mapped_column()` 描述主键、长度、唯一约束、索引和默认值等数据库信息。
- `default=` 在 Python 侧产生默认值；`server_default=` 由数据库产生默认值，两者不是一回事。
- `unique=True` 是数据完整性约束；`index=True` 服务于查询，两者解决的问题不同。

### Session

Session 是一次数据库工作的上下文，也称工作单元。它负责跟踪 ORM 对象变化、执行 SQL 和控制事务。

```python
from sqlalchemy.orm import sessionmaker

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)
```

Session 不是全局缓存，也不是线程安全或并发任务安全的共享对象。常规 Web 服务应当让每个请求获得独立 Session，并在请求结束后关闭。

## 3. 接入 FastAPI 依赖注入

```python
from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
```

接口中使用：

```python
from fastapi import APIRouter
from sqlalchemy import select

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead])
def list_users(session: SessionDep):
    statement = select(User).order_by(User.id)
    return session.scalars(statement).all()
```

这里假设已经定义本节后面的 `UserRead`。列表接口同样必须用响应模型过滤 `hashed_password` 等内部字段。

请求结束时，上下文管理器会关闭 Session，把连接归还连接池。关闭 Session 不等于提交事务；是否提交必须由业务代码明确决定。

## 4. ORM 模型与 Pydantic 模型分离

客户端创建用户时需要明文密码，但数据库只保存密码哈希，对外响应则不应包含任何密码字段：

```python
from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_active: bool
```

三种对象的流转过程：

```text
JSON 请求
  ↓ UserCreate 校验
业务代码计算密码哈希
  ↓ User ORM 对象
数据库表
  ↓ 查询 User ORM 对象
UserRead 过滤并序列化
JSON 响应
```

`ConfigDict(from_attributes=True)` 允许 Pydantic v2 从 ORM 对象属性读取响应字段。

## 5. 表关系示例

一个用户可以拥有多篇文章：

```python
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    hashed_password: Mapped[str] = mapped_column(String(255))

    articles: Mapped[list["Article"]] = relationship(
        back_populates="author",
        cascade="all, delete-orphan",
    )


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    author: Mapped[User] = relationship(back_populates="articles")
```

`ForeignKey` 在数据库层保证引用关系；`relationship()` 负责 ORM 对象之间的导航。两者不能互相替代。

`cascade="all, delete-orphan"` 会影响删除行为，使用前必须先确认业务是否允许删除父对象时级联删除子对象。重要数据通常更适合软删除或明确的保留策略。

## 6. 建表方式的边界

学习最小示例时可以使用：

```python
Base.metadata.create_all(engine)
```

它只会创建当前不存在的表，不会可靠地把已有表迁移到新结构。进入正式项目后，应使用 Alembic 管理表结构版本，不要在应用每次启动时同时执行 `create_all()` 和 Alembic 迁移。

## 常见错误

### 全局创建一个 Session

错误示例：

```python
db = SessionLocal()
```

然后所有请求共享 `db`，会造成事务互相影响、连接长期占用以及并发安全问题。

### 在响应模型中包含内部字段

即使数据库保存的是密码哈希，也不应返回 `hashed_password`。哈希不是可以公开的信息。

### 把 ORM 当成 SQL 基础替代品

ORM 最终仍会生成 SQL。不了解索引、连接和事务，就无法判断慢查询或并发问题。

## 动手练习

1. 创建 `users` 和 `articles` 两个 ORM 模型。
2. 给 `username` 添加唯一约束，给 `author_id` 添加索引。
3. 编写 `get_db()`，确认请求结束后 Session 会关闭。
4. 分别定义 `UserCreate`、`UserRead`，确保响应中没有密码字段。
5. 打开 SQLAlchemy SQL 日志观察一次查询，但不要在生产环境长期输出包含敏感参数的详细 SQL。

## 验收问题

1. Engine、连接池和 Session 的关系是什么？
2. 为什么 Engine 通常全局创建，而 Session 不能全局共享？
3. `default` 和 `server_default` 有什么区别？
4. 为什么 ORM 模型不能直接代替所有请求与响应模型？
5. `create_all()` 为什么不能代替 Alembic？
