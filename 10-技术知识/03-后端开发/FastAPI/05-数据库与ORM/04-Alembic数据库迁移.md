# 04 Alembic 数据库迁移

## 学习目标

本节学习如何用 Alembic 为数据库结构建立可审查、可执行、可追踪的版本历史。

需要掌握：

- 初始化 Alembic 环境。
- 让 Alembic 读取 SQLAlchemy 模型元数据。
- 创建并人工审查自动生成的迁移。
- 执行升级、查看当前版本并在开发环境练习回退。
- 理解自动生成的能力边界和生产迁移风险。

> 适用范围：Alembic 1.x 与 SQLAlchemy 2.x；核对日期：2026-08-09。Alembic 的中间版本可能包含不兼容变化，项目应在依赖文件中限定并测试版本范围。

## 1. 为什么不能只用 `create_all()`

`Base.metadata.create_all(engine)` 适合空数据库的教学演示，但它不会形成结构变更历史，也不能可靠处理重命名、删除列、数据迁移等变化。

Alembic 会为每次变更创建版本脚本：

```text
模型变更
  ↓
生成候选迁移
  ↓ 人工审查和补充
版本脚本进入 Git
  ↓
测试环境执行
  ↓
生产环境按流程执行
```

## 2. 安装与初始化

```powershell
python -m pip install "alembic>=1,<2"
alembic init alembic
```

典型结构：

```text
alembic.ini
alembic/
├── env.py
├── script.py.mako
└── versions/
```

`versions/` 中的迁移脚本必须提交到 Git。不要提交真实数据库密码。

## 3. 配置模型元数据

假设应用中统一导出了 `Base`：

```python
# app/db/base.py
from app.models.article import Article
from app.models.user import User
from app.db.session import Base

__all__ = ["Base", "User", "Article"]
```

在 `alembic/env.py` 中加载元数据：

```python
import os

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.db.base import Base

config = context.config
database_url = os.environ["DATABASE_URL"]
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

target_metadata = Base.metadata
```

这里导入所有模型很重要，否则 `Base.metadata` 不知道未加载的表，自动生成结果就会缺失。

连接地址也可以通过项目配置对象提供。核心原则是：迁移和应用使用同一套受控配置来源，秘密不写入 `alembic.ini`。

如果 URL 中可能包含特殊字符，优先使用 SQLAlchemy URL 对象和项目验证过的配置方式；上面的 `%` 处理针对 Alembic 配置文件插值，不能代替正确的 URL 编码。

### 异步应用怎样运行迁移

应用使用 `AsyncEngine`，不代表迁移脚本本身也会自动异步。必须明确选择一种方案：

1. 初始化 Alembic 的异步模板：

   ```powershell
   alembic init -t async alembic
   ```

   生成的 `env.py` 使用异步 Engine，并通过 `await connection.run_sync(...)` 执行迁移上下文；这时可以使用 `mysql+asyncmy://` 之类的异步 URL。
2. 迁移进程单独使用同步驱动，例如应用使用 `mysql+asyncmy://`，迁移使用指向同一数据库的 `mysql+pymysql://`。这时要安装同步驱动，并把迁移 URL 作为受控配置单独注入。

不能把异步驱动 URL 直接交给上面同步的 `engine_from_config()` 后假设它会自动工作。无论选择哪种方案，应用模型和迁移仍应共享同一个 `Base.metadata`，CI 也必须使用与 `env.py` 匹配的 URL 与驱动。

## 4. 第一次迁移

确认目标数据库存在后执行：

```powershell
alembic revision --autogenerate -m "create users and articles"
```

这会在 `alembic/versions/` 生成候选脚本。打开它，检查 `upgrade()` 和 `downgrade()`：

```python
def upgrade() -> None:
    op.create_table(...)


def downgrade() -> None:
    op.drop_table(...)
```

自动生成不是“自动正确”。至少检查：

