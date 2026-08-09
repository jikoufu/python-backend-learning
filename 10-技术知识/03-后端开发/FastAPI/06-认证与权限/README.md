# 06 认证与权限

## 模块目标

这一模块完成从“用户提交密码”到“接口只允许正确的人执行正确操作”的完整最小闭环。

学完后需要能够解释并实现：

- 密码只保存单向哈希，登录时做哈希校验。
- 使用 OAuth2 Password 表单接收用户名和密码。
- 签发并严格校验短期 JWT access token。
- 通过依赖注入获取当前用户并保护接口。
- 正确区分 `401 Unauthorized` 与 `403 Forbidden`。
- 使用 RBAC 限制角色，并继续检查资源所有权。
- 识别密钥、令牌存储、撤销、XSS、CSRF 和多租户等安全边界。

> 适用范围：Python 3.10+、Pydantic v2、PyJWT 2.x。内容依据官方资料于 2026-08-09 核对。示例用于本地学习，不是可直接上线的身份系统。

## 前置知识

建议先完成：

- `03-Pydantic数据校验`：区分请求模型与响应模型。
- `04-依赖注入`：理解 `Depends` 和多层依赖。
- `05-数据库与ORM`：理解用户记录和 Session；本模块为方便独立运行，暂用内存字典模拟数据库。

## 文件与学习顺序

| 顺序 | 文件 | 要解决的问题 |
| --- | --- | --- |
| 1 | [01-密码哈希与注册.md](01-密码哈希与注册.md) | 为什么不能保存明文密码，注册时如何安全落库 |
| 2 | [02-OAuth2-Password与JWT.md](02-OAuth2-Password与JWT.md) | 登录表单、Bearer token 和 JWT 如何配合 |
| 3 | [03-当前用户与接口保护.md](03-当前用户与接口保护.md) | 如何从 token 得到当前用户并保护接口 |
| 4 | [04-RBAC与安全边界.md](04-RBAC与安全边界.md) | 如何做角色授权、所有权检查和生产安全设计 |
| 5 | [05-综合练习与验收.md](05-综合练习与验收.md) | 如何验证自己真正掌握了这一模块 |

配套代码：

- `security.py`：密码哈希、JWT 签发与校验，和 Web 框架、数据库解耦。
- `main.py`：注册、登录、当前用户、管理员接口和文章所有权检查。
- `requirements.txt`：运行示例所需依赖。

## 先建立正确模型

认证与授权不是一件事：

```text
注册：明文密码 -> Argon2 哈希 -> 只保存哈希
登录：账号和密码 -> 校验哈希 -> 签发短期 access token
请求：Bearer token -> 校验 JWT -> 用 sub 查用户 -> 检查账号状态
授权：当前用户 -> 检查角色 -> 检查资源所有权 -> 执行业务
```

- **认证（Authentication）**：确认调用者是谁。
- **授权（Authorization）**：确认这个调用者能做什么。
- **JWT**：一种有签名的令牌格式，不是权限系统，也不是加密保险箱。
- **RBAC**：按角色授予能力，不能代替“这条数据是不是你的”这类对象级授权。

## 运行完整示例

进入本目录后安装依赖：

```powershell
python -m pip install -r requirements.txt
```

生成本地随机密钥：

```powershell
$env:FASTAPI_DEMO_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
```

这条命令直接把随机输出赋给当前进程环境变量，不会把生成后的密钥明文写进命令历史。缺少该变量时示例会拒绝启动。

启动：

```powershell
python -m uvicorn main:app --reload --port 8010
```

打开：

```text
http://127.0.0.1:8010/docs
```

演示账号：

| 角色 | 用户名 | 密码 |
| --- | --- | --- |
| 普通用户 | `alice` | `UserPass123!` |
| 管理员 | `admin` | `AdminPass123!` |

这些账号只存在于本地示例进程中。源码里的演示密码不能照搬到真实系统。

### Swagger UI 操作顺序

1. 调用公开接口 `GET /health`。
2. 点击页面右上角 **Authorize**。
3. 输入 `alice` 和 `UserPass123!`，其余字段保持默认。
4. 调用 `GET /users/me`，应返回 Alice 且不包含密码哈希。
5. 调用 `GET /admin/users`，应返回 `403`。
6. 退出授权后用管理员账号重新授权，`GET /admin/users` 应返回 `200`。
7. Alice 可修改文章 `1`，不能修改文章 `2`；管理员可以修改二者。

## 示例的组合边界

换成真实数据库时，不需要重写 JWT 和依赖链，只替换这些位置：

```text
get_user_by_username()  -> 按用户名查询 User 表
get_user_by_id()        -> 按稳定用户 ID 查询 User 表
register()              -> 在事务中写入用户记录
users_db / articles_db  -> SQLAlchemy Repository 或 CRUD
```

真实项目还应把 `security.py` 放到 `app/core/security.py`，把依赖放到 `app/api/deps.py`，把接口放进 Router。目录拆分本身不改变认证流程。

## 模块总验收

只有同时满足以下条件，才算完成本模块：

- 数据库或内存存储中没有明文密码，响应中也没有密码哈希。
- 错误密码、伪造 token、过期 token 都得到 `401` 和 `WWW-Authenticate: Bearer`。
- 已登录但角色不足或无资源权限时得到 `403`。
- token 的签名算法由服务端固定，且校验 `exp`、`iss`、`aud`、`sub`。
- 当前用户从服务端数据源重新查询，停用或删除用户不能继续访问。
- 新用户不能通过请求体给自己设置 `admin`。
- 普通用户不能修改别人的资源，管理员行为符合明确业务规则。
- 能说清 JWT 无法天然解决立即退出、撤销和权限即时变更。

详细操作矩阵见 [05-综合练习与验收.md](05-综合练习与验收.md)。

## 官方参考

- [FastAPI：OAuth2 with Password（and hashing），Bearer with JWT](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- [FastAPI：OAuth2 scopes](https://fastapi.tiangolo.com/advanced/security/oauth2-scopes/)
- [pwdlib：PasswordHash API](https://frankie567.github.io/pwdlib/reference/pwdlib/)
- [PyJWT：Usage Examples](https://pyjwt.readthedocs.io/en/stable/usage.html)
- [RFC 7519：JSON Web Token](https://www.rfc-editor.org/rfc/rfc7519)
- [RFC 9700：OAuth 2.0 Security Best Current Practice](https://www.rfc-editor.org/rfc/rfc9700)
