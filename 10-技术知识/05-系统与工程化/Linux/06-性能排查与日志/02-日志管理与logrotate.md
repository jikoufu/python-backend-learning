# 02 日志查看、分析与 logrotate

日志不是“报错文本仓库”，而是按时间保存的系统行为证据。本章学习三个完整动作：

1. 在正确的时间范围内找到相关日志；
2. 读懂来源、级别、上下文和关联 ID；
3. 用 journald 或 logrotate 控制日志占用，同时不丢失正在写入的数据。

## 1. 先认识 Linux 中的日志

### 1.1 常见日志来源

| 来源 | 常见入口 | 典型问题 |
| --- | --- | --- |
| 内核 | `journalctl -k`、受权限保护的 `dmesg` | OOM、磁盘 I/O、驱动、网卡、文件系统 |
| systemd unit | `journalctl -u 服务名` | 启动失败、退出码、自动重启 |
| 应用 | journal 或 `/var/log/应用名/` | 异常栈、依赖超时、业务错误 |
| Web 访问日志 | Nginx/应用 access log | 状态码、路径、来源 IP、耗时 |
| 安全与审计 | 发行版的认证日志、audit journal | 登录、sudo、权限和策略拒绝 |

并非所有发行版都把日志放在相同路径。Ubuntu 常见 `/var/log/auth.log`，RHEL 系常见 `/var/log/secure`；使用 systemd 的系统还可能主要依赖 journal。先确认真实配置，不要照抄路径。

### 1.2 一条好日志应回答什么

应用日志至少应尽量包含：

- 带时区的时间戳；
- 严重级别；
- 服务、模块、主机或实例；
- 请求 ID、trace ID 或任务 ID；
- 发生了什么以及必要上下文；
- 可操作的错误原因。

不要记录密码、访问令牌、Cookie、完整身份证件、银行卡号等敏感数据。排障需要上下文，但“多记”不等于“把秘密写进日志”。

### 1.3 先统一时间

日志关联最容易被时区、容器时间和机器时钟误导。

```bash
date --iso-8601=seconds  # date=普通英语“日期/时间”；--iso-8601=seconds 显示带时区的 ISO 8601 秒级时间
timedatectl status       # timedatectl=time/date control；status 显示本地时间、UTC、时区和时钟同步状态
```

记录故障窗口时写明时区，例如“2026-08-12 14:20–14:35 +08:00”，不要只写“下午两点左右”。

## 2. journal 与 `journalctl`

systemd-journald 收集内核、服务标准输出/错误输出以及通过日志接口发送的结构化事件。`journalctl` 是 *journal control* 的组合名，用于查询 journal；它不是修改服务状态的命令。

### 2.1 从启动批次和服务开始

```bash
journalctl --list-boots                              # --list-boots 列出可查询的启动编号、boot ID 与时间范围
journalctl -b --no-pager                             # -b=current boot；只看本次启动，--no-pager 直接输出而不进入分页器
journalctl -b -1 --no-pager                          # -1=previous boot；查看上一次启动，前提是历史 journal 被保留
journalctl -u myapp.service -n 100 --no-pager        # -u=unit，-n=number；查看 myapp 最近 100 条并保留完整 unit 名
journalctl -u myapp.service -f                       # -f=follow；持续跟随新日志，按 Ctrl+C 停止查看，不会停止服务
```

如果 `-b -1` 没有结果，可能是机器没有重启过、历史已清理，或 journald 使用易失存储。没有输出不等于上次启动没有问题。

### 2.2 精确限制时间、级别和关键词

`grep` 的名称来自早期编辑器命令 `g/re/p`：`g` 是 global 命令，`re` 是 regular expression，`p` 是 print。`journalctl -g` 直接使用正则筛选消息，避免把整个 journal 再交给外部 `grep`。

