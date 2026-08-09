# MySQL 事务、并发、锁与 MVCC 详解

这份笔记面向后端初学者，重点讲清楚：

1. 事务为什么能让一组操作“要么都成功，要么都失败”。
2. 两个请求同时修改数据时可能发生什么。
3. MySQL InnoDB 如何用锁和 MVCC 在一致性与并发性能之间取得平衡。

全文主要使用两个案例：

- 银行转账：理解事务、ACID 和死锁。
- 商品库存与订单：理解并发更新、行锁、间隙锁和幻读。

> 本文讨论的事务和锁默认基于 MySQL 的 InnoDB 存储引擎。

## 建议学习方式

| 阶段 | 学习内容 | 完成标准 |
|------|----------|----------|
| 第 1 天 | 第 1～6 节：事务与 ACID | 能正确写出转账事务 |
| 第 2 天 | 第 7～12 节：隔离级别与并发问题 | 能用两个会话复现三种并发问题 |
| 第 3 天 | 第 13～16 节：InnoDB 与 MVCC | 能解释快照读和当前读 |
| 第 4 天 | 第 17～21 节：各种锁与死锁 | 能解释记录锁、间隙锁和 Next-Key Lock |
| 第 5 天 | 第 22～27 节：实战与练习 | 能安全实现扣库存和转账 |

涉及双会话的实验，需要同时打开两个 MySQL 客户端窗口，分别记为 Session A 和 Session B。

两个窗口都先执行：

```sql
SELECT                                                  -- 一次查看当前连接的实验环境
    CONNECTION_ID() AS connection_id,                 -- 确认两个窗口使用不同连接 ID
    @@transaction_isolation AS isolation_level,        -- 查看当前隔离级别
    @@autocommit AS autocommit_status;                 -- 查看是否自动提交
```

如果两个窗口显示相同 `connection_id`，它们不是两个独立会话，无法正确完成并发实验。每轮实验结束后都要执行 `COMMIT` 或 `ROLLBACK`，避免遗留锁和旧快照。

---

## 第一部分：事务基础

## 1. 为什么需要事务

假设张三给李四转账 100 元，需要执行两步：

```text
1. 张三余额减 100 元。
2. 李四余额加 100 元。
```

如果第一步成功后程序突然崩溃，第二步没有执行，钱就凭空少了。事务就像一个密封操作袋：

```text
两步都成功 → 打开袋子，正式生效
任何一步失败 → 丢掉整个袋子，恢复原状
```

数据库事务是一组不可随意拆开的操作。它们作为一个整体提交或回滚。

## 2. InnoDB 是什么

MySQL 支持不同存储引擎。存储引擎决定数据怎样保存、是否支持事务以及怎样加锁。

查看表使用的存储引擎：

```sql
SHOW TABLE STATUS                                     -- 查看当前数据库中各张表的信息
WHERE Name = 'accounts';                              -- 只查看 accounts 表
```

创建表时明确使用 InnoDB：

```sql
CREATE TABLE accounts (                                -- 创建账户表
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,       -- 账户主键
    owner_name VARCHAR(50) NOT NULL,                  -- 账户所有者姓名
    balance DECIMAL(12, 2) NOT NULL DEFAULT 0,        -- 账户余额，默认 0 元
    PRIMARY KEY (id)                                  -- 主键索引
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;          -- 使用支持事务的 InnoDB 引擎
```

InnoDB 的核心能力包括：

- 支持事务与崩溃恢复。
- 支持行级并发控制。
- 支持 MVCC 多版本并发控制。
- 支持外键约束。
- 使用 B+ 树索引组织数据。

如果表不支持事务，`ROLLBACK` 可能无法撤销修改。因此学习 MySQL 事务时，要先确认使用的是 InnoDB。

## 3. 准备实验数据

```sql
CREATE DATABASE IF NOT EXISTS mysql_tx_learning       -- 数据库不存在时才创建
    DEFAULT CHARACTER SET utf8mb4;                    -- 使用支持中文和 emoji 的字符集

USE mysql_tx_learning;                                -- 后续操作都在该数据库执行

DROP TABLE IF EXISTS accounts;                        -- 仅用于重置练习环境：删除旧账户表

CREATE TABLE accounts (                                -- 重新创建实验账户表
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,       -- 账户 ID，自动递增
    owner_name VARCHAR(50) NOT NULL,                  -- 账户所有者
    balance DECIMAL(12, 2) NOT NULL DEFAULT 0,        -- 精确保存余额
    PRIMARY KEY (id)                                  -- id 是主键
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;          -- 指定 InnoDB 引擎

INSERT INTO accounts (id, owner_name, balance)        -- 插入两个实验账户
VALUES                                                 -- 每组括号表示一个账户
    (1, '张三', 1000.00),                             -- 张三初始余额 1000 元
    (2, '李四', 1000.00);                             -- 李四初始余额 1000 元
```

> `DROP TABLE` 会删除数据，上述重置语句只能在自己的练习库中执行。

## 4. BEGIN、COMMIT、ROLLBACK

### 4.1 BEGIN：开始事务

MySQL 中常用下面两种写法开启事务：

```sql
BEGIN;                                                -- 开启一个事务，常见简写
```

```sql
START TRANSACTION;                                    -- 开启事务，含义更直观
```

二者在普通 SQL 场景中基本等价。后文主要使用 `START TRANSACTION`。

### 4.2 COMMIT：提交事务

```sql
START TRANSACTION;                                    -- 开启事务

UPDATE accounts                                       -- 修改账户表
SET balance = balance - 100                           -- 张三余额减 100
WHERE id = 1;                                         -- 只修改张三账户

UPDATE accounts                                       -- 再次修改账户表
SET balance = balance + 100                           -- 李四余额加 100
WHERE id = 2;                                         -- 只修改李四账户

COMMIT;                                               -- 两步确认无误，永久提交
```

