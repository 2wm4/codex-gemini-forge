# Polyglot API Contracts, Modern Web Stacks & C++ FFI Bridges

Lock every cross-boundary schema before writing handlers, UI views, or native bindings. Prioritize machine-checked contracts over informal conventions across TypeScript, Python, Java, Rust, Go, and C++.

---

## 1. Wire Contract Standards (HTTP / gRPC / Streaming)

### 1.1 RFC 9457 Problem Details (Mandatory Error Envelope)
All HTTP APIs return `Content-Type: application/problem+json` on `4xx`/`5xx`. Never expose raw stack traces, SQL states, file paths, or library versions (OWASP A10:2025).

```json
{
  "type": "https://api.internal/errors/idempotency-conflict",
  "title": "Idempotency Conflict",
  "status": 422,
  "detail": "Idempotency-Key was reused with a different request payload.",
  "instance": "/v1/orders",
  "code": "ERR_IDEMPOTENCY_MISMATCH",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736"
}
```

### 1.2 Mutation Safety, Pagination & Versioning
- **Idempotency Keys**: All non-idempotent `POST` mutations accept `Idempotency-Key` (UUIDv7/v4). Persist `(tenant_id, key, payload_sha256, status, response_status, response_body, expires_at)` inside the same transaction or pre-commit lock:
  - Same key + same hash + `SUCCEEDED` -> replay cached response.
  - Same key + same hash + `IN_PROGRESS` -> return `409 Conflict` (`Retry-After: 1`).
  - Same key + different hash -> return `422 Unprocessable Content`.
- **Optimistic Concurrency**: Expose monotonic `version` or strong `ETag`; require `If-Match` on `PUT`/`PATCH` and reject stale updates with `412 Precondition Failed`.
- **Keyset (Cursor) Pagination**: Default to opaque base64url cursors `(created_at, id)` with hard `limit <= 100` cap. Avoid deep `OFFSET` scans on tables exceeding 10k rows.
- **Additive Evolution**: Only add optional fields or new endpoints within `/v1`; breaking removals/renames or semantic shifts require `/v2` or new Protobuf field numbers (never reuse deprecated Protobuf tags).
- **Streaming Framing (SSE / WebSocket)**: Always include monotonic event `id`, typed `event` discriminator, server heartbeat (`: ping` every 15-25s), explicit max frame/message byte limit, and client resume (`Last-Event-ID`).

---

## 2. 2025-2026 Framework Breaking-Change Matrix

Verify exact versions via `doc-sniffer` before coding, then enforce these modern baselines:

| Stack | 2025-2026 Mandatory Pattern | Legacy Footgun to Reject |
| :--- | :--- | :--- |
| **React 19** | Pass `ref` directly as a prop; use `useActionState`, `useOptimistic`, `<Context value={...}>`; keep components pure for React Compiler. | `forwardRef`, `defaultProps`/`propTypes` on function components, `useFormState`, `<Context.Provider>`, impure render mutations. |
| **Next.js 15 / 16** | `await params`, `await searchParams`, `await cookies()`, `await headers()`; explicit cache opt-in (`use cache` / `revalidateTag`); Node runtime `proxy.ts` (v16); external ESLint/Biome CLI. | Sync `params.id`, implicit `fetch` caching assumptions, relying on removed `next lint`, leaking server-only secrets into `'use client'` modules. |
| **Vite 6+ & Tailwind v4** | CSS-first `@import "tailwindcss";` + `@theme { ... }` + `@tailwindcss/postcss` or `@tailwindcss/vite`; Vite Environment API for SSR/Edge splits. | Legacy `tailwind.config.js` + `@tailwind base/components/utilities` in v4 projects; unguarded `process.env` in client bundles. |
| **Python FastAPI + Pydantic v2** | Async `lifespan` context manager; `model_validate` / `model_dump` / `ConfigDict(extra="forbid")`; `Annotated[Dep, Depends(...)]`; offload sync CPU work via `anyio.to_thread.run_sync` or worker pool. | Deprecated `@app.on_event("startup")`, Pydantic v1 `.dict()`/`.parse_obj()`, calling blocking requests/ORM/C++ loops directly inside `async def`. |
| **Java 21+ / Spring Boot 3.4-4** | `jakarta.*` namespaces exclusively; Spring Security 6+ `SecurityFilterChain` `@Bean` + Lambda DSL (`authorizeHttpRequests`, `requestMatchers`); `RestClient` / `WebClient`; virtual threads (`spring.threads.virtual.enabled=true`) with pinned-monitor awareness. | `javax.servlet`/`javax.persistence`, `WebSecurityConfigurerAdapter`, `antMatchers`, `synchronized` blocks holding virtual threads across blocking IO. |
| **Rust / Go Services** | Explicit `context.Context` / `tokio::select!` cancellation and deadlines; typed error enums (`thiserror`/`anyhow` at boundary only); bounded channels (`mpsc::channel(N)`). | Unbounded channels causing OOM under backpressure; detached goroutines/tasks without shutdown `WaitGroup`/`JoinSet`; `unwrap()` on untrusted input. |