```bash
journalctl -u myapp.service --since '30 minutes ago' --no-pager       # --since 设置起始时间；查看最近 30 分钟
journalctl -u myapp.service --since '2026-08-12 14:20:00' --until '2026-08-12 14:35:00' --no-pager  # --until 设置结束时间；使用本机时区
journalctl -u myapp.service -p warning --since today --no-pager      # -p=priority；warning 表示 warning 及更严重级别
journalctl -u myapp.service -g 'timeout|refused|traceback' --since '30 minutes ago' --no-pager  # -g=grep pattern；全小写模式通常自动忽略大小写，混入大写时通常区分大小写
journalctl -k -b -p err --no-pager                                   # -k=kernel，-b=current boot，-p=err and above；查本次启动严重内核事件
```

syslog 严重级别从最严重到最详细是：

| 数字 | 名称 | 含义 |
| --- | --- | --- |
| 0 | `emerg` | 系统不可用 |
| 1 | `alert` | 必须立即处理 |
| 2 | `crit` | 严重情况 |
| 3 | `err` | 错误 |
| 4 | `warning` | 警告 |
| 5 | `notice` | 值得注意但属正常范围 |
| 6 | `info` | 一般信息 |
| 7 | `debug` | 调试细节 |

`journalctl -p warning` 会包含 `warning` 以及数字更小、程度更严重的级别。某些应用把所有内容都写成 `info`，所以级别筛选没有结果时还应查看未筛选日志。

### 2.3 改变输出格式以便人读或程序处理

```bash
journalctl -u myapp.service -n 20 -o short-iso-precise --no-pager  # -o=output；short-iso-precise 输出高精度 ISO 风格时间
journalctl -u myapp.service -n 1 -o verbose --no-pager            # verbose 显示该条目的结构化字段，如 _PID、_SYSTEMD_UNIT
journalctl -u myapp.service -n 1 -o json-pretty --no-pager        # json-pretty 便于检查字段；自动化程序更适合无 pretty 的 json
```

重点字段包括：

- `__REALTIME_TIMESTAMP`：实际时钟时间；
- `_BOOT_ID`：所属启动批次；
- `_SYSTEMD_UNIT`：systemd unit；
- `_PID`、`_UID`：写日志时的进程和用户；
- `PRIORITY`：0～7 的严重级别；
- `MESSAGE`：正文。

同一请求跨多个服务时，优先按 request ID 或 trace ID 关联；只按相邻时间猜测可能串错并发请求。

### 2.4 journal 占用与保留

```bash
journalctl --disk-usage  # --disk-usage 统计活动和归档 journal 文件占用；只读
systemd-analyze cat-config systemd/journald.conf  # cat-config 合并显示主配置和 drop-in，确认最终生效的 journald 配置
```

journald 的持久性由 `Storage=` 等配置决定。常见选择包括 `volatile`（主要在 `/run`，重启丢失）、`persistent`（在 `/var/log/journal`）和 `auto`。修改前先结合审计要求、磁盘预算和组织策略。

下面命令会永久删除超出保留条件的归档 journal，只能在确认保留策略和事故取证需求后执行：

```bash
sudo journalctl --rotate                 # --rotate 先把当前活动 journal 轮换为归档，为按条件清理做准备
sudo journalctl --vacuum-time=14d        # --vacuum-time=14d 删除早于 14 天的归档 journal；不可恢复
sudo journalctl --vacuum-size=1G         # --vacuum-size=1G 删除最旧归档，直到归档总量降到约 1 GiB；不可恢复
```

通常按时间或大小选一种策略即可。不要在事故调查开始后随意 vacuum；先导出所需证据。

## 3. 普通日志文件的查看与搜索

### 3.1 `less`、`tail`、`head`

`less` 是普通英语命名的分页查看器；名字也带有对早期 `more` 命令的幽默回应。`tail`、`head` 都是普通英语，分别查看尾部和头部。

以下路径假设管理员已经为服务创建日志目录，且当前用户具备读取权限；权限不足时应先确认服务账户和授权设计，不要直接放宽为全员可读。

```bash
less /var/log/myapp/app.log                 # less 分页只读查看；/ 搜索，n 下一个，Shift+G 到末尾，q 退出
less +G /var/log/myapp/app.log              # +G 启动后跳到文件末尾，适合先看最新上下文
head -n 20 /var/log/myapp/app.log           # -n=number；查看前 20 行，先确认日志格式和字段位置
tail -n 100 /var/log/myapp/app.log          # -n=number；查看最后 100 行
tail -n 100 -F /var/log/myapp/app.log       # -F=follow by name and retry；轮转改名后继续等待并打开同名新文件
```

