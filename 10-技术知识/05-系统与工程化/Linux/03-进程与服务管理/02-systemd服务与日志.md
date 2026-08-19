# 02 systemd 服务与 journal

## 学习目标

- 理解 systemd、unit、service、target 和依赖关系。
- 掌握 `systemctl` 的状态、启动、自启、重载和失败诊断。
- 编写并逐项解释一个最小 service unit。
- 使用 `systemd-analyze verify` 做静态检查。
- 使用 `journalctl` 按服务、时间、启动周期和级别查询日志。

## systemd 与 unit

systemd 是多数现代 Linux 发行版的系统和服务管理器。它管理的对象称为 unit：

| 类型 | 用途 | 例子 |
| --- | --- | --- |
| `.service` | 长期或一次性服务 | `nginx.service` |
| `.socket` | socket 激活 | `ssh.socket`（是否启用依发行版而定） |
| `.timer` | 定时触发 | 备份任务 |
| `.mount` | 挂载点 | 由路径转换为 unit 名 |
| `.target` | 一组 unit 的同步目标 | `multi-user.target` |
| `.path` | 路径变化触发 | 文件出现时启动任务 |

系统级 unit 常来自：

```text
/usr/lib/systemd/system/ 或 /lib/systemd/system/   软件包提供
/etc/systemd/system/                               管理员本机配置和 override
/run/systemd/system/                               本次启动期动态配置
```

管理员不要直接编辑软件包目录中的 unit；升级可能覆盖。使用 `/etc/systemd/system` 或 `systemctl edit` 创建 override。

## `systemctl`：控制和查询 systemd

`systemctl` 是 `system` + `ctl` 的组合名；`ctl` 是 control 的惯例缩写。

### 只读查询

```bash
systemctl status ssh --no-pager        # status=状态；--no-pager=直接输出；Ubuntu 常见 unit 名
systemctl is-active ssh                # 只判断当前是否 active，适合脚本读取退出码
systemctl is-enabled ssh               # 判断是否配置为相应启动方式
systemctl list-units --type=service --state=running  # 列出当前运行 service
systemctl list-unit-files --type=service             # 列出已安装 service 文件及 enable 状态
systemctl --failed                     # 列出失败 unit
```

`active` 不一定等于业务健康：进程在运行，但数据库断开或接口持续 500，systemd 仍可能认为 active。

### 改变服务状态

```bash
sudo systemctl start nginx        # start=立即启动，不自动设置开机自启
sudo systemctl stop nginx         # stop=按 unit 配置停止
sudo systemctl restart nginx      # restart=停止后启动，会造成连接中断窗口
sudo systemctl reload nginx       # reload=让支持的服务重读配置，通常不中断主进程
sudo systemctl enable nginx       # enable=建立开机目标依赖，不立即启动
sudo systemctl enable --now nginx # --now=同时立即启动
sudo systemctl disable nginx      # disable=取消 enable 链接，不立即停止
```

`reload` 是否存在取决于 unit 的 `ExecReload` 和应用支持。配置变更前应先用应用自带语法测试命令。

`mask` 比 disable 更强，会阻止手工/依赖启动：

```bash
sudo systemctl mask demo.service    # mask=链接到 /dev/null，阻止启动；只对明确测试 unit 使用
sudo systemctl unmask demo.service  # 解除 mask
```

不要在不了解依赖时 mask 系统关键服务。

## 建立实验服务

先准备应用目录和无登录服务用户。以下在有 systemd 的练习虚拟机执行；某些 WSL/容器环境可能不适用。

```bash
sudo useradd --system --home-dir /var/lib/demo-http --create-home --shell /usr/sbin/nologin demo-http  # 创建服务账号
sudo mkdir -p /opt/demo-http                    # 创建应用目录
sudo chown root:root /opt/demo-http             # 代码目录由管理员拥有，服务用户不可修改启动程序
sudo chmod 755 /opt/demo-http                   # 所有人可读/进入，仅 root 可写
printf 'systemd lab\n' | sudo tee /opt/demo-http/index.html > /dev/null  # tee 以 sudo 身份写实验页面
```

创建 `/etc/systemd/system/demo-http.service`：

```ini
[Unit]
Description=Demo HTTP server for Linux course
After=network.target

[Service]
Type=simple
User=demo-http
Group=demo-http
WorkingDirectory=/opt/demo-http
ExecStart=/usr/bin/python3 -m http.server 18000 --bind 127.0.0.1
Restart=on-failure
RestartSec=3s
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes

[Install]
WantedBy=multi-user.target
```

指令解释：

| 指令 | 含义 |
| --- | --- |
| `Description` | 给人看的说明 |
| `After=network.target` | 只声明启动顺序在基本网络栈之后，不保证公网在线 |
| `Type=simple` | `ExecStart` 进程启动即认为已开始 |
| `User` / `Group` | 运行身份，避免 root |
| `WorkingDirectory` | 进程工作目录 |
| `ExecStart` | 要执行的绝对路径和参数；默认不经过 Shell |
| `Restart=on-failure` | 非正常失败时重启，正常停止不自动重启 |
| `NoNewPrivileges` | 阻止进程及子进程通过 exec 获得新权限 |
| `PrivateTmp` | 提供隔离的 `/tmp` 视图 |
| `ProtectSystem=strict` | 大部分系统目录只读；应用需写路径要单独允许 |
| `ProtectHome` | 限制访问用户家目录 |
| `WantedBy` | enable 时挂到多用户启动目标 |

