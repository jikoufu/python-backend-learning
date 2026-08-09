# 04 RBAC 与安全边界

## 本节目标

这一节在认证之后实现授权，并认识教程代码与生产安全系统之间的边界。

你需要掌握：

- RBAC 的用户、角色、权限三层关系。
- 使用依赖工厂复用角色检查。
- 为什么 RBAC 仍需配合资源所有权、租户和状态条件。
- OAuth2 scopes 与业务角色的区别。
- 令牌存储、撤销、密钥、日志、限流、XSS、CSRF 等上线前问题。

## 1. RBAC 解决什么问题

RBAC 是 Role-Based Access Control，核心关系是：

```text
用户 -> 角色 -> 权限 -> 操作
```

例如：

| 角色 | 权限示例 |
| --- | --- |
| `user` | 读取自己的资料、管理自己的文章 |
| `editor` | 审核和发布文章 |
| `admin` | 管理用户、调整角色 |

小型示例可以直接判断角色：

```python
if current_user.role != "admin":
    raise HTTPException(status_code=403, detail="权限不足")
```

接口增多后，应把判断封装为依赖，避免每个接口各写一套规则。

## 2. 可组合的角色依赖

配套代码使用依赖工厂：

```python
def require_roles(*allowed_roles: Role) -> Callable[..., UserInDB]:
    def role_checker(
        current_user: Annotated[UserInDB, Depends(get_current_active_user)],
    ) -> UserInDB:
        if current_user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="权限不足")
        return current_user

    return role_checker
```

管理员依赖只创建一次：

```python
require_admin = require_roles("admin")
```

接口组合：

```python
@app.get("/admin/users")
def list_users_for_admin(
    admin: Annotated[UserInDB, Depends(require_admin)],
):
    ...
```

多角色接口可以写：

```python
require_editor = require_roles("editor", "admin")
```

配套 `main.py` 的入门 `Role` 目前只有 `user` 和 `admin`。复制这个扩展示例前，要先把 `editor` 加入集中角色类型、数据库约束和迁移，并补齐相应测试，不能只改这一行。

规则采用默认拒绝：只有显式列出的角色才能通过。不要用“不是普通用户就算管理员”这类否定判断，因为以后新增角色时容易意外放权。

## 3. 角色不能来自不可信请求

角色只能由可信服务端流程授予：

- 新注册固定为最低权限。
- 管理员提升角色需要单独受保护的接口。
- 数据库约束角色合法值。
- 修改角色要留下操作者、目标用户、前后值和时间等审计记录。

禁止直接使用：

- 请求体里的 `role`。
- Header 里的 `X-User-Role`。
- 未验签 JWT Payload 里的角色。
- 前端隐藏按钮作为服务端权限控制。

前端隐藏按钮只改善用户体验，攻击者仍可以直接构造 HTTP 请求。

## 4. 从角色走向权限

只有两个角色时直接判断足够。角色增长后，把接口绑定到具体权限会更稳定：

```python
ROLE_PERMISSIONS = {
    "user": {"article:read", "article:update_own"},
    "editor": {"article:read", "article:publish"},
    "admin": {"article:read", "article:update_any", "user:manage"},
}
```

接口检查 `user:manage`，角色与权限映射由一个权威位置维护。这样业务接口不需要知道所有角色名称。

设计原则：

- 最小权限：只授予完成任务需要的能力。
- 默认拒绝：没有明确允许就拒绝。
- 职责分离：高风险操作可以要求不同角色或二次确认。
- 集中定义、逐接口执行：规则有权威来源，但每个入口都必须检查。

## 5. RBAC 仍然不够

角色是粗粒度授权。修改文章还要检查对象：

```python
if current_user.role != "admin" and article.owner_id != current_user.id:
    raise HTTPException(status_code=403, detail="不能修改其他用户的文章")
```

多租户系统至少同时检查：

```text
用户已认证
AND 用户属于当前租户
AND 资源属于当前租户
AND 用户角色具备操作权限
AND 用户满足资源所有权或成员关系
```

绝不能只根据 URL 或 Header 里的 `tenant_id` 切换租户。租户范围必须来自已认证身份的服务端成员关系，并进入数据库查询条件。

高风险授权还可能依赖：

- 资源当前状态，例如已结算订单不能修改。
- 时间或网络位置。
- 是否刚刚重新输入密码或完成 MFA。
- 操作者与审批者是否为不同人员。

这已经超出纯 RBAC，可视为属性或策略授权。不要为了所有情况强行堆更多角色。

## 6. OAuth2 scopes 与角色的区别

二者都能表达“允许做什么”，但视角不同：

- **角色**：用户在业务系统中的身份分组，例如管理员、编辑。
- **scope**：某个 access token 被授予的能力范围，例如 `articles:read`。

同一个管理员可以给某个客户端一枚只含读取 scope 的 token，此 token 不应该因为用户是管理员就自动获得全部能力。

复杂 OAuth2 系统常采用交集：

```text
最终允许 = 用户业务权限 ∩ 客户端获批 scope ∩ 当前资源条件
```