`tail -f` 跟随当前文件描述符；`tail -F` 更适合会被轮转改名/重建的日志。实时查看时也要回看故障发生前几十秒或几分钟的上下文。

### 3.2 `grep` 与压缩日志

`zgrep` 中 `z` 表示处理 gzip 压缩内容，后半仍是 `grep`；无需先解压整个文件。

```bash
grep -nEi 'error|exception|traceback' /var/log/myapp/app.log  # -n=line number，-E=extended regex，-i=ignore case；显示匹配行
grep -nC 3 'request_id=abc123' /var/log/myapp/app.log        # -C=context；同时显示匹配行前后各 3 行
grep -RIn --exclude='*.gz' 'request_id=abc123' /var/log/myapp  # -R=recursive，-I=ignore binary；递归搜索未压缩日志
zgrep -nEi 'error|exception' /var/log/myapp/app.log.*.gz      # 在 gzip 轮转日志中搜索；通配符展开前先用 ls 核对匹配范围
```

不要只搜 `ERROR`。超时可能写成 `deadline exceeded`，权限问题可能只有状态码或 `Permission denied`。应从用户现象、请求 ID、依赖地址和时间窗口组合搜索。

## 4. 用管道分析访问日志

### 4.1 先确认格式，再数列

以下示例假设 Nginx Combined Log Format 中：第 1 列为来源 IP，第 7 列为请求路径，第 9 列为 HTTP 状态码。自定义格式、带空格的字段或 JSON 日志不一定满足这个假设。

`awk` 由 Aho、Weinberger、Kernighan 三位作者姓氏首字母命名；`sort` 是“排序”；`uniq` 是 *unique* 的缩写；`wc` 来自 *word count*。

```bash
head -n 3 access.log                                            # 先看三条真实日志，确认字段含义后再写统计表达式
awk '{print $9}' access.log | sort | uniq -c | sort -nr         # $9=状态码；uniq -c=count，sort -n=numeric、-r=reverse，按次数降序
awk '{print $1}' access.log | sort | uniq -c | sort -nr         # $1=来源 IP；统计请求最多的地址，不代表它一定恶意
awk '{print $7}' access.log | sort | uniq -c | sort -nr         # $7=请求路径；查询参数是否包含在字段中取决于日志格式
grep -E '" 5[0-9][0-9] ' access.log | wc -l                    # 匹配空格包围的 5xx 状态码模式，再用 -l=count lines 计数
```

管道每一步都可以单独验证。先执行左侧一段、抽查几行，再追加下一段；不要在不了解字段格式时直接相信最后的排行榜。

若日志最后一列明确记录“秒”为单位的请求耗时，可以这样筛选慢请求：

```bash
awk '$NF > 1 {print $7, $NF}' access.log | head -n 20  # NF=number of fields，$NF=最后一列；筛选耗时大于 1 秒并查看前 20 条
```

只有确认最后一列确实为数值耗时后这条命令才有意义。若单位是毫秒，阈值也必须相应调整。

## 5. logrotate 的工作模型

`logrotate` 是 *log rotate*（日志轮转）的组合名。它通常由 systemd timer 或 cron 定期调用，根据配置决定是否把当前日志改名、压缩、保留和删除。

它不负责让应用自动切换文件描述符。常见流程是：

```text
app.log 被改名为 app.log.1
→ 创建新的 app.log
→ 通知应用重新打开日志
→ 旧文件在后续轮转中压缩/删除
```

### 5.1 一份生产配置示例

下面仅是教学模板。先确认日志目录、写入用户、应用 reopen 方式和组织保留策略，再放入 `/etc/logrotate.d/myapp`。

```conf
# /etc/logrotate.d/myapp
/var/log/myapp/*.log {
    daily
    rotate 14
    missingok
    notifempty
    compress
    delaycompress
    dateext
    create 0640 myapp myapp
}
```

注意：logrotate 配置指令后面不要写 Shell 风格的行尾注释。注释应独占一行，否则某些指令会把注释文本当作参数而报错。

