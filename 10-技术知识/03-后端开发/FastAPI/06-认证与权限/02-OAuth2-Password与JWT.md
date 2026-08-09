# 02 OAuth2 Password 与 JWT

## 本节目标

这一节把“账号密码登录”转换为后续请求可携带的 Bearer access token。

你需要掌握：

- `OAuth2PasswordRequestForm` 与 `OAuth2PasswordBearer` 各自做什么。
- OAuth2 Password 流程的适用范围和当前标准限制。
- JWT 的结构、签名和声明。
- 如何签发短期 token，并严格校验算法、签发方、接收方和过期时间。
- JWT 为什么不能保存秘密，也不能天然实现立即撤销。

## 1. 登录请求为什么是表单

配套接口：

```python
@app.post("/auth/token")
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    response: Response,
):
    if len(form_data.password) > 128:
        raise invalid_login()

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    ...
```

`OAuth2PasswordRequestForm` 接收的是：

```text
Content-Type: application/x-www-form-urlencoded

username=alice&password=UserPass123!
```

它不是 JSON 请求体。使用它需要安装表单解析依赖：

```powershell
python -m pip install python-multipart
```

手动调用：

```powershell
curl.exe -X POST "http://127.0.0.1:8010/auth/token" `
  -H "Content-Type: application/x-www-form-urlencoded" `
  -d "username=alice&password=UserPass123!"
```

登录成功返回：

```json
{
  "access_token": "<JWT 字符串>",
  "token_type": "bearer"
}
```

包含 access token 的成功响应应发送 `Cache-Control: no-store` 和 `Pragma: no-cache`，避免中间缓存保存凭证。登录表单本身没有替你限制密码长度；进入 Argon2 前要执行与注册一致的最大长度限制，同时在代理层设置合理请求体大小上限。

`token_type` 按约定返回小写 `bearer`。后续 HTTP 请求头使用：

```text
Authorization: Bearer <JWT 字符串>
```

## 2. 两个 FastAPI 安全组件不要混淆

### OAuth2PasswordRequestForm

职责：解析取 token 接口收到的用户名、密码及可选 scope 表单字段。

它不会：

- 查询用户。
- 校验密码。
- 自动生成 JWT。

### OAuth2PasswordBearer

```python
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")
```

职责：

- 告诉 OpenAPI 登录取 token 的地址。
- 从 `Authorization: Bearer ...` 提取 token 字符串。
- 缺少 Bearer 凭证时产生认证错误。

它不会：

- 验证 JWT 签名。
- 检查 token 是否过期。
- 查找当前用户。
- 判断角色权限。

真正校验发生在自己编写的 `decode_access_token()` 和 `get_current_user()` 中。

`tokenUrl` 使用相对 URL，便于应用部署到不同域名或路径前缀；它描述的是取 token 地址，不是当前接口路径。

## 3. OAuth2 Password 的适用边界

FastAPI 教程使用 Password 流程来清楚展示用户名密码、Bearer token 与依赖注入如何连接。它适合本地教学，也常见于同一团队控制客户端与 API 的简单或遗留系统。

但是，2025 年发布的 OAuth 2.0 Security Best Current Practice（RFC 9700）明确要求新的 OAuth 系统不要使用 Resource Owner Password Credentials Grant。主要原因是客户端直接接触用户密码，扩大凭证泄露面，也不适合 MFA、WebAuthn 和第三方客户端。

因此要区分：

- **本模块**：学习第一方账号密码认证的 FastAPI 实现。
- **对外 OAuth/OIDC、第三方客户端、统一登录**：优先使用成熟身份提供商和 Authorization Code + PKCE / OpenID Connect，不要把本例包装成自建完整授权服务器。

仅仅使用 `OAuth2PasswordRequestForm`，不代表应用已经完整、合规地实现了 OAuth 2.0 授权服务器。

## 4. JWT 是签名容器，不是加密容器

JWT 通常由三段组成：

```text
base64url(header).base64url(payload).signature
```

- Header：令牌类型和签名算法。
- Payload：声明，例如主体和过期时间。
- Signature：防止内容被无声篡改。

前两段通常任何拿到 token 的人都能解码查看。签名提供完整性与来源校验，不提供保密性。

所以 payload 不应该放：

- 密码、密码哈希。
- 身份证号、手机号等非必要隐私。
- API 密钥和数据库凭证。
- 不希望客户端读取的内部信息。

## 5. 关键声明

配套示例签发：

```python
payload = {
    "sub": subject,
    "iat": now,
    "exp": expire,
    "iss": ISSUER,
    "aud": AUDIENCE,
    "jti": uuid4().hex,
    "token_type": "access",
}
```

