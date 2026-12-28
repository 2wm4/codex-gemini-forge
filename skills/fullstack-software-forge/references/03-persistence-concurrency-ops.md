# Tri-Topology Persistence, Concurrency & Deployment Ops

This team operates across three distinct runtime topologies: **Cloud (PostgreSQL 17/18 + Redis on Docker Compose/K8s)**, **Local Workstation (SQLite WAL + File Workspace)**, and **Serverless/Edge (Cloudflare Workers/D1/Vercel)**. Never apply one topology's locking or pooling assumptions to another.

---

## 1. Topology Decision & Connection Matrix

| Dimension | Cloud (PG 17/18 + Redis) | Local Workstation (SQLite) | Serverless / Edge (Workers/D1/Vercel) |
| :--- | :--- | :--- | :--- |
| **Connection Model** | Bounded app pool + PgBouncer (transaction mode); explicit `connect_timeout` & `idle_timeout`. | Single process or single-writer serialized queue; `WAL` mode for concurrent readers. | HTTP/WebSocket stateless driver adapters (Neon/Hyperdrive/D1); zero persistent TCP pools. |
| **Locking / Coordination** | Row locks (`FOR UPDATE SKIP LOCKED`), advisory locks, or Redis Lua fencing tokens. | `BEGIN IMMEDIATE` for writes + `busy_timeout = 5000`; OS file lock (`LockFileEx`) for workspace ownership. | Optimistic CAS (`WHERE version = $1`) or Durable Objects / Redis atomic ops; zero in-memory mutexes. |
| **Migrations** | Online expand-backfill-contract with `lock_timeout`. | Versioned `PRAGMA user_version` / bundled SQL migrations run on app startup after pre-migration `.bak` snapshot. | Backward-compatible CI pre-deploy migration step before rolling Edge code. |

---

## 2. Cloud PostgreSQL Zero-Downtime Migrations & ORM Hygiene

### 2.1 Expand -> Backfill -> Contract Protocol
Never execute destructive `DROP TABLE`, `DROP COLUMN`, `TRUNCATE`, or `ALTER COLUMN ... TYPE` in a live release without an explicit multi-phase rollout and verified rollback script:
1. **Expand**: Add nullable column / new table / dual-write trigger. Set `SET lock_timeout = '2s'; SET statement_timeout = '30s';` at migration top so a blocked `ACCESS EXCLUSIVE` lock fails fast instead of queuing all production queries.
2. **Online Indexes & Constraints**:
   - Always use `CREATE INDEX CONCURRENTLY IF NOT EXISTS ...` (run outside an explicit `BEGIN`/`COMMIT` transaction block).
   - Add foreign keys and `CHECK` constraints as `NOT VALID`, then run `ALTER TABLE ... VALIDATE CONSTRAINT ...` (`SHARE UPDATE EXCLUSIVE` lock—does not block reads/writes).
3. **Backfill**: Run idempotent, resumable keyset batches (e.g., 1,000 rows/tx with short sleep/throttle) to avoid WAL spikes and autovacuum starvation.
4. **Contract**: Only drop old columns/tables in a subsequent deploy after all running instances stop reading them.

### 2.2 2025-2026 ORM & Query Invariants
- **Prisma 6/7**: Verify `prisma.config.ts` and driver adapters (`@prisma/adapter-pg`, `@prisma/adapter-d1`) for Edge/serverless; set `pgbouncer=true` when behind PgBouncer transaction pooling.
- **Drizzle ORM**: Pin dialect imports (`drizzle-orm/pg-core`, `sqlite-core`), generate auditable SQL via `drizzle-kit generate` + `migrate` (avoid `drizzle-kit push` in production).
- **SQLAlchemy 2.x + Alembic**: Use `AsyncSession` (`expire_on_commit=False`), `Mapped[T]` + `mapped_column()`, `select(...)` (never legacy `Query`), and explicit eager loading (`selectinload`/`joinedload`) to kill N+1 queries.
- **Universal Query Rules**: Parameterize 100% of queries (zero string interpolation); never issue unbounded `SELECT *` on user-facing lists; inspect `EXPLAIN (ANALYZE, BUFFERS)` on hot paths and verify `pgvector` index operator classes (`hnsw` + `vector_cosine_ops` / `halfvec`) match query operators.

---

## 3. Local Workstation SQLite Production Baseline