本教程统一由 `myapp` 账户运行应用，因此新日志必须仍可由 `myapp` 写入。若你的程序使用其他运行账户，应把 `create` 后的用户和组替换为真实写入身份，并在轮转后用该身份验证写入。

| 指令 | 含义 | 关键点 |
| --- | --- | --- |
| `daily` | 每日满足轮转周期 | 调度器仍需定期运行 logrotate |
| `rotate 14` | 最多保留 14 个旧文件 | 不是严格保证保留 14 天；还取决于触发频率 |
| `missingok` | 文件缺失不报错退出 | 路径写错也可能因此被忽略，测试时要核对 |
| `notifempty` | 空文件不轮转 | 与业务期望确认 |
| `compress` | 压缩旧日志 | 默认通常使用 gzip |
| `delaycompress` | 延后一轮再压缩最近旧日志 | 适合应用可能短暂继续写旧文件的情况 |
| `dateext` | 旧文件名使用日期后缀 | 同日多次强制轮转需注意重名行为 |
| `create 0640 myapp myapp` | 创建新文件及权限/属主/属组 | 必须与真实日志写入身份一致，并验证轮转后仍能写入 |

### 5.2 应用如何重新打开日志

如果应用官方说明支持 `SIGHUP` 重开日志，可以加入以下块；若不支持，不要照抄：

```conf
    sharedscripts
    postrotate
        /usr/bin/systemctl kill --kill-whom=main --signal=HUP myapp.service
    endscript
```

这段必须放在相应的 `{ ... }` 内：

- `sharedscripts`：一个通配符匹配多个文件时，`postrotate` 只运行一次；
- `postrotate`/`endscript`：轮转后执行命令块；
- `--kill-whom=main`：只向 unit 主进程发信号；
- `--signal=HUP`：发送 hangup 信号，是否触发 reopen 完全取决于应用实现。

有些服务提供专门 reload 命令，有些直接写 stdout/stderr 交给 journal，另一些要求完整重启。应以应用官方文档和测试结果为准。

`copytruncate` 会先复制当前日志再原地截断，应用无需 reopen，但复制与截断之间存在丢失少量日志的竞态，复制大文件时也增加 I/O。只有无法让应用 reopen 且接受该风险时才考虑它。

### 5.3 先调试，再轮转

`logrotate -d` 中 `-d` 是 *debug*，只显示决策，不改日志和状态文件；`-v` 是 *verbose*；`-f` 是 *force*，会忽略正常的时间/大小判断强制轮转。

```bash
sudo logrotate -d /etc/logrotate.d/myapp  # -d=debug；解析并模拟决策，不实际轮转，先检查语法、路径和策略
sudo logrotate -v /etc/logrotate.d/myapp  # -v=verbose；按真实条件运行并显示过程，可能实际轮转
sudo logrotate -vf /etc/logrotate.d/myapp # -v=verbose，-f=force；会强制修改日志，只应在维护窗口和确认 reopen 方案后使用
```

不要把 `-f` 当作语法检查。强制轮转生产日志是一次真实变更。

## 6. 用户目录中的安全 logrotate 实验

这个实验不使用 `sudo`，只写 `~/linux-lab/logrotate`。`printf` 可按 *print formatted*（格式化输出）记忆；`seq` 来自 *sequence*（序列）；`mkdir` 来自 *make directory*。

```bash
lab_dir="$HOME/linux-lab/logrotate"                              # 保存个人实验目录；执行下一条前可先输出并核对它
mkdir -p "$lab_dir"                                             # -p=parents；递归创建目录，已存在时不报错
log_file="$lab_dir/app.log"                                     # 保存实验日志完整路径；logrotate 配置不会展开 $HOME，所以后面写入展开后的路径
config_file="$lab_dir/myapp.conf"                               # 保存实验配置路径
state_file="$lab_dir/logrotate.state"                           # 使用独立状态文件，避免接触系统 logrotate 状态
for number in $(seq 1 80); do printf '2026-08-12T14:20:%02d+08:00 INFO request_id=req-%03d message=demo\n' "$((number % 60))" "$number" >> "$log_file"; done  # 生成 80 行实验日志；>> 只追加到个人文件
printf '%s\n' "$log_file {" '    size 1k' '    rotate 3' '    missingok' '    notifempty' '    compress' '    delaycompress' '    create 0640' '}' > "$config_file"  # 生成无行尾注释的实验配置；> 只覆盖本实验配置文件
logrotate -d -s "$state_file" "$config_file"                   # -d=debug，-s=state file；仅解析和模拟，不实际改日志
logrotate -vf -s "$state_file" "$config_file"                  # -v=verbose，-f=force；只在个人实验目录执行一次真实轮转
ls -lah "$lab_dir"                                              # ls 源自 list 的截短；-l=long，-a=all，-h=human-readable；检查新旧日志和状态文件
```