`COMMIT` 像点击“确认付款”。提交后数据成为已提交版本；新的事务通常可以看到它，但已经建立旧 Read View 的 RR 事务仍可能继续读取旧快照。普通 `ROLLBACK` 不能再撤销这次提交。

### 4.3 ROLLBACK：回滚事务

```sql
START TRANSACTION;                                    -- 开启事务

UPDATE accounts                                       -- 修改账户表
SET balance = balance - 100                           -- 暂时扣除张三 100 元
WHERE id = 1;                                         -- 只修改张三账户

ROLLBACK;                                             -- 发现业务有误，撤销本事务的修改
```

`ROLLBACK` 像在点击“确认”前按取消。它只能撤销当前尚未提交的事务。

### 4.4 SAVEPOINT：部分回滚

事务中也可以设置保存点：

```sql
START TRANSACTION;                                    -- 开启事务

UPDATE accounts                                       -- 第一步操作
SET balance = balance - 100                           -- 张三余额减 100
WHERE id = 1;                                         -- 指定张三账户

SAVEPOINT after_debit;                                -- 记录一个名为 after_debit 的保存点

UPDATE accounts                                       -- 第二步操作
SET balance = balance + 100                           -- 李四余额加 100
WHERE id = 2;                                         -- 指定李四账户

ROLLBACK TO SAVEPOINT after_debit;                    -- 只撤销保存点之后的操作

ROLLBACK;                                             -- 最后撤销整个示例事务，恢复实验数据
```

保存点适合复杂事务的局部恢复，但不能代替清晰、短小的事务设计。

## 5. 自动提交 autocommit

MySQL 默认通常开启自动提交。也就是说，没有显式开启事务时，每一条成功的写 SQL 都像一个独立事务并自动提交。

```sql
SELECT @@autocommit;                                  -- 查看当前会话是否自动提交；1 表示开启
```

```sql
UPDATE accounts                                       -- 在 autocommit=1 时执行一条更新
SET balance = 900                                     -- 设置新余额
WHERE id = 1;                                         -- 语句成功后通常立即自动提交
```

不要在共享环境中随意执行 `SET autocommit = 0` 后忘记恢复。更推荐显式使用：

```sql
START TRANSACTION;                                    -- 明确事务从这里开始
-- 在这里执行同一个业务操作需要的 SQL
COMMIT;                                               -- 明确事务到这里结束
```

### DDL 的隐式提交

`CREATE TABLE`、`ALTER TABLE`、`DROP TABLE`、`TRUNCATE TABLE` 等许多 DDL 语句会造成隐式提交。不要以为把它们放进事务后就一定能用 `ROLLBACK` 撤销。

```sql
START TRANSACTION;                                    -- 开启事务
UPDATE accounts SET balance = 800 WHERE id = 1;       -- 尚未显式提交的更新
ALTER TABLE accounts ADD COLUMN note VARCHAR(100);    -- DDL 可能触发隐式提交
ROLLBACK;                                             -- 不能想当然地认为前面所有变化都会撤销
```

生产环境中的表结构变更要使用专门流程，不要与普通业务事务混在一起。

事务回滚后，自增主键出现空号也是正常现象；数据库不会为了保持 ID 连续而重新使用所有已分配号码。

## 6. ACID：事务的四个核心特性

ACID 不是四条 SQL，而是事务应该具备的四种性质。

| 特性 | 中文 | 转账类比 | InnoDB 的主要实现基础 |
|------|------|----------|------------------------|
| Atomicity | 原子性 | 扣款和收款要么都成功，要么都失败 | undo log 等机制 |
| Consistency | 一致性 | 转账前后总金额和业务规则保持正确 | 约束、事务、应用逻辑共同保证 |
| Isolation | 隔离性 | 两个柜员同时操作时不会随意互相干扰 | 锁、MVCC |
| Durability | 持久性 | 银行确认成功后，系统重启也不能丢失 | redo log、刷盘与恢复机制 |

### 6.1 原子性 Atomicity

事务中的操作被视为一个整体。中途失败时，InnoDB 可以利用 undo log 等信息撤销尚未提交的修改。

```text
成功：扣款 100 + 收款 100 → 一起提交
失败：扣款 100 + 收款失败 → 一起撤销
```

### 6.2 一致性 Consistency

一致性表示事务前后，数据仍满足业务规则和约束。例如：

- 订单号不能重复。
- 库存不能变成负数。
- 转账不能凭空创造或消灭金额。

数据库不会自动理解所有业务规则。比如“余额不能小于 0”仍需要约束、带条件的 SQL 或应用代码共同保证。

### 6.3 隔离性 Isolation

多个事务并发执行时，一个事务的中间状态不应被其他事务随意看到或破坏。不同隔离级别提供不同程度的隔离。

隔离越强，通常越接近“大家排队一个个办业务”，一致性更容易理解，但并发能力和等待成本也可能更高。

### 6.4 持久性 Durability

事务提交成功后，即使 MySQL 随后崩溃，InnoDB 也能利用 redo log 等机制恢复已经提交的数据。

可以把 redo log 想成仓库的操作流水：先把“要怎样修改”可靠记录下来，发生故障后可以根据流水重做。

---

## 第二部分：隔离级别与并发问题

## 7. 四种事务隔离级别

```sql
SELECT @@transaction_isolation;                       -- 查看当前会话的事务隔离级别
```

MySQL InnoDB 默认隔离级别通常是 `REPEATABLE-READ`。

四种标准隔离级别由弱到强：

