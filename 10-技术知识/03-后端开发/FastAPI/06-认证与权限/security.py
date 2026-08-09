"""认证模块的安全工具。

这个文件只负责密码哈希和访问令牌，不依赖 FastAPI，也不访问数据库，
因此可以被接口层、服务层和测试直接复用。
"""

from datetime import datetime, timedelta, timezone
import os
from uuid import uuid4

import jwt
from pwdlib import PasswordHash


# 即使是教学示例也不使用公开固定回退密钥，避免误暴露后令牌可被伪造。
SECRET_KEY = os.getenv("FASTAPI_DEMO_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError(
        "缺少 FASTAPI_DEMO_SECRET_KEY；请按 README 生成本地随机密钥"
    )
ALGORITHM = "HS256"
ISSUER = "fastapi-auth-learning-demo"
AUDIENCE = "fastapi-auth-learning-api"
ACCESS_TOKEN_EXPIRE_MINUTES = 15

password_hash = PasswordHash.recommended()

# 用户不存在时也做一次真实的密码哈希校验，减少通过响应耗时枚举用户名的差异。
# 该值只在进程启动时生成一次。
DUMMY_PASSWORD_HASH = password_hash.hash("not-a-real-user-password")


def hash_password(plain_password: str) -> str:
    """把明文密码转换为可存储的单向哈希。"""

    return password_hash.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证明文密码是否与已保存哈希匹配。"""

    return password_hash.verify(plain_password, hashed_password)


def create_access_token(
    *,
    subject: str,
    expires_delta: timedelta | None = None,
) -> str:
    """为稳定且唯一的主体标识签发短期访问令牌。"""

    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": subject,
        "iat": now,
        "exp": expire,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "jti": uuid4().hex,
        "token_type": "access",
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """校验签名、算法、签发方、接收方、时效和必要声明。"""

    payload = jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM],
        issuer=ISSUER,
        audience=AUDIENCE,
        options={"require": ["sub", "iat", "exp", "iss", "aud", "jti"]},
    )
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise jwt.InvalidTokenError("sub 必须是非空字符串")
    if payload.get("token_type") != "access":
        raise jwt.InvalidTokenError("令牌类型不是 access")
    return payload