预期看到：

- 调试阶段打印轮转判断，但 `app.log` 不变；
- 强制轮转后出现旧日志和新的空 `app.log`；
- 因为配置了 `delaycompress`，最近一次旧日志通常尚未压缩；再发生后续轮转时，更老的一代才压缩；
- `logrotate.state` 只记录这份实验配置的轮转状态。

实验结束时可保留文件复盘；若要清理，先核对路径：

```bash
printf '%s\n' "$lab_dir"       # 再次显示待清理目录，必须位于自己的 ~/linux-lab 下
rm -ri "$lab_dir"              # rm 源自 remove 的截短；-r=recursive，-i=interactive；逐项确认后删除实验目录
```

## 7. 常见故障与误区

### 7.1 “日志没有内容”

依次确认：

1. 时间范围和时区是否正确；
2. unit 名、容器实例或日志路径是否正确；
3. 应用是否写到 stdout、文件或远端平台；
4. 当前用户是否有读取权限；
5. journal 是否为易失存储、日志是否已轮转/清理；
6. 应用是不是在失败前还没来得及初始化日志。

### 7.2 “轮转了但磁盘没释放”

应用可能仍持有已改名或已删除文件。使用以下只读命令寻找：

```bash
sudo lsof +L1  # lsof=list open files；+L1 查链接数小于 1 的打开文件，重点看 PID、FD、SIZE/OFF 和 NAME
```

确认进程后按应用支持的 reopen、reload 或维护窗口重启流程处理。不要直接删除更多文件来碰运气。

### 7.3 其他高频错误

- 只执行 `tail -f`，没有回看故障前的上下文；
- 不看首行格式就假设 `$9` 永远是状态码；
- 把多行异常栈当作互不相关的多条日志；
- 使用 `grep` 时忽略大小写、压缩旧日志或轮转边界；
- 配置 `create` 的用户/组不存在，导致新日志权限错误；
- 应用没有 reopen，继续写旧 inode；
- 对生产配置直接使用 `logrotate -f`；
- 用 `rm` 删除正在写的日志，结果 `df` 空间并未释放；
- 为了省空间过度清理，破坏审计和事故复盘所需证据。

## 8. 自测与验收

### 8.1 口头回答

1. `journalctl -b -1` 为什么可能没有输出？
2. `journalctl -p warning` 会不会只显示 warning？
3. `tail -f` 与 `tail -F` 在日志轮转后有什么差别？
4. 为什么分析访问日志前必须先执行 `head`？
5. `compress` 与 `delaycompress` 分别做什么？
6. 为什么 rename + create 后应用可能仍写旧日志？
7. `copytruncate` 解决了什么，又引入什么风险？
8. 为什么 `logrotate -d` 和 `logrotate -f` 不能混为一谈？

### 8.2 实操验收

- 能按 unit、启动批次、时间、级别和正则查询 journal；
- 能解释 journal 的 `_BOOT_ID`、`_SYSTEMD_UNIT`、`_PID`、`PRIORITY`；
- 能用 `less`、`tail -F`、`grep`、`zgrep` 读取当前和轮转日志；
- 能先验证字段格式，再统计状态码、来源 IP 和路径；
- 能写出没有非法行尾注释的 logrotate 配置；
- 能在用户实验目录用独立状态文件完成 debug 和强制轮转；
- 能说明应用 reopen、`copytruncate`、磁盘释放之间的关系。

下一步阅读：[进程级诊断工具](03-进程级诊断工具.md) 和 [Linux 故障排查手册](04-故障排查手册.md)。
