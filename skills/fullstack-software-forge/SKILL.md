---
name: fullstack-software-forge
description: Execution protocol for polyglot Web/API (TS/React/Next/Vite, Python/FastAPI, Java/Spring Boot, Rust/Go), C++ FFI, Windows desktop IPC (Electron, Tauri v2, Qt 6, WinUI 3, JavaFX, UIA3, Named Pipes), tri-topology DBs (PG/Redis, SQLite WAL, Edge), OWASP 2025 AppSec, and tiered gates. Use `deep-refactor-horizon` for 3+ module refactors or parallel subagents.
---

# Full-Stack, Polyglot & Desktop Engineering Forge

Ship contract-first, zero-trust, crash-resilient software across Cloud, Edge, and Local Windows Workstations with zero stubs.

## 0. Ground & Route
Run `doc-sniffer` (`probe-local.js project "."` or `app "<dir>"`) first on version-sensitive stacks, then load **only** the matching reference:

| Domain | Reference |
| :--- | :--- |
| API/gRPC/SSE, React 19/Next 15-16/Vite/Tailwind v4, FastAPI, Spring Boot 3-4, Rust/Go, C++ FFI | [01-polyglot-contracts](references/01-polyglot-contracts-and-web.md) |
| Electron, Tauri v2, Qt 6, WinUI 3, JavaFX, UIA3, Named Pipes, Python/C++/GPU workers | [02-desktop-ipc](references/02-desktop-ipc-and-workstation.md) |
| Cloud PG 17/18 + Redis, migrations, Local SQLite WAL, Edge (Workers/D1/Vercel), Docker/Proxies | [03-persistence-ops](references/03-persistence-concurrency-ops.md) |
| OWASP 2025 (A01-A10), BOLA/SSRF, localhost/DNS-rebinding, supply chain, PII redaction, RBAC | [04-appsec-owasp2025](references/04-appsec-owasp2025-compliance.md) |
| Tiered tests, cross-language/FFI golden tests, security negatives, Playwright, OpenTelemetry | [05-testing-otel](references/05-testing-observability-gates.md) |

## 1. Architecture Invariants
- **Contract-First**: Lock OpenAPI 3.1 / Zod / Pydantic v2 / Protobuf / C ABI schemas first; emit RFC 9457 `application/problem+json`, cursor pagination, `Idempotency-Key`, `ETag`/`If-Match`, and framework-free domain logic.
- **UI & Native Isolation**: Keep IO and Python/C++/GPU compute off UI/event threads; enforce C ABI ownership, GIL release, bounds checks, and cancellation.
- **Tri-Topology Persistence**:
  - *Cloud PG/Redis*: Expand-backfill-contract migrations, `lock_timeout`, `CREATE INDEX CONCURRENTLY`, Outbox + `SKIP LOCKED`.
  - *Local Workstation*: SQLite `WAL` + `busy_timeout` + single-writer queue + atomic writes; Windows Job Object (`KILL_ON_JOB_CLOSE`) to reap workers.
  - *Edge*: Stateless HTTP/driver adapters; no TCP pools or in-memory locks.

## 2. P0 AppSec Hard-Blockers (OWASP 2025)
- **AuthZ & Input**: Server-side tenant/object ownership (BOLA/BFLA), DTO allowlists (BOPLA), post-DNS SSRF IP filter, `realpath` root containment.
- **Desktop & Localhost**: Electron (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, narrow preload); Tauri v2 scoped capabilities; `127.0.0.1` / DACL Named Pipes + stdin session bearer token + strict `Host`/`Origin` check.
- **Supply Chain & Fail-Closed**: Pinned lockfiles/image digests, OS secret vaults (DPAPI/Keychain), PII redaction before logs/OTel, fail-closed errors (zero stack/SQL leaks).

## 3. Tiered Gate & Handoff
- **L1/L2 Mandatory**: Typecheck + unit + contract/FFI + real-DB migration roundtrip + negative security tests (`401`/`403`/`400`/`409`/traversal) + preflight:
  `node "<skill_dir>/scripts/fullstack-preflight.mjs" --root "."`
- **L3 Selective**: Playwright / `browser` only on material UI changes (zero `waitForTimeout`).
- **Handoff**: Switch to `deep-refactor-horizon` for 3+ module refactors, schema waves, or parallel subagents; obey the 4-edit circuit breaker.