| 隔离级别 | 脏读 | 不可重复读 | 幻读 | 简单理解 |
|----------|------|------------|------|----------|
| `READ UNCOMMITTED` | 可能 | 可能 | 可能 | 可以看到别人未提交的修改 |
| `READ COMMITTED` | 避免 | 可能 | 可能 | 每条语句读取当时已提交的数据 |
| `REPEATABLE READ` | 避免 | 避免 | InnoDB 会通过 MVCC 和锁重点处理 | 同一事务的快照读保持一致 |
| `SERIALIZABLE` | 避免 | 避免 | 避免 | 尽量像事务排队串行执行 |

为当前会话设置隔离级别：

```sql
SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED; -- 设置后续事务使用读已提交
```

也可以只为下一个事务设置：

```sql
SET TRANSACTION ISOLATION LEVEL REPEATABLE READ;       -- 设置下一个事务的隔离级别
START TRANSACTION;                                     -- 开启该事务
```

改变隔离级别可能影响并发行为，生产环境不要为了“试试看”随意修改全局配置。

`SERIALIZABLE` 也不代表整台数据库每次只能运行一个事务，更不代表所有操作都锁整张表；它会通过更强的读取和锁定规则减少并发现象，因此更容易产生等待。

## 8. 三种并发问题先用故事理解

| 问题 | 类比 | 核心现象 |
|------|------|----------|
| 脏读 | 看到了别人用铅笔写、还可能擦掉的草稿 | 读到其他事务未提交的数据 |
| 不可重复读 | 同一份账户档案前后读了两遍，余额变了 | 同一行数据两次读取结果不同 |
| 幻读 | 第一次数教室有 10 人，第二次数变成 11 人 | 相同范围查询得到的行集合变化 |

区分重点：

- 不可重复读关注“原来那一行的字段值变了”。
- 幻读关注“满足条件的行多了或少了”。

## 9. 脏读实验

脏读是读取了另一个事务尚未提交的数据。如果对方随后回滚，你读到的就是从未正式存在过的值。

先重置数据：

```sql
UPDATE accounts                                       -- 重置账户余额
SET balance = 1000                                    -- 设置为 1000 元
WHERE id = 1;                                         -- 只重置张三账户
```

### Session B：允许读取未提交数据

```sql
SET SESSION TRANSACTION ISOLATION LEVEL READ UNCOMMITTED; -- 设置最低隔离级别
START TRANSACTION;                                     -- 开启 B 事务

SELECT balance                                         -- 第一次查询张三余额
FROM accounts                                          -- 从账户表读取
WHERE id = 1;                                          -- 此时结果应为 1000
```

### Session A：修改但不提交

```sql
START TRANSACTION;                                     -- 开启 A 事务

UPDATE accounts                                        -- 修改张三账户
SET balance = 900                                      -- 把余额暂时改为 900
WHERE id = 1;                                          -- 只修改张三

-- 暂时不要执行 COMMIT 或 ROLLBACK
```

### Session B：再次读取

```sql
SELECT balance                                         -- 再次读取余额
FROM accounts                                          -- 从账户表读取
WHERE id = 1;                                          -- READ UNCOMMITTED 下可能读到未提交的 900
```

### Session A：撤销修改

```sql
ROLLBACK;                                              -- A 回滚，900 从未正式生效
```

Session B 刚才读到的 `900` 就是脏数据。最后清理 B：

```sql
ROLLBACK;                                              -- 结束 B 的实验事务
SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ; -- 恢复常用隔离级别
```

## 10. 不可重复读实验

在 `READ COMMITTED` 下，每条 `SELECT` 都能看到执行当时已经提交的最新数据。因此，同一事务内两次读取同一行可能不同。

先把张三余额重置为 `1000`。

### Session B：第一次读取

```sql
SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED; -- B 使用读已提交
START TRANSACTION;                                      -- 开启 B 事务

SELECT balance                                          -- 第一次读取余额
FROM accounts                                           -- 从账户表查询
WHERE id = 1;                                           -- 结果为 1000
```

### Session A：修改并提交

```sql
START TRANSACTION;                                      -- 开启 A 事务

UPDATE accounts                                         -- 修改张三账户
SET balance = 900                                       -- 把余额改为 900
WHERE id = 1;                                           -- 指定张三账户

COMMIT;                                                 -- 提交后，900 成为已提交数据
```

### Session B：第二次读取

```sql
SELECT balance                                          -- 在同一个 B 事务中再次读取
FROM accounts                                           -- 仍从账户表查询
WHERE id = 1;                                           -- READ COMMITTED 下结果变成 900

COMMIT;                                                 -- 结束 B 事务
```

B 第一次得到 `1000`，第二次得到 `900`，这就是不可重复读。两次都不是脏数据，因为它们在被读取时都已经提交。

## 11. 可重复读实验

`REPEATABLE READ` 的核心体验是：同一事务中的普通快照读，反复读取同一份一致性快照。

先把张三余额重置为 `1000`。

### Session B：建立快照

```sql
SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ; -- 设置可重复读
START TRANSACTION;                                      -- 开启 B 事务

SELECT balance                                          -- 第一次普通 SELECT 建立并读取一致性快照
FROM accounts                                           -- 从账户表查询
WHERE id = 1;                                           -- 结果为 1000
```

### Session A：修改并提交

```sql
START TRANSACTION;                                      -- 开启 A 事务

UPDATE accounts                                         -- 修改张三账户
SET balance = 900                                       -- 把余额改为 900
WHERE id = 1;                                           -- 指定张三账户

COMMIT;                                                 -- A 提交新版本
```

### Session B：仍读取旧快照

```sql
SELECT balance                                          -- B 再次执行普通快照读
FROM accounts                                           -- 从账户表查询
WHERE id = 1;                                           -- 通常仍得到快照中的 1000

SELECT balance                                          -- B 改为读取当前可加锁版本
FROM accounts                                           -- 仍从账户表查询
WHERE id = 1                                            -- 指定同一账户
FOR UPDATE;                                             -- 当前读通常看到 A 已提交的 900，并锁住记录

COMMIT;                                                 -- B 结束事务并释放自己的快照
```

