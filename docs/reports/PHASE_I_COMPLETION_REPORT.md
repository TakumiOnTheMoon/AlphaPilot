# Phase I 完成报告（远程服务器部署准备与上线）

- **日期**：2026-12-23
- **授权**：Phase I（SSH 互信模式部署上线）；本机无 Docker（未在本地安装/启动 Docker）；部署隔离于远端独立目录与独立 Compose 项目名 `alphapilot`；未触碰服务器其他项目/反代配置/防火墙。
- **状态**：**已上线并通过冒烟验证（3 容器 healthy，4 项 HTTP 200）**。
- **凭据红线（R5）**：本报告不含任何服务器 IP、用户名、端口、密码或私钥；真实 `.env.production` 仅存服务器（权限 600），本地真实 `.env.*` 均被 `.gitignore` 忽略、未提交。

## 1. 环境变量隔离与初始化
- `.gitignore` 加固：`.env`、`.env.*`（白名单 `!.env.example`、`!.env.*.example`）、`backend/.env`、`frontend/.env.local`、`.env.deploy`、`deploy.local.*`、`*.pem`、`*.key`。
- 1:1 脱敏模板：`.env.deploy.example`、`.env.production.example`、`backend/.env.example`、`frontend/.env.example`（含现有根 `.env.example`）。
- `scripts/init_env.sh`：幂等（仅在目标缺失时从模板复制、绝不覆盖已有配置）、敏感文件 `chmod 600`、`--with-prod` 用 `openssl rand -hex 24`（Python `secrets.token_hex(24)` 兜底）生成随机 `POSTGRES_PASSWORD` 且不回显。已在临时目录验证幂等与 600 权限。
- `README.md` 新增「环境配置与敏感信息隔离」：模板↔本地配置分工表、3 步初始化、提交前安全自检命令。

## 2. 容器化与部署文件（兼容 arm64/amd64）
- `backend/Dockerfile`：`python:3.12-slim`，非 root `app` 用户，源码直接 `pip install .`（不装 `akshare` 可选依赖），健康检查 `/health`。
- `frontend/Dockerfile`：`node:20-alpine` 多阶段（deps → builder → runner），非 root `app`，`NEXT_PUBLIC_API_BASE_URL` 构建期 ARG 内联，`output: "standalone"`；修复两处构建问题：① 仓库无 `public/` → builder 内 `mkdir -p public`；② standalone server 默认用 `HOSTNAME`（容器 ID）绑定 → 显式 `ENV HOSTNAME=0.0.0.0 PORT=3000`。
- `frontend/next.config.mjs`：开启 `output: "standalone"` 并内联 `NEXT_PUBLIC_API_BASE`（`NEXT_PUBLIC_API_BASE_URL` 优先，回退默认 `http://localhost:8000`）。
- `docker-compose.prod.yml`：项目名 `alphapilot`；`postgres:16-alpine`（**无 ports 发布**，仅内网）、`backend`、`frontend` 均 `restart: unless-stopped` + 健康检查；数据卷 `alphapilot_pgdata`、网络 `alphapilot_internal`；后端/前端仅绑定 `127.0.0.1:${BACKEND_PORT:-8000}` / `127.0.0.1:${FRONTEND_PORT:-3000}`。
- `scripts/smoke_test.sh`：只读检查 `/health`、`/ready`（断言 `database_reachable=true`）、`/api/v1/market/overview`（断言 `mock_data=true`）、前端 `/`，任一非 200 即失败。
- `docs/deployment-guide.md`：首次部署、更新升级、备份（`pg_dump`/数据卷 tar）、回滚（代码回滚、`alembic downgrade -1`、恢复备份）与 Nginx/Caddy 反代片段。

## 3. 远端上线验证
| 项 | 结果 |
|----|------|
| 远端架构 / Docker | aarch64（arm64）；Docker 29.10.2；Compose v5.8.1；磁盘 ~53G、内存 11Gi/可用 ~7.5Gi |
| 端口 | `8000`/`3000` 空闲，未改动；后端绑定 `127.0.0.1:8000`、前端 `127.0.0.1:3000`、PostgreSQL 不发布端口 |
| 部署隔离 | 远端独立目录 `/opt/alphapilot/AlphaPilot`，Compose 项目 `alphapilot`（3 容器）；服务器其他项目未触碰 |
| 构建 | `docker compose -p alphapilot up -d --build` 成功（修复前端镜像两处后 EXIT=0） |
| Alembic | `alembic upgrade head` 至 `0007_backtest_realism (head)` |
| Seed | `python -m app.worker.seed_mock` 完成：securities=18、calendar=522、raw=2340、bars=2340、conflicts=1 |
| 容器健康 | `postgres` healthy、`backend` healthy、`frontend` healthy |
| `smoke_test.sh` | 全部通过：`/health` 200、`/ready` 200、`/api/v1/market/overview` 200、`frontend /` 200 |
| 凭据 | 服务器 `.env.production` 权限 600，密码为随机 48 位十六进制（未回显）；`MARKET_DATA_PROVIDER=mock` |

## 4. 反代配置片段（供后续手动添加，本次未自动修改服务器配置）

Nginx：
```nginx
location /alpha/ {
    proxy_pass http://127.0.0.1:3000/;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
location /alpha-api/ {
    proxy_pass http://127.0.0.1:8000/;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Caddy：
```caddy
alphapilot.example.com {
    handle_path /alpha-api/* { reverse_proxy 127.0.0.1:8000 }
    reverse_proxy 127.0.0.1:3000
}
```

> 前端 `NEXT_PUBLIC_API_BASE` 为**构建期内联**；确定公网 API 地址后需修改服务器 `.env.production` 的 `NEXT_PUBLIC_API_BASE_URL` 并 `up -d --build frontend` 重建。
> 后端 CORS 当前仅允许 `http://localhost:3000`/`http://127.0.0.1:3000`；若通过同域反代（前后端同源）不受影响，跨域需另行评估。

## 5. 已知风险 / 后续
- 当前仅对 `127.0.0.1` 开放，公网访问需运维手动添加反代（同一服务器上的其他反代配置未被改动）。
- 生产数据已 seed Mock 演示数据（`MARKET_DATA_PROVIDER=mock`，界面标注 Mock Data）；AKShare 仍为可选的个人研究/非商用适配器。
- 单用户本地模式，无登录/RBAC；如需公网暴露建议先评估认证与访问控制。