`ExecStart` 不经 Shell 解释，不能直接写 `|`、`>`、`$HOME`、`&&`。需要 Shell 逻辑时应写入经过检查的独立脚本，并保护脚本不可被服务用户篡改。

## 验证、加载与启动

```bash
sudo systemd-analyze verify /etc/systemd/system/demo-http.service  # 静态检查 unit；无输出通常表示未发现问题
sudo systemctl daemon-reload                         # daemon-reload=让管理器重新读取 unit 文件
sudo systemctl enable --now demo-http.service        # 设置开机启动并立即启动
systemctl status demo-http.service --no-pager        # 查看状态、主 PID 和近期日志摘要
curl -fsS http://127.0.0.1:18000/                    # curl：请求本机服务；-f=fail，-s=silent，-S=show error
```

为什么要 `daemon-reload`：systemd 运行时维护已加载的 unit 配置，磁盘文件改变后不会自动全部重读。

## 修改现有 unit：使用 override

```bash
sudo systemctl edit demo-http.service  # 创建/编辑 /etc 下 override，不直接修改原 unit
systemctl cat demo-http.service        # 查看最终由哪些文件拼成；只读
systemctl show demo-http.service -p User -p ExecStart -p Restart  # -p=property，查看解析后属性
```

示例 override：

```ini
[Service]
RestartSec=5s
```

保存后仍需：

```bash
sudo systemctl daemon-reload             # 重读 unit
sudo systemctl restart demo-http.service # 让运行中的服务应用新配置
```

## `journalctl`：查询 journal

`journalctl` 是 `journal` + `ctl`；`ctl` 可记作 control。

```bash
journalctl -u demo-http.service -n 100 --no-pager  # -u=unit，-n=number，最近 100 条
journalctl -u demo-http.service -f                 # -f=follow，持续跟踪；Ctrl+C 退出
journalctl -u demo-http.service --since '30 min ago' --until now  # 按时间窗口查询
journalctl -u demo-http.service -p warning..alert  # -p=priority，warning 到 alert
journalctl -u demo-http.service -b                 # -b=current boot，只看本次启动
journalctl -u demo-http.service -b -1              # 上一次启动；只有日志保留时可用
journalctl -k -b                                    # -k=kernel，本次启动内核日志
```

日志优先级从高到低常见：`emerg`、`alert`、`crit`、`err`、`warning`、`notice`、`info`、`debug`。

结构化字段查询：

```bash
journalctl _PID=1 -n 20 --no-pager         # 按 PID 字段查询；PID 1 通常是 systemd
journalctl _SYSTEMD_UNIT=demo-http.service -o json-pretty -n 1  # -o=output，查看一条结构化日志
```

## 服务启动失败的固定排查顺序

```bash
systemctl status demo-http.service --no-pager       # 1. 看状态、退出码和摘要
journalctl -u demo-http.service -n 100 --no-pager   # 2. 看完整上下文
systemctl cat demo-http.service                     # 3. 核对实际 unit 和 override
sudo systemd-analyze verify /etc/systemd/system/demo-http.service # 4. 静态验证
sudo -u demo-http /usr/bin/python3 -m http.server 18000 --bind 127.0.0.1  # 5. 同身份前台复现；端口空闲时使用
sudo ss -ltnp | grep ':18000'                       # 6. 检查端口是否已被占用
```

前台复现会持续运行，按 `Ctrl+C` 停止；若 systemd 服务仍在运行，端口会冲突，应先明确停止测试服务或换临时端口。

常见原因：路径不存在、服务用户无权限、可执行文件缺失、端口占用、环境变量缺失、配置语法错误、sandbox 阻止写入。

## `network.target` 与 `network-online.target`

- `network.target` 主要表示基础网络管理栈已启动，并不保证获得地址或能访问远端。
- `network-online.target` 只有配套 wait-online 服务正确启用时才试图表示网络已配置完成。
- 网络服务器通常可以先绑定本地地址等待连接，不一定要等待 online。
- 强依赖远程资源的客户端服务才可能需要 `Wants=`/`After=network-online.target`，还应在应用层实现超时和重试。

## 清理实验服务

```bash
sudo systemctl disable --now demo-http.service  # 停止并取消开机启动
sudo systemctl reset-failed demo-http.service   # 清除失败状态记录（如有）
```

若要删除 unit 和实验目录，应先确认不再需要并遵守仓库/系统的数据保留要求；本章不自动删除它们，便于后续章节继续练习。

## 动手练习

1. 创建并启动 `demo-http.service`，通过 curl 验证。
2. 故意把 `WorkingDirectory` 改为不存在路径，观察 status 和 journal，再修复。
3. 用 override 把 `RestartSec` 改为 5 秒，验证解析后的属性。
4. 分别查询本次启动、最近 30 分钟、warning 以上日志。
5. 解释 `start`、`enable`、`reload`、`daemon-reload` 的不同对象。

## 自测

1. active 为什么不等于业务健康？
2. 为什么 `ExecStart` 里不能直接写管道？
3. unit 修改后为什么需要 `daemon-reload`？
4. `restart` 与 `reload` 有什么区别？
5. `network.target` 为什么不代表互联网可用？

## 本节重点

- systemd 负责服务生命周期，应用健康仍需独立检查。
- unit 变更流程是“verify → daemon-reload → restart/reload → status/journal → 业务验证”。
- 服务必须使用最小身份，并保护 unit、脚本、环境文件和可执行程序不被该身份篡改。