B 并不是不知道数据库已出现新版本，而是普通 `SELECT` 根据自己的事务快照规则继续读取原来的可见版本；`FOR UPDATE` 为了安全修改，读取当前版本。B 提交后开启新事务，普通查询也能看到 `900`。

## 12. 幻读实验

幻读关注的是范围查询结果中“行的数量或集合发生变化”。

准备订单表：

```sql
DROP TABLE IF EXISTS tx_orders;                         -- 仅在练习库中重置实验表

CREATE TABLE tx_orders (                               -- 创建并发实验订单表
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,         -- 订单主键
    amount DECIMAL(10, 2) NOT NULL,                     -- 订单金额
    status TINYINT NOT NULL DEFAULT 1,                  -- 订单状态
    PRIMARY KEY (id),                                   -- 主键索引
    KEY idx_amount (amount)                             -- 给金额范围查询建立索引
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;            -- 使用 InnoDB

INSERT INTO tx_orders (amount, status)                  -- 插入初始订单
VALUES                                                 -- 每组括号表示一笔订单
    (80.00, 1),                                        -- 不满足 amount >= 100
    (120.00, 1),                                       -- 满足 amount >= 100
    (200.00, 1);                                       -- 满足 amount >= 100
```

### 在 READ COMMITTED 下观察行集合变化

Session B：

```sql
SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED; -- B 使用读已提交
START TRANSACTION;                                      -- 开启 B 事务

SELECT COUNT(*)                                         -- 统计金额不低于 100 的订单数
FROM tx_orders                                          -- 从实验订单表读取
WHERE amount >= 100;                                    -- 第一次结果为 2
```

Session A：

```sql
START TRANSACTION;                                      -- 开启 A 事务

INSERT INTO tx_orders (amount, status)                  -- A 插入一条符合 B 条件的新订单
VALUES (300.00, 1);                                     -- 新订单金额不低于 100

COMMIT;                                                 -- 提交新订单
```

Session B：

```sql
SELECT COUNT(*)                                         -- 使用相同条件再次统计
FROM tx_orders                                          -- 从实验订单表读取
WHERE amount >= 100;                                    -- READ COMMITTED 下结果可能变为 3

COMMIT;                                                 -- 结束 B 事务
```

第二次范围查询像多出了一行“幻影”，这就是幻读的直观表现。

### REPEATABLE READ 下为什么普通 SELECT 通常看不到幻影

如果 B 使用 `REPEATABLE READ`，两次普通 `SELECT` 会基于同一个 Read View 读取快照，因此 A 后来提交的新行对 B 的旧快照不可见，计数通常保持不变。

可以继续用两个会话验证：

Session B：

```sql
SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ; -- B 使用可重复读
START TRANSACTION;                                      -- 开启 B 事务

SELECT COUNT(*)                                         -- 第一次范围快照读，并记录结果 N
FROM tx_orders                                          -- 从实验订单表读取
WHERE amount >= 100;                                    -- 建立并使用事务级 Read View
```

Session A：

```sql
START TRANSACTION;                                      -- 开启 A 事务

INSERT INTO tx_orders (amount, status)                  -- A 插入符合 B 查询条件的新行
VALUES (450.00, 1);                                     -- 没有锁定读阻止时，插入可以成功

COMMIT;                                                 -- 提交后，该行成为新的已提交版本
```

Session B：

```sql
SELECT COUNT(*)                                         -- 使用相同条件再次快照读
FROM tx_orders                                          -- 从实验订单表读取
WHERE amount >= 100;                                    -- 结果通常仍为 N，看不到快照后的 450 元订单

COMMIT;                                                 -- 结束 B 事务并释放旧 Read View
```

这里 A 的插入并没有被阻止，只是 B 的旧快照看不到新行。后文的 `FOR UPDATE` 范围实验则会真正阻止范围内插入，这是 MVCC 与范围锁的区别。

但必须注意：

- 普通 `SELECT` 通常是快照读。
- `SELECT ... FOR UPDATE`、`UPDATE`、`DELETE` 属于当前读，要读取当前可加锁的版本。
- InnoDB 对当前读和写入还会使用 Next-Key Lock 等锁机制防止范围内插入。

所以不能只背一句“MySQL 可重复读绝对没有幻读”，而要说明是 MVCC 快照与范围锁共同处理这个问题。

---

## 第三部分：InnoDB 与 MVCC

## 13. MVCC 是什么

MVCC 全称 Multi-Version Concurrency Control，即多版本并发控制。

可以把一行数据想成在线文档的版本历史：

```text
当前版本：balance = 900，事务 200 修改
    ↓ 通过 undo 信息找到旧版本
旧版本：balance = 1000，事务 100 修改
    ↓
更旧版本：balance = 1200
```

不同事务不一定读取同一个版本。它们会根据自己的 Read View 判断哪个版本可见。

MVCC 的主要价值是：

- 读操作不必总是阻塞写操作。
- 写操作不必总是阻塞普通快照读。
- 在并发环境中提供一致性读取。

MVCC 不是“完全没有锁”。写写冲突、当前读、唯一性检查等场景仍需要锁。

## 14. MVCC 的三个基本组成

### 14.1 隐藏信息

InnoDB 会在记录中维护一些内部信息，初学重点理解两个：

- 最近修改这行数据的事务 ID。
- 指向旧版本 undo 记录的回滚指针。

这些信息通常不是业务表中手动定义的字段。

### 14.2 undo log 与版本链

更新一行数据时，InnoDB 会保留用于恢复旧值的信息。多个旧版本通过指针形成版本链。

undo log 有两个重要用途：

- 事务回滚时撤销尚未提交的修改。
- MVCC 快照读需要旧版本时，沿版本链找到可见数据。

没有事务再需要某些旧版本后，InnoDB 才能逐步清理它们。长期不提交的事务可能阻碍旧版本清理，造成 undo 历史堆积。

