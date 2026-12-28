# AppSec Hardening (OWASP Top 10:2025), Zero-Trust & Compliance

All four security pillars below are **P0 hard-blockers (`BLOCK`)**. Never ship a feature that weakens authentication, authorization, desktop/localhost isolation, supply-chain integrity, PII hygiene, or fail-closed error handling.

---

## 1. OWASP Top 10:2025 Mapping & Enforcement Matrix

| OWASP 2025 Category | Concrete Threat Vector | Mandatory Engineering Control | Severity |
| :--- | :--- | :--- | :--- |
| **A01 Broken Access Control (incl. SSRF)** | Cross-tenant BOLA, missing role check (BFLA), mass assignment (BOPLA), cloud metadata / localhost SSRF | Tenant-scoped DB predicates (`WHERE id=$1 AND tenant_id=$2`), server-side RBAC/ABAC middleware, explicit DTO allowlists, post-DNS SSRF IP filter | **BLOCK** |
| **A02 Security Misconfiguration** | Wildcard CORS + credentials, debug stack traces, permissive CSP, default creds, open `0.0.0.0` local daemons | Deny-by-default headers (HSTS, CSP, `X-Content-Type-Options: nosniff`), strict `Origin` allowlist, loopback-only local bind | **BLOCK** |
| **A03 Software Supply Chain Failures** | Unpinned `:latest` images/deps, missing lockfiles, compromised transitive packages, unverified CI actions | Frozen lockfiles (`npm ci`, `uv sync --frozen`, `cargo --locked`), Docker `@sha256:` pinning, pinned GitHub Actions SHAs, CycloneDX/SPDX SBOM + SCA gate | **BLOCK** |
| **A04 Cryptographic Failures** | Plaintext secrets/tokens in disk/repo/logs, weak hashes (MD5/SHA1 for passwords), custom crypto | OS secret store (DPAPI/Keychain) or KMS/Vault, Argon2id/scrypt passwords, TLS 1.2+/1.3, CSPRNG (`crypto.randomBytes` / `secrets`) | **BLOCK** |
| **A05 Injection** | SQLi, OS command injection (`shell: true`), template/XSS injection, path traversal & symlink escape | Parameterized ORM/SQL, `execFile`/`spawn` arg arrays (`shell: false`), strict DOM escaping/CSP, `realpath` root containment | **BLOCK** |
| **A06 Insecure Design** | Missing rate limits/quotas, unguarded business state transitions, missing idempotency on financial/mutating flows | Per-principal/IP rate limiting + body-size caps, explicit server-side state machine validation, idempotency keys | **BLOCK** |
| **A07 Authentication Failures** | JWT `alg: none` or HS/RS confusion, unverified `iss`/`aud`, missing PKCE/CSRF, session fixation | Strict JWT `algorithms` allowlist + JWKS rotation, OAuth2/OIDC + PKCE, cookies `HttpOnly; Secure; SameSite=Lax/Strict`, CSRF Origin/token check | **BLOCK** |
| **A08 Software/Data Integrity** | Unsafe deserialization (`pickle.loads`, `yaml.load`, Java `ObjectInputStream`, `eval`), unsigned desktop updates | JSON/Protobuf/SafeLoader only; signed installers/auto-updaters with signature verification; webhook HMAC timing-safe compare (`timingSafeEqual`) | **BLOCK** |
| **A09 Logging & Alerting Failures** | Unlogged auth/admin actions, PII/Bearer tokens leaked into logs/traces, log injection | Structured JSON audit log with PII redaction filter BEFORE sink/OTel export; alert metrics on 401/403/429 spikes | **BLOCK** |
| **A10 Mishandling Exceptional Conditions** | Fail-open `catch` bypassing auth/policy, stack trace / SQL error leakage, leaked locks/FD on error, TOCTOU races | Fail-closed defaults everywhere; RFC 9457 sanitized errors; `finally`/RAII cleanup; atomic DB guards on quotas/balances | **BLOCK** |

---

## 2. Deep-Dive Controls for High-Risk Surfaces

