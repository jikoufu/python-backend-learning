# 02 Python 应用部署：Nginx + systemd

> 适用场景：在一台 Ubuntu 24.04 LTS 服务器上部署 ASGI Python 应用，例如 FastAPI 或 Starlette。
>
> 最近核对：2026-08-12。Python、Uvicorn、Nginx 和应用依赖应使用项目实际支持的版本组合，并在发布前查阅各自官方文档与变更记录。

## 1. 本章目标

完成本章后，你应该能够：

- 解释 Nginx、Uvicorn、systemd 和应用代码各自负责什么。
- 让 `deploy` 发布代码，让禁止登录的 `myapp` 运行代码。
- 使用不可变发布目录和 `current` 符号链接完成发布与回滚。
- 让 Uvicorn 只监听 `127.0.0.1`，公网只能经 Nginx 访问。
- 写出可验证的 systemd unit、环境文件和 Nginx 反向代理配置。
- 根据 `systemctl`、`journalctl`、`ss` 和 `curl` 的证据定位 502 或启动失败。

## 2. 架构先行

```text
浏览器
  │ HTTPS :443
  ▼
Nginx（公网入口、TLS、反向代理）
  │ HTTP 127.0.0.1:8000
  ▼
Uvicorn（ASGI 服务器、多个 worker）
  │ Python 调用
  ▼
FastAPI / Starlette 应用
  │
  ├─ 数据库、缓存
  └─ /var/lib/myapp 中的持久化数据
```

关键边界：

- Nginx 监听公网 `80/443`。
- Uvicorn **只监听** `127.0.0.1:8000`，不能使用 `0.0.0.0` 暴露到公网。
- systemd 管理启动、停止、重启、资源限制和日志归集。
- `deploy` 拥有发布文件，`myapp` 只能读取发布文件并写业务数据目录。

## 3. 本章命令英语与记忆

| 命令或名称 | 英文来源或常用助记 | 作用与记忆 |
| --- | --- | --- |
| `git clone` | clone repository | 克隆一个仓库副本 |
| `venv` | virtual environment | 创建隔离的 Python 虚拟环境 |
| `pip` | 递归式名称常写作 “pip installs packages” | 安装 Python 包；不要把它硬记成唯一官方全称 |
| `ln` | 源自 *link* 的截短 | 创建硬链接或符号链接；`-s` 表示 symbolic |
| `readlink` | read symbolic link | 查看符号链接指向；`-f` 解析最终路径 |
| `systemctl` | *system* + `ctl`；`ctl` 是 *control* 的惯例缩写 | 管理 systemd unit |
| `journalctl` | *journal* + `ctl`；`ctl` 是 *control* 的惯例缩写 | 查询 systemd journal 日志 |
| `ss` | 常用助记 *socket statistics* | 查看监听 socket 和进程 |
| `curl` | 官方解释涉及 *Client for URLs* 与 “see URL” 文字游戏 | 发送 URL 请求；常用于健康检查 |
| `nginx` | 读作 engine x | Web 服务器和反向代理，不是缩写 |
| `ASGI` | **A**synchronous **S**erver **G**ateway **I**nterface | Python 异步服务器与 Web 应用之间的接口 |
| `WSGI` | **W**eb **S**erver **G**ateway **I**nterface | 传统同步 Python Web 接口，不等同于 ASGI |

## 4. 规划发布目录

每次发布一个新目录，验证后再切换 `current`：

```text
/opt/myapp/
├── current -> /opt/myapp/releases/20260812-01
└── releases/
    ├── 20260801-01/
    └── 20260812-01/

/etc/myapp/myapp.env       root 管理的运行配置
/var/lib/myapp/            myapp 可写的持久化数据
```

为什么不直接在 `/opt/myapp/current` 中执行 `git pull`：

- 拉取一半失败时，当前版本会处于混合状态。
- 旧代码与新依赖可能短暂不匹配。
- 很难准确回答“现在运行的是哪个 commit”。
- 回滚不再是切换链接，而变成再次修改现场。

## 5. 准备一个不可变发布版本

下面使用固定发布编号和 Git tag。示例仓库 URL 不能直接使用，执行前应替换为自己的仓库；不要把访问令牌写在 URL 或 Shell 历史中。