### 14.3 Read View

Read View 可以类比为事务拍下的一张“可见性合照”：它记录拍照时哪些事务还在进行，据此判断某个版本是否应该被看见。

简化理解：

- 自己已经做出的修改，自己通常能看到。
- 拍快照前已经提交的版本，通常可见。
- 拍快照时尚未提交的其他事务版本，通常不可见。
- 快照之后才开始的事务版本，不属于这张旧照片。

不需要一开始就背 Read View 的全部 ID 算法，先理解它负责“选择版本”。

## 15. READ COMMITTED 与 REPEATABLE READ 的 MVCC 差别

关键区别可以类比为拍照频率：

```text
READ COMMITTED：每次普通 SELECT 前重新拍一张照片。
REPEATABLE READ：事务中的普通快照读通常复用同一张照片。
```

因此：

- `READ COMMITTED` 每条语句能看到当时已经提交的较新数据，可能不可重复读。
- `REPEATABLE READ` 的多次快照读保持同一视图，因此结果更稳定。

在 InnoDB 的 `REPEATABLE READ` 中，一般是第一次一致性读建立 Read View。也可以用下面的方式在开启事务时请求一致性快照：

```sql
START TRANSACTION WITH CONSISTENT SNAPSHOT;            -- 开启事务并请求建立一致性快照
```

## 16. 快照读与当前读

这是理解 MySQL 可重复读的关键。

### 16.1 快照读

普通 `SELECT` 在常见情况下属于快照读：

```sql
SELECT balance                                         -- 读取符合 Read View 的可见版本
FROM accounts                                          -- 从账户表查询
WHERE id = 1;                                          -- 普通 SELECT 通常不主动加行锁
```

它像查看事务开始后保存的一张照片，因此可以读到旧版本。

### 16.2 当前读

下面这些操作需要读取当前可用版本，并与锁配合：

- `SELECT ... FOR UPDATE`
- `SELECT ... FOR SHARE`
- `UPDATE`
- `DELETE`
- `INSERT` 进行约束检查时的相关读取

```sql
SELECT balance                                         -- 读取当前版本的余额
FROM accounts                                          -- 从账户表查询
WHERE id = 1                                           -- 精确定位账户
FOR UPDATE;                                            -- 对目标记录加排他性质的锁
```

在 `REPEATABLE READ` 事务里可能出现：普通 `SELECT` 仍看到旧快照，而 `SELECT ... FOR UPDATE` 看到较新的已提交版本。这不是数据库自相矛盾，而是两种读取方式不同。

无论使用哪种 Read View，当前事务自己已经完成的修改通常对自己可见。

> 不要把普通查询随意改成 `FOR UPDATE`。它会引入锁等待，只应在确实需要“读取后马上修改并防止别人抢先修改”时使用。

---

## 第四部分：锁

锁可以从两个不同维度理解，不要把它们混成一组“锁类型”：

- 锁模式：共享锁（S）与排他锁（X），描述多个事务之间是否兼容。
- 锁定范围：记录、索引区间乃至整张表，描述影响的数据范围。

InnoDB 日常 DML 的重点是索引记录和索引范围锁；MySQL 也存在表级锁及元数据锁等机制。过滤条件缺少索引时，InnoDB 往往是扫描并锁住大量记录或范围，实际阻塞面可能接近整表，但不能简单断言为“行锁升级成了表锁”。

## 17. 为什么有 MVCC 还需要锁

MVCC 很擅长处理“读与写同时发生”，但不能自动解决两个事务同时写同一行的问题。

例如两个请求同时购买最后一件商品：

```text
请求 A 读取库存：1
请求 B 读取库存：1
请求 A 扣减库存：0
请求 B 也扣减库存：0
```

两个请求都认为自己购买成功，实际上只有一件商品。写写冲突需要锁、原子条件更新或乐观锁等方式协调。

## 18. 共享锁与排他锁

### 18.1 共享锁 S Lock

共享锁可以理解为“多人可以同时阅读，但暂时不允许别人改写”。

```sql
START TRANSACTION;                                     -- 开启事务，确保锁保持到事务结束

SELECT balance                                         -- 读取余额
FROM accounts                                          -- 从账户表查询
WHERE id = 1                                           -- 指定账户
FOR SHARE;                                             -- 获取共享锁

COMMIT;                                                -- 提交事务并释放锁
```

### 18.2 排他锁 X Lock

排他锁像“我正在编辑这份档案，其他人不能同时修改”。

```sql
START TRANSACTION;                                     -- 开启事务

SELECT balance                                         -- 读取当前余额
FROM accounts                                          -- 从账户表查询
WHERE id = 1                                           -- 指定账户
FOR UPDATE;                                            -- 获取用于更新的排他性质锁

UPDATE accounts                                        -- 在持锁状态下修改账户
SET balance = balance - 100                            -- 余额减 100
WHERE id = 1;                                          -- 修改同一账户

COMMIT;                                                -- 提交后释放锁
```

`UPDATE` 和 `DELETE` 本身也会给相关记录加排他锁，不是只有 `FOR UPDATE` 才会加锁。

## 19. 行锁其实建立在索引记录上

日常所说的“InnoDB 行锁”，更准确地说是对索引记录或索引范围加锁。

使用主键精确查询：

```sql
UPDATE accounts                                        -- 修改账户表
SET balance = balance - 100                            -- 扣减余额
WHERE id = 1;                                          -- 主键可精确定位一条记录
```

通常只需锁定很小范围。

如果过滤条件没有合适索引：

```sql
UPDATE accounts                                        -- 修改账户表
SET balance = balance - 100                            -- 扣减余额
WHERE owner_name = '张三';                             -- owner_name 没索引时可能扫描并锁定很多记录或范围
```

