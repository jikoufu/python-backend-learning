# MySQL SQL 基础必学

这份笔记只学习 SQL 基础。目标是能够独立完成单表 CRUD、统计查询和常见多表查询。

## SQL 语句按用途怎样分类

先知道一条 SQL 在解决哪类问题，再学习具体语法：

| 常用分类 | 作用 | 典型语句 |
|----------|------|----------|
| DDL（数据定义语言） | 定义或修改数据库对象的结构 | `CREATE`、`ALTER`、`DROP` |
| DML（数据操作语言） | 新增、修改或删除数据 | `INSERT`、`UPDATE`、`DELETE` |
| DQL（数据查询语言） | 查询数据 | `SELECT` |
| DCL（数据控制语言） | 管理用户和权限 | `GRANT`、`REVOKE` |
| TCL（事务控制语言） | 控制事务边界 | `COMMIT`、`ROLLBACK` |

不同资料对分类边界的表述可能略有差异，例如有些资料会把 `SELECT` 也归入广义 DML。学习时不必死记缩写，重点是分清“改结构、改数据、查数据、管权限、管事务”这五类职责。本章主要练习 DDL、DML 和查询；事务控制在 [07-事务并发锁与MVCC详解.md](07-事务并发锁与MVCC详解.md) 中展开。

## 1. 数据库、表、字段和数据类型

可以先这样理解：

- 数据库：存放多张表的逻辑容器。
- 表：保存同一类数据，例如用户表、订单表。
- 行：一条完整的数据，例如一个用户。
- 字段（列）：数据的某个属性，例如用户名、年龄。
- 数据类型：规定字段可以保存什么数据。

常用数据类型：

| 类型 | 用途 | 示例 |
|------|------|------|
| `INT` | 普通整数 | 年龄、数量、状态 |
| `BIGINT` | 大整数 | 主键 ID |
| `VARCHAR(n)` | 变长字符串 | 用户名、手机号 |
| `TEXT` | 较长文本 | 文章正文、备注 |
| `DECIMAL(10,2)` | 精确小数 | 金额 |
| `DATE` | 日期 | `2026-08-05` |
| `DATETIME` | 日期和时间 | 创建时间 |

> 金额优先使用 `DECIMAL`，不要使用会产生精度误差的 `FLOAT`。

## 2. 准备练习数据库

```sql
CREATE DATABASE mysql_learning             -- CREATE DATABASE：创建名为 mysql_learning 的数据库
    DEFAULT CHARACTER SET utf8mb4;         -- 指定默认字符集为 utf8mb4，可保存中文和 emoji

USE mysql_learning;                        -- 选择该数据库，后续操作默认在这个库中执行
```

## 3. CREATE、ALTER、DROP

### 3.1 CREATE：创建表

```sql
CREATE TABLE users (                                    -- 创建 users 用户表
    id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,      -- 用户 ID：大整数、非负、主键、自动递增
    username VARCHAR(50) NOT NULL,                      -- 用户名：最多 50 个字符，不能为空
    age INT,                                            -- 年龄：整数，未写 NOT NULL，所以允许为空
    city VARCHAR(50),                                   -- 城市：最多 50 个字符，允许为空
    score DECIMAL(5, 2) DEFAULT 0,                      -- 分数：共 5 位、2 位小数，默认值为 0
    status TINYINT NOT NULL DEFAULT 1,                  -- 状态：小整数，不能为空，默认值为 1
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, -- 创建时间：默认使用当前时间
    UNIQUE KEY uk_username (username)                   -- 唯一索引：保证 username 不重复
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;            -- 使用 InnoDB 引擎和 utf8mb4 字符集
```

### 3.2 ALTER：修改表结构

```sql
ALTER TABLE users                         -- 修改 users 表的结构
ADD COLUMN email VARCHAR(100);            -- 新增 email 字段，最多保存 100 个字符

ALTER TABLE users                         -- 修改 users 表的结构
MODIFY COLUMN email VARCHAR(150);         -- 把 email 字段的最大长度改为 150

ALTER TABLE users                         -- 修改 users 表的结构
RENAME COLUMN email TO user_email;        -- 把 email 字段重命名为 user_email

ALTER TABLE users                         -- 修改 users 表的结构
DROP COLUMN user_email;                   -- 删除 user_email 字段及其已有数据
```

### 3.3 DROP：删除数据库对象

```sql
DROP TABLE users;                         -- 删除 users 表，包括表结构和表中数据
DROP DATABASE mysql_learning;             -- 删除整个 mysql_learning 数据库
```