Execute these pragmas on EVERY SQLite connection immediately upon open:
```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
PRAGMA temp_store = MEMORY;
PRAGMA cache_size = -32000; -- ~32 MB page cache
```
- **Single-Writer Serialization**: Route all write transactions through one dedicated writer queue/actor using `BEGIN IMMEDIATE` so concurrent writers never trigger mid-transaction `SQLITE_BUSY` deadlocks that bypass `busy_timeout`.
- **Safe Backup & Compaction**: Never copy a live `.db` file with `fs.copyFile` while `-wal` is active; use SQLite `VACUUM INTO 'backup.db'` or the online backup API. Run `PRAGMA wal_checkpoint(TRUNCATE)` on clean shutdown and `PRAGMA optimize` periodically.
- **Crash-Safe Startup Upgrade**: Before running schema migrations on a user's workstation DB, snapshot via `VACUUM INTO` to `<db>.pre-v<N>.bak` so failed upgrades auto-recover cleanly.

---

## 4. Distributed Reliability, Concurrency & Outbox

- **Transactional Outbox**: Whenever a DB write must trigger a queue event, webhook, email, or external API call, insert into an `outbox_events` table in the SAME DB transaction. A background relay polls `SELECT ... FROM outbox_events WHERE processed_at IS NULL ORDER BY id LIMIT 50 FOR UPDATE SKIP LOCKED`, publishes with an idempotency key, and marks processed.
- **Bounded Retries + Full Jitter**: Retry ONLY transient failures (`429`, `502`/`503`/`504`, network reset, serialization failure `40001`), capped at `<= 3-5` attempts with exponential backoff + full jitter and total deadline budget. Never retry `400`/`401`/`403`/`404`/`422`.
- **Circuit Breakers & Bulkheads**: Wrap external APIs and local GPU/C++ worker pools in bounded semaphores (bulkheads) + circuit breakers (open after N consecutive failures, half-open probe) so one slow dependency cannot exhaust threads/connections.
- **Explicit Timeouts Everywhere**: Every HTTP client, DB query, Redis call, IPC invoke, and subprocess run must specify connect + read/total deadlines; propagate remaining deadline budget across downstream hops.
- **Cache Failure Defenses**: Guard **Penetration** (edge validation + short negative cache/Bloom), **Breakdown** (`singleflight` coalescing + short mutex + PER), and **Avalanche** (`+-15–20%` TTL jitter + L1 LRU fallback); use Cache-Aside (`commit DB -> delete cache`).

---

## 5. Containers, Streaming Proxies & Graceful Drain

- **Docker / Compose v2 Hygiene**:
  - Use Compose v2 (`docker compose`, omit obsolete top-level `version:`).
  - Multi-stage builds with pinned base image tags or `@sha256:` digests (never `:latest` in production); drop root via explicit non-root `USER appuser`; mount read-only rootfs (`read_only: true`) where feasible; ship minimal `.dockerignore` excluding `.env`, `.git`, `node_modules`, build artifacts.
  - Define container `HEALTHCHECK` separating liveness (`/healthz` — process alive, no external DB checks) from readiness (`/readyz` — DB/Redis/worker reachable). On K8s enforce `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, `startupProbe`, and canary SLO rollouts (`5%->25%->100%`).
- **Reverse Proxy Streaming (Nginx / Caddy)**:
  - **SSE / AI Token Streaming**: Nginx MUST set `proxy_http_version 1.1;`, `proxy_buffering off;`, `proxy_cache off;`, `chunked_transfer_encoding on;`, and `X-Accel-Buffering: no` header; Caddy sets `flush_interval -1`.
  - **WebSockets**: Nginx MUST set `Upgrade $http_upgrade; Connection $connection_upgrade;` and raise `proxy_read_timeout` to match server heartbeat cadence.
  - Always forward `Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto` and configure the backend's trusted proxy hop count so client IP spoofing cannot bypass rate limiters.
- **Graceful Shutdown Sequence (`SIGTERM` / `SIGINT`)**:
  1. Mark `/readyz` unhealthy and wait brief LB propagation grace (2-5s in K8s/cloud).
  2. Stop accepting new HTTP/IPC connections; drain in-flight requests up to hard grace timeout (e.g., 25s).
  3. Flush telemetry/audit queues, close DB/Redis pools, checkpoint SQLite WAL, and terminate Windows Job Object workers.
- **Pre-Flight Config Validation**: Run `docker compose config`, `nginx -t`, `caddy validate`, or `kubectl apply --dry-run=client` before shipping deployment changes.