这不一定真的变成一个“表锁”，但扫描和锁定范围可能很大，实际效果像很多人都被堵住。

结论：锁定查询和更新语句也需要合适索引。索引不仅影响速度，还影响加锁范围。

## 20. 记录锁、间隙锁和 Next-Key Lock

### 20.1 记录锁 Record Lock

记录锁锁住一个真实存在的索引记录：

```text
索引值：10  20  30
              ↑
           锁住 20
```

使用完整唯一索引条件做等值查询，并准确命中已有记录时，通常主要锁定对应记录。如果只使用联合唯一索引的一部分、查询不存在的键、使用非唯一索引或范围条件，锁定范围可能包含间隙。

### 20.2 间隙锁 Gap Lock

间隙锁锁住的是两个索引值之间的空白区间，而不是某条已有记录：

```text
索引值：10      20      30
              (20, 30)
                 ↑
          阻止向这个间隙插入新值
```

它主要用于防止另一个事务在查询范围内插入新行，从而帮助解决当前读场景的幻读问题。

间隙锁本身针对空隙，主要限制插入，不等同于锁住空隙两侧的已有记录；已有记录是否能修改还要看对应的记录锁。

### 20.3 Next-Key Lock

Next-Key Lock 可以先理解为：

```text
记录锁 + 它前面的间隙锁
即一个类似 (前一个索引值, 当前索引值] 的范围
```

它锁住一个范围以及边界记录。InnoDB 在 `REPEATABLE READ` 的范围当前读中经常使用这种锁。

> 实际边界与开闭区间会受到索引、查询条件、唯一性和数据分布影响。初学阶段先理解“锁住记录和范围，防止范围内出现新行”，排查时再观察实际锁信息。

## 21. 间隙锁双会话实验

`tx_orders.amount` 已有普通索引 `idx_amount`。

### Session B：锁定金额范围

```sql
SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ; -- 使用可重复读
START TRANSACTION;                                      -- 开启 B 事务

SELECT id, amount                                       -- 当前读取金额在范围内的订单
FROM tx_orders                                          -- 从实验订单表查询
WHERE amount BETWEEN 100 AND 200                        -- 查询 100～200 的索引范围
FOR UPDATE;                                             -- 锁住相关记录和范围
```

### Session A：尝试向范围中插入

```sql
START TRANSACTION;                                      -- 开启 A 事务

INSERT INTO tx_orders (amount, status)                  -- 尝试插入一条新订单
VALUES (150.00, 1);                                     -- 150 位于 B 锁定的金额范围
```

Session A 通常会等待，因为 B 的范围锁在阻止新的“幻影”行进入。

### Session B：结束事务

```sql
COMMIT;                                                 -- B 提交并释放记录锁、间隙锁
```

B 释放锁后，A 才能继续完成插入。如果等待超过锁等待超时时间，A 也可能报超时错误。

如果 A 的插入在 B 提交后成功继续，回到 Session A 执行：

```sql
COMMIT;                                                 -- 提交 A 的插入并结束实验
```

### 间隙锁的重要边界

- 常见于 InnoDB 的 `REPEATABLE READ` 范围当前读和写入。
- `READ COMMITTED` 通常减少了用于普通搜索的间隙锁，但外键检查、重复键检查等仍可能用锁。
- 普通快照 `SELECT` 通常依赖 MVCC，不靠这种方式锁住范围。

## 22. 死锁

死锁像两个人各拿着一把钥匙，同时等待对方手里的另一把：

```text
事务 A 已锁账户 1，等待账户 2。
事务 B 已锁账户 2，等待账户 1。
两边都不释放，形成循环等待。
```

### 双会话复现死锁

Session A：

```sql
START TRANSACTION;                                     -- 开启 A 事务

UPDATE accounts                                        -- A 先修改账户 1
SET balance = balance - 10                             -- 余额减 10
WHERE id = 1;                                          -- A 持有账户 1 的锁
```

Session B：

```sql
START TRANSACTION;                                     -- 开启 B 事务

UPDATE accounts                                        -- B 先修改账户 2
SET balance = balance - 20                             -- 余额减 20
WHERE id = 2;                                          -- B 持有账户 2 的锁
```

Session A：

```sql
UPDATE accounts                                        -- A 接着想修改账户 2
SET balance = balance + 10                             -- 余额加 10
WHERE id = 2;                                          -- 账户 2 被 B 锁住，A 开始等待
```

Session B：

```sql
UPDATE accounts                                        -- B 又想修改账户 1
SET balance = balance + 20                             -- 余额加 20
WHERE id = 1;                                          -- 账户 1 被 A 锁住，形成循环等待
```

InnoDB 会检测死锁，并主动回滚其中一个事务，让另一个事务继续。被选中的事务通常收到：

```text
ERROR 1213 (40001): Deadlock found when trying to get lock
```

实验结束后，在仍存活的事务中执行 `COMMIT` 或 `ROLLBACK`，不要把锁一直留着。

### 怎样减少死锁

1. 所有业务按照一致顺序访问资源，例如总是先锁较小的账户 ID。
2. 缩短事务，不在事务中等待用户输入或调用慢速外部接口。
3. 为查询条件创建合适索引，缩小扫描和加锁范围。
4. 一次事务不要修改过多数据，大批量任务可合理分批。
5. 应用捕获死锁错误后，进行有限次数、带随机退避的整事务重试。

按照固定顺序锁账户：

```sql
SELECT id, balance                                     -- 查询并锁定两个账户
FROM accounts                                          -- 从账户表读取
WHERE id IN (1, 2)                                     -- 指定参与转账的账户
ORDER BY id                                            -- 所有事务统一按 ID 从小到大加锁
FOR UPDATE;                                            -- 获取当前记录的锁
```

## 23. 死锁与锁等待超时不是一回事

```text
死锁：形成循环等待，谁都无法自然继续。
锁等待：A 等 B，但 B 最终提交后，A 可以继续。
```