> `DROP` 会删除结构和数据，练习时也要先确认对象名称。

## 4. INSERT、UPDATE、DELETE

### 4.1 INSERT：新增数据

```sql
INSERT INTO users (username, age, city, score)   -- 指定向 users 表的这 4 个字段插入数据
VALUES ('张三', 20, '北京', 86.50);              -- 值与上面的字段按顺序一一对应

INSERT INTO users (username, age, city, score)   -- 一次向 users 表插入多行数据
VALUES                                          -- VALUES 后每组括号代表一行
    ('李四', 25, '上海', 92.00),                 -- 第 1 行数据，末尾用逗号连接下一行
    ('王五', 22, '北京', 78.50),                 -- 第 2 行数据
    ('赵六', 28, '深圳', 92.00),                 -- 第 3 行数据
    ('小明', 18, NULL, 60.00);                   -- 第 4 行；NULL 表示 city 没有值
```

### 4.2 UPDATE：修改数据

```sql
UPDATE users                            -- 修改 users 表
SET score = 90.00,                     -- 把 score 设置为 90.00
    city = '杭州'                       -- 把 city 设置为“杭州”；多个字段用逗号分隔
WHERE username = '张三';               -- 只修改 username 为“张三”的行
```

### 4.3 DELETE：删除数据

```sql
DELETE FROM users                       -- 从 users 表中删除数据
WHERE username = '小明';               -- 只删除 username 为“小明”的行
```

> 执行 `UPDATE` 或 `DELETE` 前，先用相同的 `WHERE` 条件执行一次 `SELECT`，防止误改或误删全表。

## 5. SELECT 基础查询

### 5.1 查询指定字段

```sql
SELECT id, username, age                -- 指定结果中需要返回的字段
FROM users;                             -- 从 users 表中查询
```

开发中尽量写出需要的字段，不要长期依赖 `SELECT *`。

### 5.2 条件筛选 WHERE

```sql
SELECT *                                -- * 表示返回所有字段
FROM users                              -- 从 users 表查询
WHERE age >= 20;                        -- 只保留年龄大于等于 20 的行

SELECT * FROM users                     -- 查询 users 表的所有字段
WHERE age >= 20                         -- 条件 1：年龄大于等于 20
  AND city = '北京';                    -- AND：还必须满足条件 2，城市是北京

SELECT * FROM users                     -- 查询 users 表的所有字段
WHERE city = '北京'                     -- 条件 1：城市是北京
   OR city = '上海';                    -- OR：也可以满足条件 2，城市是上海

SELECT * FROM users                     -- 查询 users 表的所有字段
WHERE city IN ('北京', '上海');         -- city 是括号中任意一个值即可

SELECT * FROM users                     -- 查询 users 表的所有字段
WHERE age BETWEEN 20 AND 25;            -- 年龄在 20～25 之间，包含 20 和 25

SELECT * FROM users                     -- 查询 users 表的所有字段
WHERE username LIKE '张%';              -- 用户名以“张”开头；% 表示任意长度字符

SELECT * FROM users                     -- 查询 users 表的所有字段
WHERE city IS NULL;                     -- 只要 city 没有值的行；不能写 city = NULL

SELECT * FROM users                     -- 查询 users 表的所有字段
WHERE city IS NOT NULL;                 -- 只要 city 有值的行
```

### 5.3 排序 ORDER BY

```sql
SELECT id, username, score              -- 返回用户 ID、用户名和分数
FROM users                              -- 从 users 表查询
ORDER BY score DESC,                    -- 先按分数降序排列：高分在前
         id ASC;                        -- 分数相同时，再按 ID 升序排列
```

- `ASC`：升序，默认值。
- `DESC`：降序。
- 多个排序字段用逗号分隔，前面的字段优先。

### 5.4 分页 LIMIT

```sql
SELECT * FROM users                     -- 查询 users 表的所有字段
ORDER BY id                             -- 分页前先按 ID 排序，保证每次顺序稳定
LIMIT 2 OFFSET 0;                       -- 跳过 0 条，再取 2 条，也就是第 1 页

SELECT * FROM users                     -- 查询 users 表的所有字段
ORDER BY id                             -- 仍然使用相同的排序规则
LIMIT 2 OFFSET 2;                       -- 跳过前 2 条，再取 2 条，也就是第 2 页
```

分页偏移量公式：

```text
OFFSET = (页码 - 1) × 每页条数
```

### 5.5 去重 DISTINCT

```sql
SELECT DISTINCT city                    -- 返回 city，并去掉重复的城市
FROM users;                             -- 从 users 表查询
```

