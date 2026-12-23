# 部署指南（Deployment Guide）

> 规范优先级：AGENTS.md > README.md > docs/。适用于 Phase I 及之后的独立部署（Docker Compose，独立项目名 `alphapilot`）。
> **凭据红线（R5）**：真实 `.env.production` 仅存在服务器部署目录（权限 `600`），永不入库、不在日志/汇报中回显。

## 0. GitHub Actions 自动部署（`.github/workflows/deploy.yml`）

- **触发**：推送 `deploy-vX.Y.Z` 标签（推荐）或手动 `workflow_dispatch`（可指定 ref）。
- **模式**（参考 HaoGo 发布流程）：`git archive` 打包 → SSH 上传并在远端独立目录解压 → 远端 `docker compose -p alphapilot --env-file .env.production -f docker-compose.prod.yml up -d --build` 原生构建 → `alembic upgrade head` → `python -m app.worker.seed_mock` → `scripts/smoke_test.sh` → 只读隔离校验（PostgreSQL 不得发布端口）。**不使用 GHCR**。
- **并发**：`concurrency.group: alphapilot-production-release`（串行，不取消进行中的发布）。
- **Secrets（必须在 GitHub `Settings → Secrets and variables → Actions → Secrets` 配置，无默认值）**：

| Secret | 用途 |
|--------|------|
| `SERVER_HOST` | 目标服务器主机名/IP |
| `SERVER_KNOWN_HOSTS` | `ssh-keyscan -t ed25519 <host>` 输出（固定主机密钥，永不跳过校验） |
| `SSH_PRIVATE_KEY` | 专用 ed25519 部署私钥（无口令） |

- **Variables（可选，带安全默认值）**：

| Variable | 默认值 |
|----------|--------|
| `SERVER_USER` | `root` |
| `SERVER_SSH_PORT` | `22` |
| `ALPHAPILOT_REMOTE_DIR` | `/opt/alphapilot/AlphaPilot` |
| `BACKEND_BIND_PORT` | `8000` |
| `FRONTEND_BIND_PORT` | `3000` |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` |

- 远端 `.env.production` 若不存在，工作流会以随机强密码创建（`chmod 600`，不回显）；若已存在则**保留不覆盖**。`MARKET_DATA_PROVIDER` 仅接受 `mock` 或 `akshare`（保持显式配置；缺省或非法值会回落到 `mock`）。启用 `akshare` 须由用户明确授权并按 `docs/data-sources.md` §6 配置 `INSTALL_AKSHARE=true`、`AKSHARE_SYNC_ENABLED=true`、`SCHEDULER_ENABLED=true`。


# 部署指南（Deployment Guide）

> 规范优先级：AGENTS.md > README.md > docs/。适用于 Phase I 及之后的独立部署（Docker Compose，独立项目名 `alphapilot`）。
> **凭据红线（R5）**：真实 `.env.production` 仅存在服务器部署目录（权限 `600`），永不入库、不在日志/汇报中回显。

## 1. 目录与隔离

- 远端独立目录：`<DEPLOY_ROOT>/AlphaPilot`（与其他项目完全隔离）。
- Compose 项目名：`alphapilot`（`-p alphapilot`），容器 `alphapilot-postgres-1` / `alphapilot-backend-1` / `alphapilot-frontend-1`。
- 数据卷：`alphapilot_pgdata`（PostgreSQL 持久化）；网络：`alphapilot_internal`（内网）。
- **PostgreSQL 不发布端口**；后端/前端仅绑定 `127.0.0.1`（`BACKEND_PORT` 默认 8000、`FRONTEND_PORT` 默认 3000，如被占用改 `.env.production`）。
- 不修改服务器现有 Nginx/Caddy 配置、其他容器或防火墙；公网反代由运维手动添加（见文档末尾片段）。

## 2. 首次部署

```bash
# 服务器上
mkdir -p <DEPLOY_ROOT>/AlphaPilot && cd <DEPLOY_ROOT>/AlphaPilot
# 同步仓库（不含 .env.local / reference / .venv / node_modules）后：
cp .env.production.example .env.production
# 编辑 .env.production：设置强随机 POSTGRES_PASSWORD、NEXT_PUBLIC_API_BASE_URL、端口等
chmod 600 .env.production