- 表名和列名是否正确。
- 字段类型、长度、可空性和默认值是否符合预期。
- 主键、唯一约束、外键和索引是否完整。
- 删除或改类型是否会丢数据。
- 表创建和删除顺序是否满足外键关系。
- `downgrade()` 是否真的可行，还是会造成不可恢复的数据损失。

审查后执行：

```powershell
alembic upgrade head
```

## 5. 常用命令

```powershell
# 查看数据库当前版本
alembic current

# 查看迁移历史
alembic history

# 查看当前迁移分支的头版本
alembic heads

# 生成候选迁移
alembic revision --autogenerate -m "add user role"

# 升级到最新版本
alembic upgrade head

# 仅在可恢复的开发/测试环境练习回退一个版本
alembic downgrade -1

# 检查模型是否还有未生成的升级操作
alembic check
```

生产环境执行 `downgrade` 前必须确认迁移支持安全回退并已有备份；很多删除列或数据转换无法无损逆转。

## 6. 自动生成识别不了什么

Alembic 会比较数据库结构和 `target_metadata`，但仍需要人工判断。常见风险：

- 字段或表重命名可能被识别成“删除旧对象 + 新建对象”。
- 数据内容转换需要手写 `op.execute()` 或独立迁移程序。
- 某些约束、服务端默认值、表达式索引和数据库方言特性需要额外配置或手工调整。
- 修改非空列时，旧数据可能存在空值，需要先回填。
- 大表加索引、改类型或重建表可能长时间锁表。

因此正确流程是：生成、审查、在副本或测试环境执行、验证，再发布。

## 7. 新增非空列的安全顺序

假设需要为已有用户增加必填 `role`：

直接增加没有默认值的非空列可能失败。更稳妥的扩展迁移思路：

1. 先新增可空列，或提供明确的服务端默认值。
2. 分批回填历史数据。
3. 部署能同时兼容新旧结构的应用版本。
4. 确认所有数据已回填。
5. 再把列改成非空，必要时删除临时默认值。

这种“扩展 → 迁移数据 → 收缩”的方式有利于滚动发布和快速回退。具体 SQL、锁表时间和在线 DDL 能力取决于数据库版本，生产执行前必须在相近数据量环境验证。

## 8. 迁移与应用发布

常见发布顺序：

```text
备份或确认恢复点
  ↓
在测试环境执行相同迁移
  ↓
检查迁移耗时与锁影响
  ↓
生产执行向后兼容的结构扩展
  ↓
发布应用
  ↓
观察错误率、数据库负载与关键业务
  ↓
后续版本再清理旧结构
```

不要让每个 Web worker 启动时自动抢着执行迁移。迁移应作为部署流程中的单独、可观察步骤，只执行一次。

## 9. 团队协作与迁移分支

多人同时从同一版本创建迁移，合并后可能产生多个 head。处理前先查看：

```powershell
alembic heads
```

根据实际变更顺序重新基于最新 head 生成，或创建 merge revision。不要只改文件名或手工伪造 `down_revision` 来掩盖冲突；必须验证两个变更在真实数据库上的顺序和兼容性。

## 动手练习

1. 为 `users`、`articles` 生成第一次迁移并执行。
2. 增加 `users.role` 字段，审查生成脚本后升级。
3. 修改字段名，观察自动生成是否把它判断成删除和新增，然后手工改成安全重命名。
4. 执行 `alembic current`、`history` 和 `check`，解释各自用途。
5. 在一次性测试数据库中练习 `downgrade -1`，确认数据损失风险。

## 验收问题

1. 为什么自动生成后的迁移必须人工审查？
2. `target_metadata` 为什么必须包含所有模型？
3. 为什么生产应用进程不应自行并发执行迁移？
4. 为已有大表增加非空字段时，如何降低风险？
5. 什么是多个 Alembic head，应该如何处理？

## 官方参考

- [Alembic Tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
- [Alembic Autogenerate](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)
- [Alembic Cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html)