`DISTINCT` 会对查询结果中所选字段的组合去重。

## 6. 聚合函数

聚合函数把多行数据计算成一个结果：

```sql
SELECT                                             -- 开始指定要计算并返回的结果
    COUNT(*) AS user_count,                        -- 统计总行数，结果别名为 user_count
    SUM(score) AS total_score,                     -- 计算所有分数之和
    AVG(score) AS avg_score,                       -- 计算平均分
    MAX(score) AS max_score,                       -- 找出最高分
    MIN(score) AS min_score                        -- 找出最低分
FROM users;                                        -- 对 users 表中的数据进行统计
```

注意：

- `COUNT(*)` 统计行数。
- `COUNT(city)` 只统计 `city` 不为 `NULL` 的行。
- 除了 `COUNT(*)`，多数聚合函数会忽略 `NULL`。

## 7. GROUP BY 和 HAVING

按城市统计用户数量和平均分：

```sql
SELECT                                             -- 指定分组后要返回的内容
    city,                                          -- 返回当前分组的城市
    COUNT(*) AS user_count,                        -- 统计每个城市有多少名用户
    AVG(score) AS avg_score                        -- 计算每个城市的平均分
FROM users                                         -- 从 users 表读取原始数据
GROUP BY city;                                     -- 按 city 分组，同一城市归为一组
```

只保留平均分大于等于 80 的城市：

```sql
SELECT                                             -- 指定分组后要返回的内容
    city,                                          -- 返回城市名称
    COUNT(*) AS user_count,                        -- 统计该城市的用户数量
    AVG(score) AS avg_score                        -- 计算该城市的平均分
FROM users                                         -- 从 users 表读取原始数据
WHERE status = 1                                   -- 分组前，只保留状态为 1 的用户
GROUP BY city                                      -- 按城市分组
HAVING AVG(score) >= 80;                           -- 分组后，只保留平均分不低于 80 的组
```

区别：

- `WHERE` 在分组前过滤原始数据。
- `HAVING` 在分组后过滤统计结果。

## 8. 连接查询

先创建订单表并准备数据：

```sql
CREATE TABLE orders (                                   -- 创建 orders 订单表
    id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,      -- 订单 ID：主键并自动递增
    user_id BIGINT UNSIGNED NOT NULL,                   -- 用户 ID：表示订单属于哪个用户
    order_no VARCHAR(50) NOT NULL,                      -- 订单号：最多 50 个字符，不能为空
    amount DECIMAL(10, 2) NOT NULL,                     -- 金额：共 10 位、2 位小数，不能为空
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, -- 创建时间：默认为当前时间
    UNIQUE KEY uk_order_no (order_no)                   -- 唯一索引：保证订单号不重复
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;            -- 使用 InnoDB 引擎和 utf8mb4 字符集

INSERT INTO orders (user_id, order_no, amount)          -- 指定要写入订单表的 3 个字段
VALUES                                                  -- 每组括号是一笔订单
    (1, 'A001', 99.00),                                 -- 用户 1 的第一笔订单
    (1, 'A002', 199.00),                                -- 用户 1 的第二笔订单
    (2, 'A003', 50.00);                                 -- 用户 2 的一笔订单
```

### 8.1 INNER JOIN

只返回两张表中能够匹配的数据：

```sql
SELECT                                             -- 指定连接后需要返回的字段
    u.username,                                    -- u 代表 users 表，取用户名
    o.order_no,                                    -- o 代表 orders 表，取订单号
    o.amount                                       -- 从 orders 表取订单金额
FROM users AS u                                    -- 查询 users 表，并给它起别名 u
INNER JOIN orders AS o                             -- 连接 orders 表，并给它起别名 o
    ON u.id = o.user_id;                           -- 连接条件：用户 ID 等于订单中的用户 ID
```

### 8.2 LEFT JOIN

保留左表全部用户；没有订单的用户，其订单字段显示为 `NULL`：

```sql
SELECT                                             -- 指定连接后需要返回的字段
    u.username,                                    -- 返回左表 users 中的用户名
    o.order_no,                                    -- 返回右表 orders 中的订单号
    o.amount                                       -- 返回右表 orders 中的订单金额
FROM users AS u                                    -- users 是左表，别名为 u
LEFT JOIN orders AS o                              -- 左连接 orders，别名为 o
    ON u.id = o.user_id;                           -- 按用户 ID 关联；没有订单的用户也会保留
```

记忆：

