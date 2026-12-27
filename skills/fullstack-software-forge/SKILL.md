---
name: fullstack-software-forge
description: Execution protocol for full-stack Web applications, desktop clients (Qt/Electron/Tauri/WinUI/IPC), backend APIs, database schemas/migrations, security hardening, and automated test pyramids. Load when designing or building production software features, APIs, databases, or desktop apps; use deep-refactor-horizon for cross-module refactors.
---

# Full-Stack & Desktop Software Engineering Forge

Build production-grade Web, backend, CLI, and desktop software with contract-first architecture, safe data migrations, defense-in-depth security, and proportional automated testing.

## 1. Ground the Stack & Lock Contracts First
1. **Verify Reality**: Run `doc-sniffer` (`probe-local.js project "."`, or `app` for desktop IPC) on unfamiliar/version-sensitive stacks so APIs, ORM syntax, and framework conventions match installed versions.
2. **Contract-First Boundaries**: Define schemas and interfaces before wiring UI or business logic:
   - **API / IPC**: Typed request/response contracts (OpenAPI, TypeScript/Zod, Pydantic, Protobuf, Tauri/Qt IPC commands) with explicit error codes, pagination, and versioning.
   - **State & Persistence**: Normalized DB schema, indexes, foreign keys, and clear ownership of server state vs client state.
   - **Module Separation**: Keep domain/business rules pure and decoupled from HTTP/UI/framework glue so they are unit-testable without booting servers or GUIs.

## 2. Database, Concurrency & Reliability Discipline
- **Safe Migrations**: Prefer additive, backward-compatible migrations (expand -> backfill -> contract); never run destructive drops/renames on live data without explicit confirmation and rollback plan.
- **Query & Transaction Hygiene**: Use parameterized queries/ORM bindings strictly; wrap multi-step state mutations in explicit transactions; enforce idempotency keys for retries/webhooks; eliminate N+1 queries and unbounded `SELECT *` fetches.
- **Resilience**: Set explicit timeouts, bounded retries with backoff, structured error propagation (never swallow exceptions silently), and clean resource/connection disposal.

## 3. Security & Desktop Client Hardening
- **Trust Boundaries**: Validate & sanitize all external inputs at the boundary; enforce authentication and object-level authorization (RBAC/ABAC) server-side—never rely on client UI hiding.
- **Web Defenses**: Prevent SQLi, XSS, CSRF, SSRF, path traversal, and insecure deserialization; enforce strict CORS, secure cookies, and rate limiting on sensitive endpoints.
- **Desktop IPC Hygiene (Electron / Tauri / Qt / WinUI)**:
  - Electron: enforce `contextIsolation: true`, `nodeIntegration: false`, narrow `preload` bridge; never expose raw `ipcRenderer` or arbitrary shell execution to untrusted web content.
  - Tauri / Qt: expose minimal allowlisted commands, validate filesystem paths against root traversal, and isolate heavy CPU/IO work off the UI main thread.
- **Secrets**: Never hardcode tokens/keys in source or logs; load via environment/OS secret store.

## 4. Test Pyramid & Verification
- **Unit (Fast, Deterministic)**: Pure domain logic, validators, state transitions, edge cases.
- **Integration / Contract**: Real DB/migration round-trips (SQLite/test container), API/IPC schema compliance, auth failure paths (401/403/400/409).
- **E2E / Visual (L3 Selective)**: Run `typecheck` + build + targeted tests (L1) every time; invoke `browser` only when verifying material Web UI layout, interactive flows, or suspected runtime/console errors.
- **No Stubs**: Never ship mocked auth, fake error handlers, or `TODO` persistence layers as finished features.