常见错误：

- `1213`：检测到死锁，某个事务被回滚。
- `1205`：等待锁超过时间限制，默认不能假定整个事务已经回滚。

发生普通 SQL 错误时，也不能统一假设“整个事务自动回滚”。应用捕获异常后应显式执行 `ROLLBACK`，再根据错误类型决定是否重试。

查看最近一次 InnoDB 死锁信息：

```sql
SHOW ENGINE INNODB STATUS;                             -- 在输出的 LATEST DETECTED DEADLOCK 中查最近死锁
```

查看当前连接：

```sql
SHOW PROCESSLIST;                                      -- 查看哪些会话正在运行或等待
```

MySQL 8 还可以从 Performance Schema 查看当前数据锁和等待关系：

```sql
SELECT *                                               -- 查看当前数据锁
FROM performance_schema.data_locks;                    -- 每行描述一个持有或等待的锁

SELECT *                                               -- 查看锁等待关系
FROM performance_schema.data_lock_waits;               -- 关联谁正在等待谁
```

排查时重点确认：

- 哪两个事务分别执行了什么 SQL？
- 各自持有什么锁、又在等待什么锁？
- SQL 是否使用合适索引？
- 两条业务路径的加锁顺序是否相反？
- 事务中是否夹杂慢接口、休眠或大量计算？

---

## 第五部分：后端实战

## 24. 安全扣减库存

准备商品表：

```sql
CREATE TABLE inventory_products (                      -- 创建库存实验商品表
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,        -- 商品主键
    name VARCHAR(100) NOT NULL,                        -- 商品名称
    stock INT UNSIGNED NOT NULL DEFAULT 0,             -- 非负库存
    version INT UNSIGNED NOT NULL DEFAULT 0,           -- 乐观锁版本号
    PRIMARY KEY (id)                                   -- 主键索引
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;           -- 使用 InnoDB

INSERT INTO inventory_products (id, name, stock)       -- 插入实验商品
VALUES (1, '机械键盘', 1);                             -- 初始库存只有 1
```

### 24.1 错误的“先查再改”

```text
A 查询 stock=1
B 查询 stock=1
A 在应用中计算 1-1，然后写入 0
B 也在应用中计算 1-1，然后写入 0
A、B 都返回购买成功，但实际库存只有 1
```

普通 `SELECT` 与后续 `UPDATE` 之间存在并发窗口。

这种结果常被称为丢失更新或超卖：后一次写入覆盖了并发事实，两个请求都误以为业务成功。

### 24.2 原子条件更新

```sql
UPDATE inventory_products                              -- 直接修改商品表
SET stock = stock - 1                                  -- 在数据库内原子扣减 1
WHERE id = 1                                           -- 指定商品
  AND stock > 0;                                       -- 只有库存充足时才更新

SELECT ROW_COUNT();                                    -- 返回 1 表示扣减成功，0 表示库存不足
```

这条语句把“检查库存”和“扣减库存”合在一次原子更新中。高并发下通常比无锁的先查再改安全。

### 24.3 悲观锁方式

```sql
START TRANSACTION;                                     -- 开启事务

SELECT stock                                           -- 读取当前库存
FROM inventory_products                                -- 从商品表查询
WHERE id = 1                                           -- 指定商品
FOR UPDATE;                                            -- 锁住商品，其他修改者需要等待

-- 应用检查 stock 是否大于 0；库存不足则 ROLLBACK

UPDATE inventory_products                              -- 库存充足时执行扣减
SET stock = stock - 1                                  -- 库存减 1
WHERE id = 1;                                          -- 修改已锁定的商品

COMMIT;                                                -- 提交事务并释放锁
```

悲观锁适合冲突概率较高、必须读取复杂状态再决定如何修改的场景。代价是其他事务可能等待。

### 24.4 乐观锁方式

应用先读取：

```sql
SELECT stock, version                                  -- 读取库存和当前版本号
FROM inventory_products                                -- 从商品表查询
WHERE id = 1;                                          -- 假设读到 stock=1、version=0
```

更新时检查版本没有变化：

```sql
UPDATE inventory_products                              -- 尝试更新商品
SET stock = 0,                                         -- 写入应用计算后的新库存
    version = version + 1                              -- 成功后版本号加 1
WHERE id = 1                                           -- 指定商品
  AND version = 0;                                     -- 只有版本仍是读取时的 0 才成功

SELECT ROW_COUNT();                                    -- 0 表示别人已修改，需要重新读取或放弃
```

乐观锁不会在读取阶段长期持锁，适合冲突概率较低的场景。版本冲突后，应用必须有明确的重试或失败策略。

## 25. 更可靠的转账事务

只写两个 `UPDATE` 还不够，还要检查余额、影响行数和加锁顺序。

```sql
START TRANSACTION;                                     -- 开启转账事务

SELECT id, balance                                     -- 读取并锁定双方账户
FROM accounts                                          -- 从账户表查询
WHERE id IN (1, 2)                                     -- 账户 1 转给账户 2
ORDER BY id                                            -- 始终按相同顺序加锁，减少死锁
FOR UPDATE;                                            -- 获取当前记录的排他性质锁

UPDATE accounts                                        -- 扣减转出账户
SET balance = balance - 100                            -- 扣款 100 元
WHERE id = 1                                           -- 指定转出账户
  AND balance >= 100;                                  -- 余额充足才允许扣款

SELECT ROW_COUNT();                                    -- 应用必须确认结果为 1，否则回滚

UPDATE accounts                                        -- 增加转入账户余额
SET balance = balance + 100                            -- 收款 100 元
WHERE id = 2;                                          -- 指定转入账户

SELECT ROW_COUNT();                                    -- 应用必须确认转入账户确实存在

COMMIT;                                                -- 两步和校验都成功后才提交
```