- `INNER JOIN`：只要两边匹配的数据。
- `LEFT JOIN`：左表全部保留，右表能匹配就补上。

## 9. 子查询

查询分数高于全体平均分的用户：

```sql
SELECT username, score                             -- 外层查询：返回用户名和分数
FROM users                                         -- 外层查询的数据来自 users 表
WHERE score > (                                    -- 只保留分数高于子查询结果的用户
    SELECT AVG(score)                              -- 内层查询：计算所有用户的平均分
    FROM users                                     -- 平均分的数据也来自 users 表
);                                                 -- 子查询先得到一个平均分，再交给外层比较
```

查询有订单的用户：

```sql
SELECT id, username                                -- 外层查询：返回用户 ID 和用户名
FROM users                                         -- 从 users 表查询用户
WHERE id IN (                                      -- 用户 ID 必须出现在子查询结果中
    SELECT user_id                                 -- 内层查询：取出订单里的用户 ID
    FROM orders                                    -- 从 orders 表查询
);                                                 -- 有 ID 出现在订单表中的用户，就是有订单的用户
```

子查询就是嵌套在另一条 SQL 中的查询。通常先理解并单独执行内层查询，再看外层如何使用它的结果。

## 10. CASE WHEN

`CASE WHEN` 可以根据条件返回不同结果：

```sql
SELECT                                             -- 指定需要返回和计算的内容
    username,                                      -- 返回用户名
    score,                                         -- 返回原始分数
    CASE                                           -- 开始进行条件判断
        WHEN score >= 90 THEN '优秀'               -- 分数不低于 90，结果为“优秀”
        WHEN score >= 80 THEN '良好'               -- 否则，分数不低于 80，结果为“良好”
        WHEN score >= 60 THEN '及格'               -- 否则，分数不低于 60，结果为“及格”
        ELSE '不及格'                              -- 上述条件都不满足，结果为“不及格”
    END AS score_level                             -- 结束判断，并把结果列命名为 score_level
FROM users;                                        -- 对 users 表中的每一行进行判断
```

也可以配合聚合函数进行条件统计：

```sql
SELECT                                                           -- 指定要返回的统计结果
    COUNT(*) AS total_count,                                      -- 统计全部用户数量
    SUM(CASE WHEN score >= 60 THEN 1 ELSE 0 END) AS passed_count, -- 及格记 1，否则记 0，再求和
    SUM(CASE WHEN score < 60 THEN 1 ELSE 0 END) AS failed_count   -- 不及格记 1，否则记 0，再求和
FROM users;                                                       -- 统计 users 表中的所有用户
```

## 11. SELECT 书写顺序与逻辑执行顺序

常用书写顺序：

```sql
SELECT 字段或聚合结果                 -- 决定最终返回什么
FROM 表                               -- 指定主要数据来源
JOIN 其他表 ON 连接条件               -- 按条件连接其他表；不需要多表查询时省略
WHERE 行过滤条件                      -- 分组前过滤原始数据
GROUP BY 分组字段                     -- 把数据分组；不需要统计分组时省略
HAVING 分组过滤条件                   -- 分组后过滤统计结果
ORDER BY 排序字段                     -- 对结果进行排序
LIMIT 数量 OFFSET 偏移量;             -- 限制返回数量，并跳过指定行数
```

理解查询时，可以记住简化后的逻辑顺序：

```text
FROM/JOIN → WHERE → GROUP BY → HAVING → SELECT → DISTINCT → ORDER BY → LIMIT
```

## 12. 必做练习

不看答案，独立完成下面的 SQL：

1. 新增 3 个来自不同城市的用户。
2. 查询年龄在 20～25 岁之间的用户。
3. 查询所有城市并去重。
4. 按分数从高到低查询前 3 名用户。
5. 统计每个城市的用户数量和平均分。
6. 查询平均分大于 80 的城市。
7. 查询每个用户的订单；没有订单的用户也必须显示。
8. 查询订单总金额大于 100 的用户。
9. 查询分数高于平均分的用户。
10. 使用 `CASE WHEN` 给每位用户标记成绩等级。

## 13. 学完后的自检标准

达到下面的程度，才算掌握本章：

- 能不看笔记写出一张简单业务表。
- 能熟练完成增、查、改、删。
- 修改和删除数据时不会漏写 `WHERE`。
- 能解释 `WHERE` 与 `HAVING` 的区别。
- 能解释 `INNER JOIN` 与 `LEFT JOIN` 的区别。
- 能写分页、去重、分组统计和条件统计。
- 能读懂并编写简单子查询。
