# 02 Python 应用部署：Nginx + systemd

## 架构与概念

典型单机架构：公网请求 → Nginx（80/443、静态文件、反向代理）→ 仅本机监听的 Gunicorn/Uvicorn（例如 127.0.0.1:8000）→ 数据库/缓存。Nginx 不等于应用服务器；systemd 负责应用进程生命周期。

```text
Internet → Nginx :443 → 127.0.0.1:8000 Gunicorn/Uvicorn → DB/Redis
```

## 部署步骤（以测试应用为例）

```bash
sudo mkdir -p /opt/myapp
sudo chown deploy:deploy /opt/myapp
sudo -u deploy git clone <你的仓库地址> /opt/myapp/current
sudo -u deploy python3 -m venv /opt/myapp/venv
sudo -u deploy /opt/myapp/venv/bin/pip install -r /opt/myapp/current/requirements.txt
```

生产依赖应锁定版本；真实部署使用指定 Git tag/commit，而不是无条件拉取某个会变动的分支。

## systemd 服务示例

```ini
[Service]
User=deploy
Group=deploy
WorkingDirectory=/opt/myapp/current
EnvironmentFile=/etc/myapp/myapp.env
ExecStart=/opt/myapp/venv/bin/gunicorn main:app --workers 2 --worker-class uvicorn.workers.UvicornWorker --bind 127.0.0.1:8000
Restart=on-failure
```

环境文件应由 root 管理、权限收紧，且不提交到 Git；服务启动前用 `systemd-analyze verify`，启动后用 `journalctl -u myapp` 看日志。

## Nginx 反向代理示例

```nginx
server {
    listen 80;
    server_name example.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

每次变更先：`sudo nginx -t`；再：`sudo systemctl reload nginx`。如果应用框架需要识别真实 HTTPS 协议与客户端 IP，应阅读框架/代理的可信代理配置，不能盲目信任任意 `X-Forwarded-For`。

## 发布验收

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsSI http://127.0.0.1/
systemctl is-active myapp nginx
sudo ss -ltnp | grep -E ':(80|443|8000)'
```

检查 8000 是否只绑定 `127.0.0.1`，对外只由 Nginx 暴露。HTTPS 证书申请和自动续期应在域名解析完成后按 Certbot/Nginx 官方指南验证。

## 本节重点

- 应用使用普通用户、绑定 loopback；Nginx 作为唯一公网入口。
- 每次发布都必须有健康检查、日志检查和明确回滚版本。
