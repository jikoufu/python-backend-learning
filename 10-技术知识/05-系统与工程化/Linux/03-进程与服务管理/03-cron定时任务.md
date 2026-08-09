# 03 cron 定时任务

## 概念：cron 适合什么、不适合什么

cron 适合固定时间执行的短任务，如每日备份、清理临时文件。它的环境变量很少、无交互终端，不适合守护进程或需要复杂依赖编排的任务；后者可考虑 systemd timer。

## crontab 格式

```text
分 时 日 月 周  命令
0  2  *  *  *  /opt/scripts/backup.sh
*/5 *  *  *  *  /opt/scripts/check.sh
```

常用编辑与查看：

```bash
crontab -e
crontab -l
```

用户 crontab 不需 `sudo`，其中任务以该用户运行。系统级任务还可放在 `/etc/cron.d/`，并且该格式多一个“执行用户”字段。

## 一个可靠任务条目

```cron
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
0 2 * * * /opt/scripts/backup.sh >> /var/log/myapp/backup.log 2>&1
```

脚本内用绝对路径，不依赖当前目录；在脚本开头使用 `set -euo pipefail`；重定向日志，便于排错。涉及并发时用 `flock` 防止上一次未结束又启动一次：

```cron
*/5 * * * * flock -n /tmp/myjob.lock /opt/scripts/check.sh >> /var/log/myapp/check.log 2>&1
```

## 调试清单

1. 手工以同一用户执行脚本，确认先能运行。
2. 检查脚本有执行权限、首行解释器正确。
3. 改用绝对路径，明确 `PATH`、环境变量和工作目录。
4. 查看任务日志；Ubuntu 也可查询 `journalctl -u cron`。

## 动手练习

1. 写一个只输出日期的脚本，手工运行成功。
2. 设置每 5 分钟执行一次，输出追加到实验区日志。
3. 确认任务执行用户和生成文件的所有者符合预期。

## 本节重点

- cron 的最大坑是环境不同：绝对路径、日志和可重复执行是关键。
- 定时任务不能只看“有没有配置”，还要验证实际输出。
