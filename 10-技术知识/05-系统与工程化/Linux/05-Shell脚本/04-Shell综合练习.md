# 04 Shell 综合练习

## 学习目标

- 把变量、引用、参数解析、管道、临时文件、锁和错误处理组合起来。
- 通过验收命令证明脚本正确，而不是只看“运行没报错”。
- 练习正常路径、边界条件和失败注入。

所有项目都在 `~/linux-lab` 完成，不使用生产日志和真实密钥。

## 项目一：日志报告生成器

### 需求

编写 `scripts/log-report.sh`：

```text
用法：log-report.sh [-o OUTPUT] LOG_FILE

读取空白分隔的实验访问日志：
时间 级别 方法 路径 状态码 耗时

输出：
1. 总行数
2. ERROR 行数
3. 各状态码次数，按次数降序
4. 最慢的 3 个请求
```

### 必须使用

- `getopts`：解析 `-o`。
- `[[ -r file ]]`：验证输入可读。
- `awk`：提取字段。
- `sort | uniq -c | sort -nr`：统计状态码。
- `mktemp -d` + `trap`：存放中间结果并清理。
- `tee`：当 `-o` 指定时同时显示和保存。

### 命令记忆

| 命令 | 英文来源 | 本项目用途 |
| --- | --- | --- |
| `wc` | word count | 总行数 |
| `grep` | 源自 `g/re/p` | ERROR 行数 |
| `awk` | 三位作者姓首字母 | 取状态码、路径、耗时 |
| `sort` | 普通词 | 排序和数值倒序 |
| `uniq` | unique 的截短 | 相邻记录计数 |
| `tee` | T 形管件 | 显示并保存 |

### 验收

```bash
bash -n ~/linux-lab/scripts/log-report.sh               # 语法检查
shellcheck ~/linux-lab/scripts/log-report.sh             # 静态分析
bash ~/linux-lab/scripts/log-report.sh ~/linux-lab/logs/access-lab.log  # 标准输入样例
bash ~/linux-lab/scripts/log-report.sh -o ~/linux-lab/logs/report.txt ~/linux-lab/logs/access-lab.log  # 保存报告
test -s ~/linux-lab/logs/report.txt                      # -s=存在且非空
```

失败测试：不存在文件、空文件、字段不足行、输出目录不可写。脚本应给出明确 stderr 和非零退出码。

## 项目二：安全目录同步预演

### 需求

编写 `scripts/sync-preview.sh SOURCE DESTINATION`：

1. 两个参数都规范化为绝对路径。
2. 拒绝源或目标为 `/`。
3. 目标不存在时只提示将创建，不默认创建。
4. 使用 `rsync --dry-run` 展示将发生的变化。
5. 必须显式传 `--apply` 才执行真正同步。
6. 真正同步前创建锁，避免并发。

`rsync` 常按 *remote sync* 记忆，是高效同步工具；尾随 `/` 会改变目录层级语义：

```bash
rsync -a --dry-run --itemize-changes source/ destination/  # -a=archive；--dry-run=预演；逐项列变化
```

这一行只在实验目录使用，`source/` 与 `destination/` 必须替换为已确认路径。

### 安全要求

- 默认只能 dry-run。
- 不使用 `--delete`；删除同步需要独立需求、备份和第二次确认。
- 记录展开后的源、目标和尾随斜杠语义。
- 目标路径不可由空变量构造。

### 验收

```bash
bash -n ~/linux-lab/scripts/sync-preview.sh      # 语法检查
shellcheck ~/linux-lab/scripts/sync-preview.sh    # 静态检查
bash ~/linux-lab/scripts/sync-preview.sh ~/linux-lab/files/ ~/linux-lab/tmp/sync-target/  # 只预演
test ! -e ~/linux-lab/tmp/sync-target            # 默认预演不应创建目标
```

然后手工核对预演结果，再使用你定义的 `--apply` 接口执行，并比较源/目标关键文件。

## 项目三：服务巡检脚本

### 需求

编写 `scripts/service-check.sh SERVICE URL`：

```text
检查顺序：
systemd unit 是否 active
→ URL 能否在 5 秒内连接
→ HTTP 是否为 200
→ 失败时附带最近 20 行 unit 日志
```

相关命令：

```bash
systemctl is-active --quiet "$service"  # --quiet：不输出，只用退出码判断 active
curl --silent --show-error --max-time 5 --fail-with-body "$url"  # 超时且 4xx/5xx 返回失败
journalctl -u "$service" -n 20 --no-pager # -u=unit，-n=number，最近 20 行
```

脚本不应自动重启服务。巡检负责收集证据和报警，修复动作需要授权、上下文和回滚判断。

### 退出码约定

```text
0  服务和 HTTP 正常
2  参数错误
3  unit 非 active
4  HTTP 失败
5  无权读取状态或日志
```

### 验收

用本课程 `demo-http.service`：

```bash
bash ~/linux-lab/scripts/service-check.sh demo-http.service http://127.0.0.1:18000/  # 正常路径
sudo systemctl stop demo-http.service           # 在练习机停止测试服务，制造失败
bash ~/linux-lab/scripts/service-check.sh demo-http.service http://127.0.0.1:18000/  # 应返回 unit 失败
sudo systemctl start demo-http.service          # 恢复实验服务
```

## 项目四：可靠备份扩展

在上一章 `backup-dir.sh` 基础上增加：

- `-n NAME`：自定义备份名前缀并校验只含安全字符。
- `-k DAYS`：只**列出**超过指定天数的候选，不自动删除。
- `flock -n`：同一备份目标不能并发执行。
- manifest：记录归档时间、源绝对路径、SHA-256、脚本版本。
- restore 模式：恢复到一个必须不存在或为空的目录。

manifest 不应记录秘密、环境全量或不必要的个人数据。

## 测试矩阵

| 类别 | 示例 | 预期 |
| --- | --- | --- |
| 正常 | 合法输入、可写目录 | exit 0，产物完整 |
| 缺参数 | 未传必填位置参数 | exit 2，显示用法 |
| 特殊路径 | 路径含空格 | 仍作为一个参数处理 |
| 权限 | 输出目录不可写 | 非零，stderr 明确 |
| 依赖 | 临时 PATH 中找不到命令 | 返回依赖错误 |
| 并发 | 同时启动两份 | 一份持锁，另一份明确失败/跳过 |
| 中断 | 执行时 `Ctrl+C` | 临时文件清理，退出码合理 |
| 重复 | 连续执行两次 | 不覆盖旧产物，不破坏状态 |

## 实验记录模板

```md
### 测试场景

- 输入：
- 预期退出码：
- 预期文件变化：
- 实际现象：
- 证据命令：
- 原因解释：
- 是否需要修复：
```

## 自测

1. 为什么同步工具默认应先 dry-run？
2. 巡检脚本为什么不应看到失败就自动重启？
3. 如何证明 trap 确实清理了中断产生的临时文件？
4. 为什么测试矩阵必须包含含空格路径？
5. 退出码与 stderr 各自面向谁？

## 本节重点

- 脚本质量由失败路径、参数边界和验收证据决定，不只由成功演示决定。
- 默认预演、显式 apply 是高影响自动化的良好接口。
- 自动诊断与自动修复应分开授权和设计。