```bash
sudo apt install python3 python3-venv                               # advanced package tool：安装 Python 与标准虚拟环境支持
export RELEASE_ID=20260812-01                                      # export：定义本次唯一发布编号，后续命令复用
export RELEASE_DIR=/opt/myapp/releases/$RELEASE_ID                 # release directory：拼出发布目录绝对路径
export REPO_URL=https://github.com/example-org/myapp.git           # repository URL：示例地址，实际执行前替换且不得包含令牌
sudo -u deploy git clone --branch v1.0.0 --depth 1 "$REPO_URL" "$RELEASE_DIR"  # clone；--branch固定 tag，--depth 1只取所需历史
sudo -u deploy git -C "$RELEASE_DIR" rev-parse HEAD                # revision parse：记录这次发布的精确 commit
sudo -u deploy python3 -m venv "$RELEASE_DIR/.venv"                # virtual environment：在发布目录创建独立虚拟环境
sudo -u deploy "$RELEASE_DIR/.venv/bin/python" -m pip install -r "$RELEASE_DIR/requirements.txt"  # 安装项目声明的依赖
sudo chown -R deploy:myapp "$RELEASE_DIR"                          # change owner：发布者拥有文件，运行组为 myapp
sudo chmod -R g=rX,o= "$RELEASE_DIR"                               # change mode：组只读且目录可进入，其他用户无权限
```

生产依赖至少应锁定精确版本，并在 CI 或预发布环境验证。若项目提供带哈希的锁文件，可使用 `pip --require-hashes`；不要在生产机临时选择“最新版”。

在切换前用运行身份做只读冒烟检查。`main:app` 应按项目真实导入路径调整：

```bash
sudo -u myapp bash -c 'cd "$1" && exec .venv/bin/python -c "from main import app; print(type(app).__name__)"' _ "$RELEASE_DIR"  # 以 myapp 身份进入 release 后验证导入
sudo -u myapp test ! -w "$RELEASE_DIR"                             # test not writable：确认运行账户不能修改发布目录
sudo -u myapp test -w /var/lib/myapp                               # test writable：确认运行账户能写持久化目录
```

导入检查出现模块错误时，先修复构建结果，不要通过给 `myapp` 增加写权限绕过问题。

首次部署还没有 `current` 时，先创建符号链接；`ln -s` 在目标已经存在时会失败，这能防止意外覆盖已有版本：

```bash
sudo -u deploy ln -s "$RELEASE_DIR" /opt/myapp/current  # link symbolic：首次部署创建 current，不强制覆盖已有目标
readlink -f /opt/myapp/current                           # read link：确认 systemd 将使用本次 release
```

## 6. 创建运行环境文件

环境文件由 `root` 管理，`myapp` 组只读。机密值应来自受控密钥系统或在服务器上安全写入，不能提交到 Git。

```bash
sudoedit /etc/myapp/myapp.env                    # sudo edit：编辑 systemd 将读取的环境文件
sudo chown root:myapp /etc/myapp/myapp.env       # change owner：root 可改，myapp 组可读
sudo chmod 640 /etc/myapp/myapp.env              # change mode：所有者读写、组只读、其他无权限
sudo -u myapp test -r /etc/myapp/myapp.env       # test readable：验证运行账户确实可读取
sudo -u myapp test ! -w /etc/myapp/myapp.env     # test not writable：验证运行账户不能篡改配置
```

`/etc/myapp/myapp.env` 示例。systemd `EnvironmentFile` 不是完整 Bash 脚本，不要在这里写命令替换或 `export`：

```ini
# 标识生产环境，具体变量名由应用定义。
APP_ENV=production

# 让 Python 日志及时写入 journal。
PYTHONUNBUFFERED=1

# 禁止运行进程尝试在只读代码目录写入 pyc 文件。
PYTHONDONTWRITEBYTECODE=1
```

数据库口令、API 密钥等真实秘密不要出现在教程、截图、`git diff` 或命令历史中。

## 7. 使用 systemd 运行纯 ASGI 应用

### 7.1 为什么这里直接使用 Uvicorn

Uvicorn 自带多 worker 进程管理，可以直接由 systemd 守护。旧教程常见的 `uvicorn.workers.UvicornWorker` 已被 Uvicorn 官方标记为弃用并计划移除，因此本教程不再使用它。

如果团队确实需要 Gunicorn 的进程管理能力，应按 Uvicorn 当前官方文档评估独立的 `uvicorn-worker` 包，并验证 Gunicorn、Uvicorn、worker 包与应用的兼容版本。普通 Gunicorn WSGI worker 不能直接替代纯 ASGI server。