真实后端代码应在同一个数据库连接中执行整个事务：

```text
获取一个连接
→ 开启事务
→ 执行所有 SQL 并检查结果
→ 全部成功则 COMMIT
→ 任何异常则 ROLLBACK
→ 最后归还连接
```

如果第一步扣款影响行数为 `0`，应用应立即 `ROLLBACK`，不能继续给收款账户加钱。

## 26. 后端事务最佳实践

### 26.1 事务要短

不要这样做：

```text
开启事务
→ 修改数据库
→ 调用可能耗时 10 秒的第三方支付接口
→ 发送邮件
→ 提交事务
```

事务持续越久，锁持有越久，undo 旧版本保留也可能越久。第三方调用通常应放在数据库事务之外，并通过状态机、消息队列、幂等和补偿机制处理一致性。

事务可能因死锁而整体重试，因此发送消息、调用支付等外部副作用必须具备幂等设计，避免重试时重复扣款或重复通知。

### 26.2 一次业务事务必须使用同一个连接

事务状态属于数据库连接。如果扣款用连接 A，收款却用连接 B，它们不会自动成为同一个事务。

使用连接池时要保证：

- 事务内的 SQL 使用同一个连接或同一个 ORM Session。
- 异常时执行 `ROLLBACK`。
- 归还连接前清理未完成事务。
- 不把修改过的隔离级别意外带给下一个请求。

### 26.3 不要盲目提高隔离级别

`SERIALIZABLE` 不是免费的“安全开关”。它会加强并发限制和锁等待。应该根据业务一致性要求选择隔离级别，并使用正确 SQL、约束和锁策略。

### 26.4 死锁重试要重试整个事务

InnoDB 选择牺牲者后，该事务中的修改会回滚。应用不能只重试最后失败的那条 SQL，而应重新执行整个业务事务。

推荐有限次数重试并加入随机退避：

```text
第 1 次死锁 → 等待一个较短的随机时间 → 重试整个事务
第 2 次死锁 → 稍微延长等待 → 再重试
超过上限 → 返回明确错误并记录日志
```

### 26.5 重要写操作要检查影响行数

```sql
UPDATE accounts                                        -- 条件更新账户
SET balance = balance - 100                            -- 扣款 100 元
WHERE id = 1                                           -- 指定账户
  AND balance >= 100;                                  -- 余额充足才更新

SELECT ROW_COUNT();                                    -- 不能只看 SQL 没报错，还要确认真的更新了 1 行
```

SQL 成功执行但影响 `0` 行，通常代表业务条件不满足，并不等于业务成功。

## 27. 常见误区

### 误区 1：开启事务后，程序异常就会自动正确回滚

连接断开通常会回滚未提交事务，但应用不能依赖意外断开。异常处理必须明确调用 `ROLLBACK`。

### 误区 2：COMMIT 后还可以 ROLLBACK

普通事务一旦成功提交，就不能靠同一事务的 `ROLLBACK` 撤销。需要新的补偿操作或从备份恢复。

### 误区 3：可重复读就是永远只能看到旧数据

普通快照读和当前读规则不同。`SELECT ... FOR UPDATE`、`UPDATE`、`DELETE` 需要读取当前版本并加锁。

### 误区 4：有 MVCC 就不需要锁

MVCC 主要提高读写并发；写写冲突、范围当前读和约束检查仍需要锁。

### 误区 5：行锁一定只锁一行

InnoDB 的锁依赖索引。没有合适索引或执行范围查询时，可能锁定许多记录和间隙。

### 误区 6：死锁说明数据库坏了

死锁是并发系统中可能出现的正常现象。要减少发生概率，同时让应用能够正确重试。

### 误区 7：ACID 会自动保证所有业务正确

ACID 不知道“订单最多退款一次”“余额不能为负”等具体业务含义。仍需唯一约束、条件更新、状态机和应用校验。

## 28. 必做练习

1. 写一个事务，把张三的 50 元转给李四，最后分别测试 `COMMIT` 和 `ROLLBACK`。
2. 打开两个会话，在 `READ UNCOMMITTED` 下复现脏读。
3. 在 `READ COMMITTED` 下复现不可重复读。
4. 在 `REPEATABLE READ` 下验证两次普通 `SELECT` 的结果保持一致。
5. 解释为什么同一个 RR 事务中，普通 `SELECT` 与 `SELECT ... FOR UPDATE` 可能看到不同版本。
6. 使用 `tx_orders` 表复现 READ COMMITTED 下的幻读。
7. 用 `SELECT ... FOR UPDATE` 锁定金额范围，再从另一会话插入范围内数据，观察等待。
8. 按本文步骤制造一次死锁，并用 `SHOW ENGINE INNODB STATUS` 查看信息。
9. 使用原子条件更新实现“库存大于 0 才扣减”。
10. 分别用悲观锁和乐观锁实现库存扣减，并说明各自适合的场景。

## 29. 学完后的自检标准

你应该能不看笔记回答：

- 事务解决了什么问题？
- `BEGIN`、`COMMIT`、`ROLLBACK` 分别做什么？
- ACID 四个字母分别代表什么，InnoDB 大致靠什么实现？
- 脏读、不可重复读和幻读分别关注什么？
- 四种隔离级别有什么差异？
- 为什么 InnoDB 的可重复读能让普通快照读保持一致？
- undo log、版本链和 Read View 分别起什么作用？
- 快照读和当前读有什么区别？
- 记录锁、间隙锁和 Next-Key Lock 分别锁什么？
- 为什么没有合适索引可能扩大加锁范围？
- 死锁和锁等待超时有什么区别？
- 后端应用遇到死锁后为什么要重试整个事务？
- 怎样安全实现扣库存和转账？

最终掌握标准：你能够用两个 MySQL 会话亲手制造并解释并发现象，而不是只会背隔离级别表格。
