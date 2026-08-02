# 02 日志查看、分析与轮转

## 概念：日志的四个问题

日志要能回答：什么时候发生、哪个请求/用户受影响、发生了什么、为什么发生。应用日志应包含时间、级别、请求 ID、服务名和必要上下文，且绝不能记录密码、Token、身份证等敏感数据。

## 实时查看与时间范围筛选

```bash
tail -n 100 -F /var/log/myapp/app.log
journalctl -u myapp --since '30 min ago' --no-pager
journalctl -u myapp -p warning..alert --since today
grep -nE 'ERROR|Exception|Traceback' app.log | tail -n 50
```

对于 systemd 服务，先用 `journalctl -u 服务名`。不要只读 `tail -f` 的最后几行而忽略出现故障前的上下文。

## 一个访问日志分析例子

```bash
awk '{print $9}' access.log | sort | uniq -c | sort -nr
awk '$NF > 1 {print $7, $NF}' access.log | head
```

先用 `head` 看真实格式；日志格式一变，字段序号就可能变化。大量 `404`、`401`、`5xx` 的含义不同，要关联发布记录、上游依赖和请求路径。

## logrotate：防止日志撑满磁盘

```conf
# /etc/logrotate.d/myapp
/var/log/myapp/*.log {
    daily
    rotate 14
    missingok
    notifempty
    compress
    delaycompress
    create 0640 deploy myapp
}
```

测试配置而不实际轮转：

```bash
sudo logrotate -d /etc/logrotate.d/myapp
```

确认后可强制一次测试：`sudo logrotate -f /etc/logrotate.d/myapp`。某些应用需要收到 reopen 信号才能继续写入新日志；优先使用应用官方建议，不能想当然地 reload。

## 动手练习

1. 为实验日志生成 20 行 INFO/ERROR，统计 ERROR 数量。
2. 写一个只匹配练习目录日志的 logrotate 配置，并先用 `-d` 验证。
3. 说明日志轮转与“直接 rm 正在写的日志”的区别。

## 本节重点

- 日志排障需有时间窗口和上下文，不能只搜一个关键词。
- logrotate 的路径、所属用户、应用重新打开文件行为都必须验证。