### 7.2 编写 unit

```bash
sudoedit /etc/systemd/system/myapp.service  # sudo edit：创建 systemd 服务单元
```

配置内容如下。systemd 注释使用独占一行的 `#`，每条关键指令都写明目的：

```ini
[Unit]
# 在 systemctl status 中显示的服务说明。
Description=MyApp ASGI service

# 声明希望网络已联机，但应用仍需自行处理下游暂时不可用。
Wants=network-online.target
After=network-online.target

[Service]
# Uvicorn 在前台运行，systemd 直接跟踪主进程。
Type=simple

# 运行身份固定为无登录账户，绝不使用 root 或 deploy。
User=myapp
Group=myapp

# current 在每次发布时指向一个不可变 release。
WorkingDirectory=/opt/myapp/current

# 环境文件必须存在，否则启动失败，从而暴露配置缺失。
EnvironmentFile=/etc/myapp/myapp.env

# 纯 ASGI 应用直接使用 Uvicorn；只监听 loopback，两个 worker 只是起始值。
# main:app、worker 数和超时必须按项目与压测结果调整。
ExecStart=/opt/myapp/current/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips=127.0.0.1

# 仅在异常退出时重启，正常 stop 不立即拉起。
Restart=on-failure
RestartSec=5s

# 给应用处理 SIGTERM 和在途请求的时间。
KillSignal=SIGTERM
TimeoutStopSec=30s

# 创建文件时默认去掉其他用户权限。
UMask=0027

# 基础 systemd 沙箱：禁止提权，隔离临时目录，将系统目录设为只读。
NoNewPrivileges=true
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictSUIDSGID=true

# 只开放业务数据目录写入；需要上传目录时显式追加，不能开放整个 /opt。
ReadWritePaths=/var/lib/myapp

[Install]
# 让 enable 后的服务随多用户系统启动。
WantedBy=multi-user.target
```

注意：worker 数并非越多越好。先考虑 CPU 核数、每个 worker 的内存、阻塞调用、数据库连接池总量和压测结果。应用内定时任务在多 worker 下可能重复执行，应移到独立 worker、队列或 systemd timer。

### 7.3 验证并启动

```bash
sudo systemd-analyze verify /etc/systemd/system/myapp.service  # systemd analyze：静态检查 unit；同时阅读警告上下文
sudo systemctl daemon-reload                                  # daemon reload：让 systemd 重新读取 unit 文件
sudo systemctl enable --now myapp                             # enable 设置开机启动，--now 立即启动
systemctl status myapp --no-pager                             # status：查看状态、主进程和最近日志
journalctl -u myapp -n 100 --no-pager                         # journal control；-u指定 unit、-n显示最近 100 行
curl --fail --silent --show-error http://127.0.0.1:8000/health  # curl 名称含 Client for URLs / see URL；HTTP 400 及以上通常失败
ss -lntp | grep ':8000 '                                      # ss 常用助记 socket statistics；确认 8000 的监听地址和进程
```

验收输出必须证明监听地址是 `127.0.0.1:8000`，而不是 `0.0.0.0:8000` 或 `[::]:8000`。若 `ss -p` 因权限看不到进程名，可在该只读检查前加 `sudo`。

## 8. 后续发布时原子切换 `current`

后续发布在完成导入检查后替换链接：

```bash
sudo -u deploy ln -sfn "$RELEASE_DIR" /opt/myapp/current.new  # 先更新非服务入口的临时符号链接；失败不影响 current
sudo -u deploy mv -Tf /opt/myapp/current.new /opt/myapp/current # 同目录 rename 替换；GNU mv -T 把目标当普通路径
readlink -f /opt/myapp/current                                # read link；-f解析最终路径，确认指向本次发布
sudo systemctl restart myapp                                  # restart：让服务加载新 release，会产生短暂重启窗口
systemctl is-active myapp                                     # is-active：确认服务恢复 active
curl --fail --silent --show-error http://127.0.0.1:8000/health  # 验证新版本本机健康端点
```

直接对 `current` 使用 `ln -sfn` 会经历“删除旧链接、创建新链接”两步，不能严谨地称为原子替换。这里先在 `/opt/myapp` 同一目录准备 `current.new`，再以同一文件系统内的 `rename` 替换服务入口；`mv -T` 是 GNU 选项，其他系统应核对本机实现。

