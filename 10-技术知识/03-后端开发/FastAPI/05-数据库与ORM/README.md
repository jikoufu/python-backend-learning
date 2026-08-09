# 05 数据库与 ORM

本模块学习如何把 FastAPI 的内存数据替换成真正的关系型数据库。主线采用 SQLAlchemy 2.x ORM，同步 Session 用于理解基本模型，异步 Session 作为进阶内容。

> 适用范围：FastAPI、Pydantic v2、SQLAlchemy 2.x；核对日期：2026-08-09。

## 学习前提

开始本模块前，应当已经掌握：

- FastAPI 路径操作、请求模型与响应模型。
- `Depends` 依赖注入。
- Python 类、类型提示、上下文管理器和异常处理。
- SQL 的增删改查基础。

SQL、表设计、索引、事务隔离和 MySQL 排错的权威内容统一放在 [MySQL 专题](../../../04-数据库与中间件/MySQL/README.md)。本模块只讲这些知识如何接入 FastAPI，不重复维护完整的数据库教程。

## 推荐学习顺序

1. [MySQL 本地配置说明](./00-MySQL本地配置说明.md)：核对当前机器的 MySQL 环境；其中路径只适用于本机。
2. [SQLAlchemy 模型、引擎与 Session](./01-SQLAlchemy模型与会话.md)：建立 ORM、连接池和请求级 Session 的整体认识。
3. [CRUD、分页与关系加载](./02-CRUD分页与关系加载.md)：使用 SQLAlchemy 2.x 完成常见接口。
4. [事务、并发与异常处理](./03-事务并发与异常处理.md)：保证一组数据库操作要么全部成功，要么全部失败。
5. [Alembic 数据库迁移](./04-Alembic数据库迁移.md)：用版本化脚本维护表结构。
6. [异步数据库访问](./05-异步数据库访问.md)：理解 `AsyncSession` 的适用场景和并发边界。

## 核心对象关系

```text
FastAPI 接口
    ↓ Depends(get_db)
Session（一次请求一份工作单元）
    ↓
Engine（管理数据库方言与连接池）
    ↓
数据库驱动（PyMySQL / asyncmy 等）
    ↓
MySQL
```

需要区分三类模型：

```text
Pydantic 请求模型   校验客户端输入
SQLAlchemy ORM 模型 映射数据库表
Pydantic 响应模型   控制对外返回字段
```

不要为了省代码而把包含 `hashed_password` 等内部字段的 ORM 对象无约束地暴露给客户端。

## 本模块验收标准

完成后，应当能够：

- 使用 SQLAlchemy 2.x 声明 ORM 模型和表关系。
- 通过 `Depends` 为每次请求创建并关闭独立 Session。
- 完成查询、分页、新增、局部更新和删除。
- 正确使用 `flush`、`commit`、`refresh` 和 `rollback`。
- 把唯一键冲突等数据库异常转换成稳定的 HTTP 响应。
- 使用 Alembic 创建、审查、执行和回退迁移。
- 解释同步 Session 与 `AsyncSession` 的区别，不跨请求或并发任务共享 Session。

## 学习边界

这一阶段先做到“正确、可测试、可迁移”，不要过早追求复杂封装：

- 不需要一开始就实现通用 Repository 基类。
- 不要把每条 SQL 都改成异步；先理解同步版本再判断是否需要异步。
- 不用 `Base.metadata.create_all()` 代替正式迁移流程。
- 不在源码中提交真实数据库密码。

## 官方参考

- [SQLAlchemy 2.0 ORM Quick Start](https://docs.sqlalchemy.org/en/20/orm/quickstart.html)
- [SQLAlchemy Session Basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)
- [SQLAlchemy asyncio 扩展](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [Alembic 官方文档](https://alembic.sqlalchemy.org/en/latest/)
- [FastAPI 关系型数据库教程](https://fastapi.tiangolo.com/tutorial/sql-databases/)
