"""阶段 6：认证与权限的可运行组合示例。

本例用内存字典代替数据库，重启后注册数据会消失。真正项目应把
get_user_by_username、get_user_by_id 和注册写入替换为 CRUD/Repository。
"""

from collections.abc import Callable
from typing import Annotated, Literal
from uuid import uuid4

import jwt
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


Role = Literal["user", "admin"]
MAX_PASSWORD_LENGTH = 128
Password = Annotated[
    SecretStr,
    Field(min_length=8, max_length=MAX_PASSWORD_LENGTH),
]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    password: Password
    full_name: str | None = Field(default=None, max_length=50)


class UserPublic(BaseModel):
    id: str
    username: str
    full_name: str | None = None
    role: Role
    disabled: bool


class UserInDB(UserPublic):
    hashed_password: str


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class Article(BaseModel):
    id: int
    title: str
    owner_id: str


class ArticleUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=100)


app = FastAPI(title="阶段 6：FastAPI 认证与权限")

# tokenUrl 是 OpenAPI 中的取令牌地址，Swagger UI 会用它展示 Authorize 流程。
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """保留字段错误，但不把密码等原始输入回显给客户端。"""

    sanitized_errors = []
    for error in exc.errors():
        sanitized_error = dict(error)
        sanitized_error.pop("input", None)
        sanitized_errors.append(sanitized_error)

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": jsonable_encoder(sanitized_errors)},
    )


def make_demo_user(
    *, username: str, plain_password: str, full_name: str, role: Role
) -> UserInDB:
    """只用于生成本地演示账号，生产代码不能在源码中放真实密码。"""

    return UserInDB(
        id=f"user:{username}",
        username=username,
        full_name=full_name,
        role=role,
        disabled=False,
        hashed_password=hash_password(plain_password),
    )


# 内存数据只用于学习。保存的是哈希，而不是明文密码。
users_db: dict[str, UserInDB] = {
    "alice": make_demo_user(
        username="alice",
        plain_password="UserPass123!",
        full_name="普通用户 Alice",
        role="user",
    ),
    "admin": make_demo_user(
        username="admin",
        plain_password="AdminPass123!",
        full_name="管理员",
        role="admin",
    ),
}

articles_db: dict[int, Article] = {
    1: Article(id=1, title="Alice 的文章", owner_id="user:alice"),
    2: Article(id=2, title="管理员的文章", owner_id="user:admin"),
}


def get_user_by_username(username: str) -> UserInDB | None:
    return users_db.get(username)


def get_user_by_id(user_id: str) -> UserInDB | None:
    return next((user for user in users_db.values() if user.id == user_id), None)


def authenticate_user(username: str, plain_password: str) -> UserInDB | None:
    """使用相同错误路径校验账号和密码，避免泄露是哪一项不正确。"""

    user = get_user_by_username(username)
    stored_hash = user.hashed_password if user is not None else DUMMY_PASSWORD_HASH
    password_is_valid = verify_password(plain_password, stored_hash)

    if user is None or not password_is_valid:
        return None
    return user


def invalid_credentials() -> HTTPException:
    """为每次认证失败创建独立异常对象。"""

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证登录凭证",
        headers={"WWW-Authenticate": "Bearer"},
    )


def invalid_login() -> HTTPException:
    """用统一对外信息拒绝登录，不暴露账号或密码哪一项错误。"""

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="用户名或密码错误",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> UserInDB:
    """校验 Bearer token，再用 sub 查询最新用户状态。"""

    try:
        payload = decode_access_token(token)
        subject = payload["sub"]
    except (jwt.InvalidTokenError, KeyError):
        raise invalid_credentials()

    user = get_user_by_id(subject)
    if user is None:
        raise invalid_credentials()
    return user


def get_current_active_user(
    current_user: Annotated[UserInDB, Depends(get_current_user)],
) -> UserInDB:
    if current_user.disabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前账号已停用",
        )
    return current_user


def require_roles(*allowed_roles: Role) -> Callable[..., UserInDB]:
    """创建可组合的 RBAC 依赖；未列出的角色默认拒绝。"""

    def role_checker(
        current_user: Annotated[UserInDB, Depends(get_current_active_user)],
    ) -> UserInDB:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="权限不足",
            )
        return current_user

    return role_checker


require_admin = require_roles("admin")


@app.get("/health")
def health_check() -> dict[str, str]:
    """公开接口，用来与受保护接口比较。"""

    return {"status": "ok"}


@app.post(
    "/auth/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
)
def register(user_create: UserCreate) -> UserInDB:
    if get_user_by_username(user_create.username) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="用户名已存在",
        )

    # 请求模型没有 role 字段，新注册用户只能得到服务端指定的最低权限。
    user = UserInDB(
        id=f"user:{uuid4().hex}",
        username=user_create.username,
        full_name=user_create.full_name,
        role="user",
        disabled=False,
        hashed_password=hash_password(user_create.password.get_secret_value()),
    )
    users_db[user.username] = user
    return user


@app.post("/auth/token", response_model=Token)
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    response: Response,
) -> Token:
    if len(form_data.password) > MAX_PASSWORD_LENGTH:
        raise invalid_login()

    user = authenticate_user(form_data.username, form_data.password)
    if user is None or user.disabled:
        raise invalid_login()

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return Token(access_token=create_access_token(subject=user.id))


@app.get("/users/me", response_model=UserPublic)
def read_current_user(
    current_user: Annotated[UserInDB, Depends(get_current_active_user)],
) -> UserInDB:
    return current_user


@app.get("/admin/users", response_model=list[UserPublic])
def list_users_for_admin(
    _admin: Annotated[UserInDB, Depends(require_admin)],
) -> list[UserInDB]:
    return list(users_db.values())


@app.put("/articles/{article_id}", response_model=Article)
def update_article(
    article_id: int,
    article_update: ArticleUpdate,
    current_user: Annotated[UserInDB, Depends(get_current_active_user)],
) -> Article:
    article = articles_db.get(article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="文章不存在")

    # RBAC 只回答角色能力；资源所有权仍要单独检查。
    if current_user.role != "admin" and article.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="不能修改其他用户的文章")

    updated_article = article.model_copy(update={"title": article_update.title})
    articles_db[article_id] = updated_article
    return updated_article