更高可用要求应使用多实例滚动发布、socket activation、负载均衡或编排平台；单实例 `restart` 不是零停机方案。

## 9. 配置 Nginx HTTP 反向代理

本节先建立本机 HTTP 链路，域名、HTTPS 和证书放在下一章。

```bash
sudo apt install nginx                                   # advanced package tool：安装发行版维护的 Nginx
nginx -v                                                 # version：显示实际版本，决定可用指令
sudoedit /etc/nginx/sites-available/myapp                # sudo edit：创建站点配置
```

Nginx 配置的注释必须以 `#` 开头并独占一行。下面配置不会把 8000 暴露到公网：

```nginx
server {
    # 暂时监听 HTTP；HTTPS 配置完成后再重定向。
    listen 80;
    listen [::]:80;

    # 使用实际域名替换该文档示例域名。
    server_name app.example.com;

    # 健康检查和业务请求都转发给本机 Uvicorn。
    location / {
        # 不在末尾添加 URI，因此保留原始请求路径。
        proxy_pass http://127.0.0.1:8000;

        # 显式使用 HTTP/1.1，兼容不同发行版中的 Nginx 默认值。
        proxy_http_version 1.1;

        # 把原始主机、客户端链路和协议传给应用。
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # 快速暴露上游不可连接问题，读取超时按接口性质调整。
        proxy_connect_timeout 5s;
        proxy_read_timeout 60s;
    }
}
```

应用只信任来自 `127.0.0.1` 的代理头。不要为了省事把 Uvicorn 的可信代理设为 `*`，否则客户端可能伪造 `X-Forwarded-For` 和协议信息。

启用站点并先做本机验证：

```bash
sudo ln -s /etc/nginx/sites-available/myapp /etc/nginx/sites-enabled/myapp  # link：首次启用站点；已存在时应检查而不是强行覆盖
sudo nginx -t                                                               # Nginx test：检查完整配置语法和引用文件
sudo systemctl reload nginx                                                 # reload：仅在语法检查通过后平滑加载
systemctl is-active nginx                                                   # is-active：确认 Nginx 仍为 active
curl --fail --silent --show-error -H 'Host: app.example.com' http://127.0.0.1/health  # 用 Host 头在本机验证 server 块和反向代理
ss -lntp | grep -E ':(80|8000) '                                            # 确认 80 对外监听、8000 仅 loopback 监听
```

只有本机 Nginx 链路通过后，才在云安全组和 UFW 开放 HTTP/HTTPS。具体顺序见下一章。

## 10. 发布回滚

发布前先记录当前版本：

```bash
readlink -f /opt/myapp/current                         # read link：保存当前发布的绝对路径作为回滚目标
systemctl show myapp --property=MainPID,ActiveState    # system control show：记录主进程和状态
```

如果新版本健康检查失败，立即把链接切回已知正常版本。示例旧版本路径应换成实际记录值：

```bash
export PREVIOUS_RELEASE=/opt/myapp/releases/20260801-01  # previous release：填写变更单中记录的上一版本
sudo -u deploy test -d "$PREVIOUS_RELEASE"               # test directory：确认回滚目录仍存在
sudo -u deploy ln -sfn "$PREVIOUS_RELEASE" /opt/myapp/current.new  # 先准备回滚临时链接，不触碰当前入口
sudo -u deploy mv -Tf /opt/myapp/current.new /opt/myapp/current     # 同目录原子替换 current；GNU mv 的 -T=目标非目录
sudo systemctl restart myapp                              # restart：重新从旧 release 启动
curl --fail --silent --show-error http://127.0.0.1:8000/health  # 验证旧版本本机健康状态
journalctl -u myapp -n 100 --no-pager                     # 查看回滚后的服务日志
```

数据库迁移必须单独设计向后兼容和回滚策略。代码链接能回滚，不代表破坏性数据库迁移也能自动回滚。

## 11. 502 故障的证据链

Nginx 返回 502 时，按由内到外的顺序检查：

