# A07 交付报告 — 信号矩阵轻量 TTL 缓存 & `Cache-Control` 对齐

> 规范：`AGENTS.md` §6.1；Commit `refactor(A07): add TTL cache and explicit execution_mode for signal endpoints`。
> 基线：`cd56270`（F08）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 轻量进程内 TTL 缓存
- 新增 `backend/app/services/signal_cache.py`：`get_cached_signal` / `set_cached_signal` / `signal_cache_key` / `clear_signal_cache`，默认 30s TTL，使用 `time.monotonic()` + 线程锁，无重依赖。
- key 包含 `kind` + `symbol(s)` + `execution_mode`（矩阵另含 `tag`），确保 `stateless` 与 `stateful_event` 结果隔离；仅缓存 200 成功响应，测试通过 `clear_signal_cache()` 清理。

### 2. 口径字段显式化与缓存头对齐
- `signals/latest` 新增 `execution_mode` 查询参数（默认 `stateless`）与响应字段 `execution_mode`、`methodology_note`（简短中文口径说明）。
- `services/cache_headers.py`：`/research/{symbol}/signals/latest` 归入 `private, max-age=15`；`/research/signals/matrix/export.csv` 显式归入 `no-store`（与所有 `.csv` 一致），矩阵 JSON 端点复用短 TTL 缓存。

### 3. 测试与验证
- `backend/tests/test_signal_cache.py`：纯缓存命中/过期/清理/口径 key 隔离；实接口缓存头断言、缓存命中调用计数、`execution_mode`/`methodology_note` 验证。

## 影响与边界
- 默认基线不变；仅进程内缓存，多实例部署不共享（短 TTL 可接受）；未触碰账本与迁移。
