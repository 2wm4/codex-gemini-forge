# Tiered Test Pyramid, Cross-Language Gates & Observability

Verification must prove real behavior across boundaries without slowing local iteration or degenerating into coverage theater. Run the narrowest authoritative gate at every checkpoint, escalating to heavier tiers only when the blast radius demands it.

---

## 1. Practical Tiered Verification Matrix

| Gate | Trigger | Mandatory Checks | Target Budget |
| :--- | :--- | :--- | :--- |
| **L1 Fast Gate** | Every edit / before claiming done | Typecheck (`tsc --noEmit` / `pyright` / `mvn test-compile` / `cargo check`), lint, fast pure unit tests, cross-language schema/contract diff, C++ FFI boundary golden tests, and `fullstack-preflight.mjs` static security/contract scan. | `< 30 s` |
| **L2 Integration & Security Gate** | Any DB, API, IPC, Auth, or worker change | Real-DB migration roundtrip (PostgreSQL container or real SQLite WAL file), idempotency/concurrency race tests, IPC/Named Pipe framing tests, and mandatory **Security Negative Suite**. | `15 - 90 s` |
| **L3 Selective UI / E2E Gate** | Material Web/Desktop UI layout, interactive flows, or suspected runtime/console bugs | Playwright (`@playwright/test`) or desktop E2E on critical user journeys + security header/cookie/RBAC assertions + zero uncaught console/page errors. Skip for pure backend/C++ refactors. | `30 - 180 s` |

---

## 2. Mandatory Test Categories (Zero Shortcuts)

### 2.1 Cross-Language Contract & C++ FFI Golden Tests
- **OpenAPI / Protobuf / JSON-Schema Parity**: Run automated contract validation confirming backend responses (including RFC 9457 error shapes) match the published schema and breaking-change diffing (`oasdiff` / `buf breaking`) rejects removed fields or tightened types on `/v1`.
- **C++ FFI Boundary Suite**: Test every exported native function against:
  - Normal deterministic golden fixtures (exact numerical tolerance / hash parity).
  - Edge & adversarial inputs: `nullptr`/empty slices, zero-length buffers, buffer-too-small retry path, `INT_MAX` overflow lengths, NaN/Inf floats, invalid UTF-8, and mid-run cancellation flag.
  - Memory/UB sanity in CI builds (`ASan` / `UBSan` on Linux/clang or `/fsanitize=address` on MSVC) to catch leaks and out-of-bounds reads before shipping.

### 2.2 Real-DB Migration & Concurrency Roundtrips
- Never mock the database to test SQL queries or migrations.
- **PostgreSQL**: Spin up a real ephemeral Postgres (Testcontainers or local test instance), run migrations from scratch AND from `N-1 -> N` with seeded rows, verify constraint/index creation, and test concurrent idempotency / `FOR UPDATE SKIP LOCKED` workers under `Promise.all` / `asyncio.gather`.
- **Local SQLite**: Test against an actual disk file (not `:memory:`) with `WAL` enabled, verifying concurrent reader + serialized writer behavior, pre-migration `.bak` snapshot, and crash-recovery reopen.

### 2.3 Security Negative Suite (Required for Every Protected Endpoint/IPC)
Every auth-protected API route or desktop IPC command must have automated negative tests proving rejection:
1. `401 Unauthorized`: Missing, malformed, expired, or wrong-algorithm (`alg: none` / wrong issuer) token.
2. `403 Forbidden` (BOLA/BFLA): Valid User A token attempting to read/mutate User B / Tenant B resource ID, or standard user calling admin route.
3. `400 / 422`: Unknown extra fields (mass-assignment BOPLA), oversized payload, invalid enum/cursor.
4. `409 / 412`: Duplicate `Idempotency-Key` with mismatched payload (`422`) or stale `If-Match` ETag (`412`).
5. **Path Traversal & SSRF**: IPC/file endpoints reject `../../etc/passwd`, `..\Windows\win.ini`, symlink escape, and `file://` / `http://169.254.169.254/` URLs.
6. **Fail-Closed Check**: Simulate auth/policy dependency error and assert `403`/`503` (never `200`) with zero stack-trace strings (`at `, `Traceback`, `SQLSTATE`) in the body.

### 2.4 Anti-Flake Playwright Standards (L3)
- Use semantic accessibility locators (`getByRole`, `getByLabel`, `getByTestId`), never brittle CSS nth-child or XPath chains.
- NEVER insert blind `page.waitForTimeout(...)` / `sleep`; wait on deterministic network responses or locator assertions (`expect(locator).toBeVisible()`).
- Fail tests automatically on any unexpected `pageerror` or `console.error`.
- Include a Playwright security smoke check verifying `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `HttpOnly`/`SameSite` auth cookies, and unauthenticated redirect/401 on protected routes.
- Enable `trace: 'on-first-retry'` for instant post-mortem debugging without slowing green runs.

### 2.5 Anti-Metric-Theater Rules
- Never ship mocked auth, stubbed persistence, `.skip` on failing tests, or tautological tests asserting mock return values.
- Fix root causes instead of loosening assertions or weakening schemas to turn CI green.

---

## 3. OpenTelemetry Observability & Security Telemetry

Instrument every backend service and worker with unified **Traces, Metrics, and Structured Logs**:
- **Distributed Context Propagation**: Propagate W3C `traceparent` / `tracestate` across HTTP headers, gRPC metadata, queue messages (Outbox payload), Named Pipe/IPC frames, and into C++ worker span scopes so one `trace_id` correlates UI click -> API -> DB -> C++ kernel.
- **RED / USE Golden Metrics**:
  - Services: **R**ate (req/s), **E**rrors (5xx / RFC 9457 error `code`), **D**uration (p50/p95/p99 histograms).
  - Workers/Resources: **U**tilization (CPU/VRAM/pool active), **S**aturation (queue depth/wait time), **E**rrors (OOM/crash restarts).
- **Cardinality Hygiene**: Never place unbounded IDs (`user_id`, `request_id`, raw URL paths with IDs) in Prometheus/OTel metric labels—use route templates (`/v1/orders/:id`) and keep IDs in structured logs/traces only.
- **Security Alerting Signals (OWASP A09)**: Emit dedicated counters for `auth.login.failed`, `authz.denied` (403), `ratelimit.triggered` (429), and `ipc.origin_rejected`, scrubbed by the central PII redaction processor.

---

## 4. Zero-Dependency Preflight CLI Gate

Run before completing any feature or PR:
```powershell
node "<skill_dir>/scripts/fullstack-preflight.mjs" --root "."
# Strict mode (fail on WARN too) / JSON output / built-in integrity check:
node "<skill_dir>/scripts/fullstack-preflight.mjs" --root "." --strict --json
node "<skill_dir>/scripts/fullstack-preflight.mjs" --self-test
```
Exit codes: `0` = PASS, `1` = P0 `BLOCK` findings, `2` = `WARN` findings under `--strict` or CLI error.