```bash
systemctl is-active myapp                                      # 第 1 层：应用服务是否 active
journalctl -u myapp -n 100 --no-pager                          # 第 2 层：启动、导入、权限或配置是否报错
ss -lntp | grep ':8000 '                                       # 第 3 层：应用是否在预期地址监听
curl --verbose http://127.0.0.1:8000/health                    # 第 4 层：绕开 Nginx 直连上游
sudo nginx -t                                                   # 第 5 层：Nginx 配置是否有效
journalctl -u nginx -n 100 --no-pager                          # 第 6 层：Nginx 服务日志
sudo tail -n 100 /var/log/nginx/error.log                       # 第 7 层：查看 upstream connect 等代理错误
curl --verbose -H 'Host: app.example.com' http://127.0.0.1/health  # 第 8 层：经过本机 Nginx 请求
```

常见对应关系：

| 证据 | 常见原因 | 修复方向 |
| --- | --- | --- |
| `myapp` 为 failed | 导入错误、环境文件缺失、权限不足 | 先读 journal 的第一处异常 |
| 没有 8000 监听 | Uvicorn 未启动或绑定了错误端口 | 检查 `ExecStart` 与应用启动参数 |
| 直连 8000 正常，Nginx 502 | `proxy_pass` 地址错误或沙箱/网络策略限制 | 检查站点配置与 Nginx error log |
| 本机 Nginx 正常，公网失败 | 云安全组、UFW、DNS 或上游 CDN | 进入下一章分层排查 |
| 应用生成 `http://` 跳转 | 未正确处理可信代理和 `X-Forwarded-Proto` | 只信任 Nginx 来源并核对框架设置 |

## 12. 发布验收清单

- [ ] 发布目录对应固定 Git tag/commit，依赖来自已验证的锁定文件。
- [ ] 发布文件所有者为 `deploy`，`myapp` 可读但不可写。
- [ ] 环境文件属于 `root:myapp` 且权限不宽于 `640`。
- [ ] systemd unit 静态检查通过，运行身份是 `myapp`。
- [ ] Uvicorn 仅监听 `127.0.0.1:8000`。
- [ ] 本机直连健康检查和经 Nginx 的健康检查都成功。
- [ ] `journalctl` 中没有未解释的启动错误或连续重启。
- [ ] 旧 release 仍保留，回滚命令和数据库兼容性已经确认。
- [ ] 已记录发布时间、发布者、commit、验证结果和回滚目标。

## 13. 练习

1. 分别以 `deploy` 和 `myapp` 执行 `test -w`，验证谁能写 release、配置和业务数据目录。
2. 把 worker 数从 2 改为 1，完成 `daemon-reload`、重启和健康检查，并说明为什么不能只改文件不重载。
3. 故意把实验 unit 的模块路径写错，观察 `systemctl status` 与 `journalctl`，然后恢复。
4. 用 `curl` 分别测试 8000、Nginx 的 80 和错误 Host 头，解释每条请求经过哪些组件。
5. 创建第二个发布目录，切换 `current`，再回滚到旧目录；记录两次 `readlink -f` 输出。

## 14. 自测

1. 为什么 Uvicorn 不能监听 `0.0.0.0:8000`？
2. 为什么 `myapp` 不应该执行 `git pull`？
3. `daemon-reload`、`reload myapp` 和 `restart myapp` 有什么区别？
4. 为什么普通 Gunicorn WSGI worker 不适合直接运行纯 ASGI 应用？
5. 为什么代码回滚成功，不代表数据库也已回滚？

答案要点：公网入口应只有 Nginx；运行账户一旦被利用不应具有改代码能力；`daemon-reload` 重读 unit，服务是否支持自身 `reload` 取决于实现，`restart` 会重建进程；ASGI 与 WSGI 的并发与调用接口不同；数据库变化具有独立的持久化生命周期。

## 15. 官方核对入口

- [Uvicorn Deployment](https://www.uvicorn.org/deployment/)：确认多 worker、代理头和 worker 弃用信息。
- [NGINX HTTP proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)：确认 `proxy_pass`、请求头和超时语义。
- [systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)：确认 unit 生命周期和重启行为。

## 16. 本章重点

- `deploy` 发布，`myapp` 无登录运行，root 管配置。
- 不可变 release + `current` 链接让版本身份和回滚路径清晰。
- 纯 ASGI 服务可直接使用 Uvicorn 多 worker；不要继续复制弃用的 `uvicorn.workers.UvicornWorker` 示例。
- Uvicorn 只监听 loopback，Nginx 是唯一公网入口。
- 每次发布都要验证进程、端口、直连健康、代理健康、日志和回滚。