---

## 3. Clean Module Boundaries & Polyglot Codegen
- **Single Source of Truth**: Generate TS types from OpenAPI (`openapi-typescript`), Pydantic/Rust/Go structs from JSON Schema or `.proto` (`buf` + `prost`/`ts-proto`), or share Zod schemas in a TS monorepo (`packages/contracts`). Never hand-sync duplicated DTOs across 3+ languages without a CI contract-diff test.
- **Hexagonal Core**: Pure domain rules (state machines, pricing, validation, permissions) take plain values and return explicit result types—zero imports of Express/FastAPI/Spring/Electron/ORM sessions so unit tests run in milliseconds without I/O.
- **Server vs Client State**: Keep remote server state in TanStack Query / RSC / typed cache with explicit invalidation keys; restrict client stores (Zustand/Signals) strictly to ephemeral UI state.
- **Core Web Vitals & Accessibility**: Hold `INP <= 200 ms`, `LCP <= 2.5 s`, `CLS <= 0.1`, and WCAG 2.2 AA (`>= 4.5:1` text contrast, keyboard navigation, semantic roles/labels).

---

## 4. C++ High-Performance Algorithm Bridges (FFI / Native Addons)

When embedding C++ algorithms into Python (`pybind11`/`nanobind`), Node.js (`N-API` / `node-addon-api`), Java (`JNI` / JDK 22+ Foreign Function & Memory API), Rust (`cxx` / `extern "C"`), or Tauri/Electron workers:

### 4.1 ABI & Memory Ownership Invariants
1. **Explicit C ABI Boundary**: Export `extern "C"` entry points with fixed-width POD types (`int32_t`, `uint64_t`, `size_t`), versioned struct headers (`uint32_t struct_size; uint32_t abi_version;`), and opaque handles (`typedef struct EngineCtx EngineCtx;`). Never pass C++ STL types (`std::string`, `std::vector`) across compiler/DLL boundaries.
2. **Caller-Owned or Paired Allocators**: Either caller allocates output buffer (`size_t out_cap` + return required size on `ERR_BUFFER_TOO_SMALL`) or library exports explicit `engine_free(void*)`. Never `free()` across mismatched CRT heaps on Windows.
3. **Zero Uncaught Exceptions Across FFI**: Wrap every FFI entry point in `try { ... } catch (...)` translating exceptions to integer error codes + thread-local diagnostic message buffer. C++ exceptions unwinding into C/Python/Node/JVM/Rust cause immediate `std::terminate` / UB.
4. **Bounds & Overflow Hardening**: Validate every pointer for `nullptr`, check `count * sizeof(T)` for integer overflow before allocation, and ban unsafe C string ops (`strcpy`, `strcat`, `sprintf`, `gets`) in favor of `std::span` / bounded copies.

### 4.2 Concurrency, GIL & Crash Blast-Radius Isolation
- **Release Python GIL**: Always wrap compute kernels in `py::gil_scoped_release` (pybind11/nanobind) after copying or pinning read-only NumPy/buffer-protocol views.
- **Offload Node / UI Event Loops**: Run C++ compute via `Napi::AsyncWorker` / worker threads / dedicated C++ child process—never block libuv or GUI render threads for `> 4 ms`.
- **Cooperative Cancellation**: Pass `std::atomic<bool>* cancel_flag` (or progress callback) checked inside inner loops so timed-out API requests or cancelled UI jobs stop deterministically.
- **Process Boundary for Untrusted / Unstable Kernels**: If a C++ algorithm parses untrusted binary/mesh/media files or drives GPU drivers that can segfault/TDR, isolate it in an out-of-process worker over Named Pipe / shared memory + ring buffer rather than in-process DLL loading.