docker compose -p alphapilot -f docker-compose.prod.yml up -d --build
docker compose -p alphapilot -f docker-compose.prod.yml ps

# 数据库迁移与幂等 Mock 种子
docker compose -p alphapilot -f docker-compose.prod.yml exec -T backend alembic -c alembic.ini upgrade head
docker compose -p alphapilot -f docker-compose.prod.yml exec -T backend python -m app.worker.seed_mock

# 只读冒烟测试
bash scripts/smoke_test.sh "$BACKEND_PORT" "$FRONTEND_PORT"
```

## 3. 更新升级

```bash
cd <DEPLOY_ROOT>/AlphaPilot
# 同步新代码后（保留 .env.production 与数据卷）
docker compose -p alphapilot -f docker-compose.prod.yml up -d --build
docker compose -p alphapilot -f docker-compose.prod.yml exec -T backend alembic -c alembic.ini upgrade head
bash scripts/smoke_test.sh "$BACKEND_PORT" "$FRONTEND_PORT"
```

- 更新前建议先备份（见 §4）；迁移失败时回滚（见 §5）。

## 4. 备份

```bash
# 逻辑备份（推荐，含权限与 schema）
cd <DEPLOY_ROOT>/AlphaPilot
docker compose -p alphapilot -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "backup-alpha-$(date +%Y%m%d-%H%M%S).sql.gz"
# 数据卷备份（需停机或一致性快照）
docker run --rm -v alphapilot_pgdata:/var/lib/postgresql/data -v "$PWD":/backup alpine \
  tar czf /backup/alphapilot_pgdata-$(date +%Y%m%d).tar.gz -C /var/lib/postgresql data
```

## 5. 回滚

```bash
cd <DEPLOY_ROOT>/AlphaPilot
# 1) 代码回滚到上一个提交（保留 .env.production）
git log --oneline -5 && git checkout <prev_commit>
# 2) 数据库回滚：仅在迁移需回退时执行（先备份！）
docker compose -p alphapilot -f docker-compose.prod.yml exec -T backend alembic -c alembic.ini downgrade -1
# 3) 重建并验证
docker compose -p alphapilot -f docker-compose.prod.yml up -d --build
bash scripts/smoke_test.sh "$BACKEND_PORT" "$FRONTEND_PORT"
```

- 恢复逻辑备份：
  `gunzip -c backup-alpha-*.sql.gz | docker compose -p alphapilot -f docker-compose.prod.yml exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"`

## 6. 反向代理（需运维手动添加，脚本不自动修改服务器配置）

Nginx（示例）：

```nginx
location /alpha/ {
    proxy_pass http://127.0.0.1:3000/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
# 后端 API（供前端 NEXT_PUBLIC_API_BASE_URL 指向 https://<your-domain>/alpha-api）
location /alpha-api/ {
    proxy_pass http://127.0.0.1:8000/;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Caddy（示例）：

```caddy
alphapilot.example.com {
    handle_path /alpha-api/* {
        reverse_proxy 127.0.0.1:8000
    }
    reverse_proxy 127.0.0.1:3000
}
```

> 前端 `NEXT_PUBLIC_API_BASE_URL` 为**构建期内联**：确定公网 API 地址后修改 `.env.production` 并执行 `up -d --build` 重建前端镜像。
> CORS：`backend/app/main.py` 当前允许 `http://localhost:3000` / `http://127.0.0.1:3000`；若通过同域反代（前后端同域）则不受影响，若跨域需由运维决定是否调整允许来源。
