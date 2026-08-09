# 02 CRUD、分页与关系加载

## 学习目标

本节使用 SQLAlchemy 2.x 风格完成用户 CRUD，并解决分页、唯一键冲突和关联数据加载问题。

需要掌握：

- 使用 `select()` 查询单条和多条数据。
- 使用 `add()`、`flush()`、`commit()` 和 `refresh()` 新增数据。
- 使用 `model_dump(exclude_unset=True)` 完成局部更新。
- 明确处理 404 和唯一键冲突。
- 识别 N+1 查询并选择合适的关系加载策略。

以下示例默认已经定义上一节的 `User`、`UserCreate`、`UserRead`、`SessionDep`，并通过单独函数完成密码哈希。

## 1. 新增数据

```python
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, session: SessionDep):
    exists = session.scalar(
        select(User).where(User.username == payload.username)
    )
    if exists is not None:
        raise HTTPException(status_code=409, detail="用户名已存在")

    user = User(
        username=payload.username,
        hashed_password=hash_password(payload.password),
    )
    session.add(user)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="用户名已存在")

    session.refresh(user)
    return user
```

为什么“先查一次”后仍然捕获 `IntegrityError`：两个并发请求可能同时查到用户名不存在。真正保证唯一性的必须是数据库唯一约束；预查询只是为了更早给出友好提示。

`refresh(user)` 会重新从数据库读取服务端生成的主键、时间等字段。

## 2. 查询单条数据

按主键查询可以使用 `Session.get()`：

```python
from fastapi import HTTPException


def get_user_or_404(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


@router.get("/{user_id}", response_model=UserRead)
def read_user(user_id: int, session: SessionDep):
    return get_user_or_404(session, user_id)
```

按非主键字段查询：

```python
statement = select(User).where(User.username == username)
user = session.scalar(statement)
```

如果业务要求“最多一条”，数据库也应当存在相应唯一约束，不能只依靠代码假设。

## 3. 查询列表与分页

```python
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import func, select


class UserPage(BaseModel):
    page: int
    page_size: int
    total: int
    items: list[UserRead]


@router.get("", response_model=UserPage)
def list_users(
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    total = session.scalar(select(func.count()).select_from(User)) or 0

    statement = (
        select(User)
        .order_by(User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = session.scalars(statement).all()

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": items,
    }
```

分页查询必须有稳定的 `order_by()`，否则数据库可以用不同顺序返回数据，导致重复或遗漏。

`offset/limit` 适合入门和普通后台列表。数据量大或翻到很深的页码时，偏移成本会升高，可以改用基于稳定唯一排序键的游标分页，例如 `id > last_id`。

## 4. 局部更新

定义所有字段可选的更新模型：

```python
from pydantic import BaseModel, Field


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=50)
    is_active: bool | None = None
```

更新接口：

```python
@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: int, payload: UserUpdate, session: SessionDep):
    user = get_user_or_404(session, user_id)
    update_data = payload.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(user, field, value)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="用户名已存在")

    session.refresh(user)
    return user
```

`exclude_unset=True` 区分“客户端没传这个字段”和“客户端明确传入 `null`”。是否允许设置为 `null` 仍由模型类型和数据库约束共同决定。

## 5. 删除数据

```python
from fastapi import Response


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, session: SessionDep) -> Response:
    user = get_user_or_404(session, user_id)
    session.delete(user)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
```

真实业务删除前需要确认：

- 是否允许物理删除。
- 是否存在外键引用。
- 关联对象应限制、级联还是置空。
- 是否需要保留审计记录或改为软删除。

这些规则应同时落实到数据库约束和业务代码，不能只写在接口说明里。

## 6. 关系加载与 N+1 问题

查询 20 篇文章后，逐篇访问作者，如果 ORM 又为每篇文章单独执行一次作者查询，就形成 N+1：

```text
1 次查询文章列表
+ N 次查询每篇文章的作者
```

可以根据关系类型显式预加载：

```python
from sqlalchemy import select
from sqlalchemy.orm import selectinload

statement = (
    select(Article)
    .options(selectinload(Article.author))
    .order_by(Article.id)
)
articles = session.scalars(statement).all()
```

常见策略：

- `selectinload()`：额外用一条 `IN` 查询批量加载关联对象，常用于一对多或列表场景。
- `joinedload()`：通过连接一次加载，常用于多对一；一对多时可能放大结果行数。
- 延迟加载：访问属性时才查询，写法方便但容易隐藏 N+1，异步代码中还可能触发不允许的隐式 I/O。

不要机械地预加载所有关系。应根据当前响应确实需要的字段选择加载策略。

## 7. 把查询与接口职责分开

当接口增多时，可以把数据库操作放进 `crud` 或 service 函数：

```python
def find_user_by_username(session: Session, username: str) -> User | None:
    return session.scalar(select(User).where(User.username == username))
```

接口层负责 HTTP：参数、状态码、依赖和响应模型。业务层负责规则与事务，数据访问函数负责查询。不要为了“分层”创建只有一行转发且没有清晰职责的文件。

## 常见错误

- 使用旧式 `session.query(User)` 作为新项目主线，导致新旧教程混杂。本模块统一使用 SQLAlchemy 2.x 的 `select()`。
- 列表查询没有稳定排序。
- 只在代码中查重，却没有数据库唯一约束。
- 捕获异常后忘记 `rollback()`，继续复用处于失败状态的 Session。
- 返回 ORM 对象时没有响应模型，导致内部字段意外暴露。
- 循环中反复访问未加载关系，产生 N+1 查询。

## 动手练习

1. 实现用户新增、详情、分页列表、局部更新和删除。
2. 同时发送两个相同用户名的注册请求，确认只有一个成功，另一个返回 409。
3. 为文章列表加载作者信息，打开 SQL 日志比较优化前后的查询次数。
4. 把分页最大值限制为 100，并验证没有排序时可能产生的问题。
5. 给删除行为写清楚外键和数据保留策略。

## 验收问题

1. 为什么预查询不能替代唯一约束？
2. `flush()`、`commit()` 和 `refresh()` 分别做什么？
3. `exclude_unset=True` 解决了什么问题？
4. 为什么分页必须指定稳定排序？
5. 什么是 N+1，`selectinload()` 在什么场景下有用？