### 2.1 BOLA / BFLA / BOPLA (API Object & Property Authorization)
- **Never trust client-supplied `user_id` or `tenant_id`** in body/query when deriving caller identity; derive principal solely from verified session/token context.
- **Enforce ownership inside the data query**, not only in a separate `if` check that can drift: `UPDATE documents SET title = $1 WHERE id = $2 AND tenant_id = $3 RETURNING *`.
- **Mass Assignment (BOPLA)**: Validate input with strict schemas rejecting unknown fields (`z.object(...).strict()`, Pydantic `ConfigDict(extra="forbid")`, explicit Java DTO records) and whitelist writable columns—never spread `req.body` into ORM `.update()` or `.create()`.

### 2.2 SSRF Defense (URL Fetchers, Webhooks, Previewers)
Whenever backend code fetches a user-supplied URL:
1. Restrict scheme strictly to `https://` (or `http://` only if explicitly justified); forbid `file://`, `gopher://`, `ftp://`, `data:`.
2. Resolve DNS first, inspect ALL resolved IPs, and reject loopback (`127.0.0.0/8`, `::1`), RFC1918 private (`10/8`, `172.16/12`, `192.168/16`), link-local / cloud metadata (`169.254.0.0/16`, `fe80::/10`), CGNAT (`100.64.0.0/10`), and IPv4-mapped IPv6 (`::ffff:127.0.0.1`).
3. Pin the validated IP on the outbound socket (prevents DNS rebinding TOCTOU) and re-run validation on every `3xx` redirect (max 3 hops).

### 2.3 Desktop / Workstation & C++ FFI Zero-Trust
- **Electron / Tauri v2**: Treat renderer webview content as untrusted if it ever renders remote URLs, user Markdown/HTML, or third-party plugins. Enforce `contextIsolation`, `sandbox`, Tauri capability scoping, and IPC input schemas (see `02-desktop-ipc-and-workstation.md`).
- **Localhost Anti-Hijack**: Loopback bind (`127.0.0.1`) + per-session bearer token via stdin/pipe + strict `Host`/`Origin` check blocks malicious browser tabs from driving local Python/C++/GPU daemons.
- **Subprocess Invocation**: Always pass executable + argument array (`spawn(bin, args, { shell: false })`, Python `subprocess.run(args, shell=False)`). Reject `--` flag injection when passing user filenames to CLI tools.
- **C++ FFI**: Validate lengths/null pointers before dereferencing, forbid unsafe C string calls, enforce maximum allocation caps to prevent OOM DoS from malformed binary inputs.

---

## 3. Enterprise Compliance: PII Redaction & Audit Trail

- **Mandatory Redaction Interceptor**: Install a central redaction layer on both structured loggers and OpenTelemetry span/attribute processors to mask or drop:
  - Headers/keys matching `authorization`, `cookie`, `set-cookie`, `x-api-key`, `password`, `passwd`, `secret`, `token`, `private_key`, `ssn`, `id_card`, `credit_card`.
  - Sensitive personal data (emails, phone numbers, national IDs, access tokens) in URL query params (never put PII/tokens in query strings!).
- **Immutable Audit Events**: Record every login, logout, failed auth, role/permission grant, secret rotation, export, and destructive delete as structured JSON:
  `{ "ts", "actor_id", "tenant_id", "action", "resource_type", "resource_id", "outcome", "reason_code", "ip", "trace_id" }`.
- **RBAC / ABAC Policy Separation**: Centralize authorization predicates in a dedicated policy module (`policies/<domain>`) unit-tested independently across every role x resource-owner x state matrix cell.

---

## 4. Supply Chain & Fail-Closed Runtime Checklist
- Commit lockfiles (`package-lock.json`/`pnpm-lock.yaml`, `uv.lock`/`poetry.lock`, `Cargo.lock`, `go.sum`, Gradle verification metadata) and enforce frozen installs in CI (`--frozen-lockfile` / `npm ci` / `--locked`).
- Generate CycloneDX or SPDX SBOM artifacts on release builds and fail CI on Critical/High exploitable CVEs without a documented, time-boxed waiver.
- **Fail-Closed Verification**: If Redis rate-limiter, auth introspection, policy evaluator, or feature flag store errors or times out on a protected endpoint, return `503`/`403`—NEVER silently grant access (`return true` in `catch`).
