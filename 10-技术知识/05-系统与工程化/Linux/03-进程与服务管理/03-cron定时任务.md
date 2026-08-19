# 03 cron 与 systemd timer 定时任务

## 学习目标

- 读懂 cron 五字段表达式。
- 理解用户 crontab、`/etc/cron.d` 和 systemd timer 的差异。
- 避免定时任务中的 PATH、工作目录、权限和并发陷阱。
- 使用日志、退出码和 `flock` 验证任务。
- 创建一个可观察、可补跑的 systemd timer。

## cron 适合什么

cron 适合按固定日历周期启动短任务，例如每日生成报表、定期清理经过确认的缓存、触发备份。它不负责让长期服务一直运行；服务崩溃重启应交给 systemd 的 `Restart=` 等机制。

`cron` 是历史名称，不要杜撰英文全称；常与表示时间的希腊词 *chronos* 联系。`crontab` 可理解为 *cron table*。

## 用户 crontab

```bash
crontab -l  # -l=list，列出当前用户定时任务
crontab -e  # -e=edit，使用配置的编辑器编辑当前用户任务
```

不要不加用户名执行 `sudo crontab -e`，那会编辑 root 的 crontab，和当前用户任务完全不同。

## 五字段格式

```text
┌──────── 分钟 minute：0～59
│ ┌────── 小时 hour：0～23
│ │ ┌──── 月中日期 day of month：1～31
│ │ │ ┌── 月份 month：1～12
│ │ │ │ ┌ 星期 day of week：0～7，0/7 常表示周日
│ │ │ │ │
* * * * *  command
```

例子：

```cron
0 2 * * * /home/alice/linux-lab/scripts/backup.sh
*/5 * * * * /home/alice/linux-lab/scripts/health-check.sh
30 9 * * 1-5 /home/alice/linux-lab/scripts/workday-report.sh
```

- `0 2 * * *`：每天 02:00。
- `*/5`：每 5 分钟。
- `1-5`：星期一到星期五；仍应确认当前 cron 实现对数字的约定。

月中日期和星期字段同时受限时，不同 cron 实现常按“任一匹配”触发，不能想当然地当成逻辑 AND。复杂日历需求更适合 systemd calendar expression 或应用调度器，并应实测。

## 可靠的练习任务

先创建脚本：

```bash
mkdir -p ~/linux-lab/scripts ~/linux-lab/logs  # 创建用户可写目录
```

`~/linux-lab/scripts/cron-heartbeat.sh`：

```bash
#!/usr/bin/env bash
set -u

printf '[%s] user=%s cwd=%s path=%s\n' \
  "$(date --iso-8601=seconds)" \
  "$(id -un)" \
  "$(pwd)" \
  "$PATH"
```

脚本中的命令：

- `date --iso-8601=seconds`：输出带时区的 ISO 8601 时间。
- `id -un`：`-u=user`、`-n=name`，输出有效用户名。
- `pwd`：*print working directory*。
- `printf`：格式化输出。

设置并手工验证：

```bash
chmod u+x ~/linux-lab/scripts/cron-heartbeat.sh  # 只给 owner 增加执行权限
~/linux-lab/scripts/cron-heartbeat.sh            # 先在当前终端手工运行
```

用户 crontab 条目应写绝对路径。把 `alice` 替换为 `pwd`/`realpath` 验证后的真实用户名路径：

```cron
SHELL=/bin/bash
PATH=/usr/local/bin:/usr/bin:/bin
*/5 * * * * /home/alice/linux-lab/scripts/cron-heartbeat.sh >> /home/alice/linux-lab/logs/cron-heartbeat.log 2>&1
```

- `SHELL`：明确用 Bash 解释命令行。
- `PATH`：cron 环境通常很小，显式声明搜索路径。
- `>>`：追加 stdout。
- `2>&1`：让 stderr 跟随 stdout 进入同一日志。

初学练习不要让普通用户 cron 写 `/var/log`，通常没有权限；使用自己的实验日志目录。

## cron 的环境陷阱

cron 通常没有你的交互终端环境：

- 当前目录通常不是脚本目录。
- PATH 可能只有少数系统目录。
- 不读取 `~/.bashrc` 中的 alias 和交互设置。
- 没有 TTY，不能等待输入密码或确认。
- `sudo` 若需要密码会失败或挂起。
- 时区取决于 cron 守护进程和实现配置。

脚本应自己 `cd` 到明确目录，使用绝对命令/文件路径，并从受限配置文件或安全凭据系统读取必要环境。

## 防止任务重叠：`flock`

`flock` 来自 *file lock*，可以用锁避免上次未结束又启动一次。

```cron
*/5 * * * * /usr/bin/flock -n /home/alice/linux-lab/tmp/heartbeat.lock /home/alice/linux-lab/scripts/cron-heartbeat.sh >> /home/alice/linux-lab/logs/cron-heartbeat.log 2>&1
```

- `-n`：*non-blocking*，拿不到锁立即失败，不等待。
- 第一个路径：锁文件。
- 后面的脚本：持锁时执行的命令。