FastAPI 可通过 `Security`、`SecurityScopes` 和 `OAuth2PasswordBearer(scopes=...)` 声明 scope。学习顺序应先把本模块的用户认证、RBAC 和对象授权做对，再学习 scopes；不要把业务角色字符串简单塞进 scope 后认为模型已经完整。

## 7. 生产安全边界

### HTTPS

Bearer token 和密码必须通过 HTTPS 传输。JWT 自身签名不会阻止网络窃听。反向代理终止 TLS 时，还要正确配置可信代理头，并避免把认证接口暴露在另一个明文入口。

### 密钥管理和轮换

- 生产密钥不能硬编码、提交 Git、写入镜像或打印日志。
- 使用环境注入、密钥管理服务或编排平台 Secret。
- 不同环境、用途使用不同密钥。
- 设计轮换；非对称签名可通过 `kid` 选择验证公钥，但必须限制可信算法和密钥来源。
- 发生泄露时必须能快速更换密钥并使旧会话失效。

### token 生命周期、退出和撤销

- access token 保持短期。
- refresh token 需要服务端会话记录、轮换、复用检测和撤销。
- 高风险系统可保存 `jti` 撤销表或用户 token 版本。
- 修改密码、停用账号、删除成员关系时应明确哪些会话立即失效。
- 单纯删除浏览器里的 token 只完成客户端退出，不能撤销已被复制的 token。

### 浏览器存储、XSS 与 CSRF

没有一种浏览器存储方式自动解决全部风险：

- JavaScript 可读存储中的 token 容易被 XSS 窃取。
- `HttpOnly` Cookie 能降低 JavaScript 直接读取风险，但浏览器会自动携带 Cookie，需要 `SameSite`、CSRF token、Origin 检查等防护。
- `Secure` Cookie 只通过 HTTPS 发送，生产环境应开启。
- 选择方案要结合前后端部署方式、跨站需求和威胁模型，不能机械复制一段配置。

### CORS

CORS 是浏览器的跨域读取策略，不是认证或防火墙。脚本、移动端、服务器和攻击工具可以直接调用 API。不能用允许来源列表代替 JWT、权限或 CSRF 防护。

### 防暴力破解与账号枚举

- 登录、注册、找回和 MFA 接口按账号、IP、设备等维度限流。
- 错误响应不区分用户名不存在和密码错误。
- 不存在用户也执行虚拟哈希，减少明显耗时差异。
- 设计渐进延迟、验证码或临时锁定时要防止攻击者借此锁死他人账号。
- 监控异常失败率，但日志不能含密码或完整 token。

### 日志与审计

禁止记录：

- 明文密码和重置码。
- 完整 `Authorization` Header。
- 完整 access / refresh token。
- 密钥和密码哈希。

高风险操作应记录：操作者 ID、动作、目标、结果、时间、请求 ID 和必要来源信息，并保护审计日志不被普通业务管理员修改。

### 输入与错误处理

- 对用户名、密码长度和所有业务字段设置上下限。
- 对外返回稳定的通用认证错误，对内用请求 ID 关联安全日志。
- 不把 PyJWT 异常栈、数据库错误或密钥配置返回客户端。
- 认证系统同样需要依赖更新、静态检查、测试和安全评审。

## 8. 自建认证与使用身份提供商

以下需求出现时，应认真评估成熟身份提供商或经过审计的认证组件：

- MFA、WebAuthn、短信或邮件验证。
- 企业 SSO、OIDC、SAML。
- 多设备会话与细粒度撤销。
- 社交登录和第三方客户端授权。
- 密钥轮换、风险检测、合规审计。

FastAPI 提供安全方案与依赖组合工具，但不会替你完成身份系统的全部安全设计。

## 常见误区

- “管理员可以跳过所有资源检查”：是否允许取决于明确业务规则，不能默认。
- “角色存在 JWT 中就不能伪造”：只有严格验签后才可信，而且仍可能过时。
- “Cookie 一定比 Header 安全”或反之：风险类型不同，需要完整方案。
- “实现退出就是前端删 token”：被复制的 token 仍可能有效。
- “日志脱敏以后可以记录完整 token”：Bearer token 不应进入普通日志。

## 建议练习

1. 新增 `editor` 角色，并通过集中权限映射允许发布文章但禁止管理用户。
2. 给文章加入 `tenant_id`，让数据库查询同时限制租户和资源 ID。
3. 设计“管理员只能停用普通用户，不能停用自己”的额外业务规则。
4. 为角色变更列出审计日志字段。
5. 分别为 SPA 的 Header token 方案和 Cookie 会话方案写出 XSS/CSRF 威胁清单。
6. 设计密码修改后使所有旧会话失效的 token 版本方案。

## 本节验收

- 能实现默认拒绝、可复用的角色或权限依赖。
- 能证明注册请求和普通用户无法自行提升角色。
- 能把角色检查与对象所有权、租户边界分开实现。
- 能解释业务角色与 OAuth2 scope 的不同职责。
- 能列出 JWT 上线仍需补齐的密钥、HTTPS、撤销、存储、限流和审计措施。
- 能根据系统需求判断继续自建还是接入成熟身份提供商。
