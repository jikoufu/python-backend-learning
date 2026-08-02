# 02 systemd 服务与 journal

## 概念：systemd 做什么

systemd 是多数现代 Linux 的服务管理器，负责启动依赖、重启策略、开机自启和集中日志。它的服务配置称为 unit，常见位置为 `/etc/systemd/system/*.service`。

## 高频操作

```bash
systemctl status nginx
sudo systemctl start nginx
sudo systemctl stop nginx
sudo systemctl restart nginx
sudo systemctl reload nginx    # 程序支持时仅重载配置
sudo systemctl enable nginx    # 开机自启
sudo systemctl is-active nginx # 适合脚本判断
```

`enable` 只设置开机启动，不会立即启动；`start` 只立即启动，不代表开机自启。

## 一个安全的 Python 服务例子

```ini
# /etc/systemd/system/demo-http.service
[Unit]
Description=Demo HTTP Server
After=network.target

[Service]
Type=simple
User=deploy
Group=deploy
WorkingDirectory=/opt/demo-http
ExecStart=/usr/bin/python3 -m http.server 8000
Restart=on-failure
RestartSec=3
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

加载和验证：

```bash
sudo systemd-analyze verify /etc/systemd/system/demo-http.service
sudo systemctl daemon-reload
sudo systemctl enable --now demo-http
systemctl status demo-http --no-pager
```

`ExecStart` 不经过 Shell；不要写 `|`、`>`、`$HOME` 等 Shell 语法。复杂逻辑放入经测试的脚本，并在 `ExecStart` 中写绝对路径。

## journalctl：服务日志的第一入口

```bash
journalctl -u demo-http -n 100 --no-pager
journalctl -u demo-http -f
journalctl -u demo-http --since '2026-08-02 09:00'
journalctl -p err..alert -b
```

排错顺序建议：`systemctl status` → `journalctl -u 服务名 -n 100` → 配置语法检查 → 检查用户、路径、端口和依赖。

## 动手练习

1. 用 `systemctl list-units --type=service --state=running` 查看运行服务。
2. 为自己的测试服务编写 unit，先运行 `systemd-analyze verify`。
3. 故意把 `WorkingDirectory` 写错，观察 journal 日志，再修复。

## 本节重点

- 服务文件变更后必须 `daemon-reload`。
- `status` 看摘要，`journalctl -u` 看具体报错。