锁文件目录必须存在且只能由可信用户修改。任务是否应该跳过、排队还是报警，需要按业务语义设计。

## 查看 cron 执行线索

Ubuntu/Debian 常见：

```bash
systemctl status cron --no-pager        # 查看 cron 服务状态
journalctl -u cron --since '1 hour ago' # 查询最近一小时服务日志
```

RHEL 系常见 unit 名为 `crond`：

```bash
systemctl status crond --no-pager        # 查看 crond 状态
journalctl -u crond --since '1 hour ago' # 查看 crond 日志
```

cron 日志通常只能证明“尝试触发”，业务成功仍要看脚本退出码、输出、产物和业务校验。

## `/etc/cron.d` 与用户 crontab

系统级 `/etc/cron.d/*` 格式多一个“执行用户”字段：

```cron
# 分 时 日 月 周 用户 命令
0 3 * * * backup /usr/local/sbin/system-backup
```

不能把这行原样放进用户 `crontab -e`，否则 `backup` 会被当成命令名。系统任务应由管理员创建，文件 owner、权限、路径都要受保护。

## systemd timer 的优势

timer 与 service 分开：timer 决定何时触发，service 决定以谁、在哪、如何执行。日志进入 journal，可以配置随机延迟、持久补跑和依赖。

### 创建用户级 oneshot service

`~/.config/systemd/user/linux-heartbeat.service`：

```ini
[Unit]
Description=Linux course heartbeat job

[Service]
Type=oneshot
ExecStart=%h/linux-lab/scripts/cron-heartbeat.sh
```

`%h` 是 systemd specifier，表示该用户家目录；不是 Shell 的 `$HOME`。

### 创建用户级 timer

`~/.config/systemd/user/linux-heartbeat.timer`：

```ini
[Unit]
Description=Run Linux course heartbeat every five minutes

[Timer]
OnCalendar=*:0/5
Persistent=true
RandomizedDelaySec=15s
Unit=linux-heartbeat.service

[Install]
WantedBy=timers.target
```

指令含义：

- `OnCalendar=*:0/5`：每小时从第 0 分开始每 5 分钟匹配一次。
- `Persistent=true`：关机期间错过后，在下次启动时补触发一次（具体行为看 timer 状态）。
- `RandomizedDelaySec`：最多随机延迟 15 秒，减少大量机器同时执行。
- `Unit`：触发对应 service。

## 验证 calendar 和 timer

```bash
systemd-analyze calendar '*:0/5'                 # 解析表达式并显示下一次时间；只读
systemd-analyze verify ~/.config/systemd/user/linux-heartbeat.service ~/.config/systemd/user/linux-heartbeat.timer  # 静态检查
systemctl --user daemon-reload                   # 让用户 systemd 重读 unit
systemctl --user enable --now linux-heartbeat.timer # 启用并立即启动 timer
systemctl --user list-timers --all               # 查看上次/下次触发时间
journalctl --user -u linux-heartbeat.service -n 50 --no-pager # 查看任务日志
```

用户退出后 timer 是否继续取决于用户管理器和 linger 设置；服务器任务常用系统级 unit，需管理员配置明确身份和目录。

## cron 与 systemd timer 怎么选

| 需求 | cron | systemd timer |
| --- | --- | --- |
| 简单固定周期 | 简洁 | 可以 |
| 统一 journal 日志 | 需自己重定向 | 原生支持 |
| 错过后补跑 | 依实现/需自写 | `Persistent=true` |
| 随机延迟 | 需脚本 | 原生支持 |
| 明确服务身份和 sandbox | 有限 | service unit 可配置 |
| 跨非 systemd Unix | 更常见 | 不适用 |

## 常见错误

- 手工成功、cron 失败：环境、PATH、工作目录或权限不同。
- 没有任何日志：未重定向 stdout/stderr，或日志路径不可写。
- 同一任务并发：执行时间超过周期，未使用锁或幂等设计。
- 脚本等待输入：cron 没有交互终端。
- 把用户 crontab 和 `/etc/cron.d` 字段格式混用。
- timer 启用但 service 失败：查看 service journal，而不是只看 timer active。

## 动手练习

1. 手工运行 heartbeat 脚本并验证退出码。
2. 设置每 5 分钟的用户 cron，观察实际用户、工作目录和 PATH。
3. 加入 `flock -n`，手工占锁后验证第二次执行被跳过。
4. 用 `systemd-analyze calendar` 验证三个日历表达式。
5. 创建用户 timer，并从 service journal 验证触发。

## 自测

1. 用户 crontab 为什么没有“执行用户”字段？
2. cron 中为什么优先使用绝对路径？
3. `flock -n` 拿不到锁时会怎样？
4. timer active 为什么不能证明任务执行成功？
5. `Persistent=true` 解决什么场景？

## 本节重点

- 定时任务要同时验证“按时触发”和“业务成功”。
- cron 最大陷阱是环境、权限、日志和重叠执行。
- systemd timer 把调度与执行职责分开，更适合需要日志、补跑和安全限制的系统任务。