| 声明 | 含义 | 本例用途 |
| --- | --- | --- |
| `sub` | Subject | 稳定且唯一的用户 ID，而不是可变显示名 |
| `iat` | Issued At | 令牌签发时间 |
| `exp` | Expiration Time | 超时后必须拒绝 |
| `iss` | Issuer | 防止接受其他系统签发的 token |
| `aud` | Audience | 防止把发给其他 API 的 token 拿来使用 |
| `jti` | JWT ID | 唯一令牌标识，可用于审计或撤销列表 |
| `token_type` | 自定义类型 | 防止把 refresh token 当 access token 使用 |

`sub` 应在整个应用中唯一且稳定。用户名可能允许修改，因此真实项目通常放不可变的用户主键，并转换为字符串。

## 6. 签发短期 access token

```python
def create_access_token(*, subject: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "iss": ISSUER,
        "aud": AUDIENCE,
        "jti": uuid4().hex,
        "token_type": "access",
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")
```

注意：

- 使用带时区的 UTC 时间。
- access token 生命周期保持较短，示例为 15 分钟。
- `HS256` 使用共享密钥，所有验证方只要能验证也就能签发；多服务或第三方验证场景通常更适合非对称签名和密钥轮换。
- 密钥必须高熵、放在环境变量或密钥管理系统中，不能提交仓库。

本地生成高熵密钥：

```powershell
$env:FASTAPI_DEMO_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
```

不要把生成后的环境变量输出到终端、写进文档或提交 Git。

## 7. 严格校验 token

```python
payload = jwt.decode(
    token,
    SECRET_KEY,
    algorithms=["HS256"],
    issuer=ISSUER,
    audience=AUDIENCE,
    options={"require": ["sub", "iat", "exp", "iss", "aud", "jti"]},
)
```

安全重点：

- `algorithms` 必须由服务端固定，不能直接信任 token Header 自报的算法。
- 签名正确不等于 token 适用于本 API，还要检查 `iss` 和 `aud`。
- 声明存在不等于声明有效；PyJWT 会校验 `exp`、`iss` 和 `aud`，应用还要确认 `sub` 是非空字符串，并检查 `token_type`。
- 解析失败统一按无效凭证处理，不把“签名错误”“过期”“用户不存在”等内部细节返回给匿名调用者。
- 不要用“只解码不验签”的结果做授权决定。

## 8. access token、refresh token 与会话

本模块只实现短期 access token，不实现 refresh token。

这是有意的边界：refresh token 需要额外设计存储、轮换、复用检测、撤销、设备会话、退出登录和泄露响应。简单签一个“30 天 JWT”并不等于完成刷新机制。

JWT 也不会天然实现立即退出：

- 纯无状态 token 在过期前通常仍有效。
- 需要立即撤销时，可以维护会话表或 `jti` 撤销表、检查用户的 token 版本，或缩短 access token 生命周期并配合可撤销 refresh session。
- 权限变化是否立即生效，取决于每次是否查询服务器状态，或是否有撤销与版本策略。

## 常见误区

- “JWT 看起来乱码，所以内容是加密的”：Payload 可以被解码。
- “有 token 就代表有权限”：token 先用于认证，授权还要继续检查。
- “`OAuth2PasswordBearer` 会自动验证 JWT”：它主要提取 Bearer token。
- “过期时间越长越方便”：泄露后的可利用窗口也越长。
- “客户端传来的算法是什么就用什么”：允许算法必须由服务端固定。
- “把 access token 放到日志便于排查”：Bearer token 被谁拿到，谁就可能冒用。

## 建议练习

1. 使用正确和错误密码调用 `/auth/token`，比较状态码和错误信息。
2. 解码一个自己的 JWT Payload，确认能看到声明，并理解它不是加密数据。
3. 把 token 任意改动一个字符，访问 `/users/me`，应得到 `401`。
4. 临时把有效期改成几秒，等待过期后再次访问。
5. 修改服务端 `audience` 后验证旧 token，观察拒绝结果。
6. 解释为什么不能从 token Header 动态决定 `algorithms`。

## 本节验收

- 能说清表单登录与 JSON 登录请求的差异。
- 能分别解释两个 FastAPI OAuth2 组件的职责和非职责。
- 能独立签发包含 `sub`、`iat`、`exp`、`iss`、`aud` 的短期 token。
- 能严格校验签名、固定算法、时效、签发方和接收方。
- 能解释 JWT 可读、难以立即撤销，以及 Password 流程不适合新建第三方 OAuth 系统。
