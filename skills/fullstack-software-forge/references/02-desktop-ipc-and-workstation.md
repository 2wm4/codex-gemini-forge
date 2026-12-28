# Desktop Clients, Cross-App IPC & Local Workstation Supervision

Desktop clients and local workstation engines sit directly inside the user's OS trust boundary. Every webview, localhost port, Named Pipe, and child Python/C++/GPU worker must enforce least-privilege isolation, UI-thread responsiveness, and crash-safe lifecycle cleanup.

---

## 1. Framework Hardening Baselines (2025-2026)

### 1.1 Electron (Chromium + Node.js)
Every `BrowserWindow` / `WebContentsView` MUST lock these flags:
```ts
const win = new BrowserWindow({
  webPreferences: {
    contextIsolation: true,
    nodeIntegration: false,
    sandbox: true,
    webSecurity: true,
    allowRunningInsecureContent: false,
    preload: path.join(__dirname, 'preload.mjs'),
  },
});
```
- **Narrow Preload Surface**: Use `contextBridge.exposeInMainWorld('api', { ... })` exposing only named, typed async methods backed by `ipcRenderer.invoke`. NEVER expose raw `ipcRenderer`, `ipcRenderer.on` with arbitrary channel strings, `fs`, or `child_process`.
- **Runtime Boundary Validation**: Validate `event.senderFrame.url` origin AND validate every IPC payload with Zod/Valibot inside `ipcMain.handle` before executing OS actions.
- **Navigation & Window Lock**: Deny unexpected navigation via `webContents.on('will-navigate', ...)` and `webContents.setWindowOpenHandler(({ url }) => ...)` (allow only strict `https://` allowlist via `shell.openExternal`, rejecting `file:`, `javascript:`, `ms-msdt:`, UNC `\\server\share` paths).
- **Strict CSP**: Serve `default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'` via `session.defaultSession.webRequest.onHeadersReceived`.

### 1.2 Tauri v2 (Rust Core + System WebView2)
- Use `@tauri-apps/api/core` (`invoke`) and v2 plugin crates (`@tauri-apps/plugin-*`), never deprecated v1 `@tauri-apps/api/tauri` or `allowlist`.
- **Granular Capability JSON (`src-tauri/capabilities/*.json`)**: Bind permissions per-window (`"windows": ["main"]`) and scope FS/HTTP/shell to explicit paths/domains (`$APPDATA/workspace/*`), NEVER `"**"` or `"/"`. Keep `dangerousDisableAssetCspModification` off (`false`) and maintain a non-null CSP in `tauri.conf.json`.
- **Async Commands**: Mark blocking IO/compute `#[tauri::command] async fn ...` and move CPU-heavy Rust/C++ work onto `tauri::async_runtime::spawn_blocking` so the WebView2 UI thread never stalls.

### 1.3 Qt 6, WinUI 3 & JavaFX Desktop Clients
- **UI Thread Discipline**: Never touch widgets/DOM/SceneGraph from worker threads, and never run DB/network/C++ compute on the UI thread (Qt: `QThread` + queued signals/slots; WinUI 3: `DispatcherQueue.TryEnqueue` + `async/await`; JavaFX: `Task<T>` + `Platform.runLater`).
- **Windows Per-Monitor DPI v2**: Declare `<dpiAwareness>PerMonitorV2</dpiAwareness>` in the app manifest (`SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)`) before reading window coordinates, canvas backing scales, or UIA3 bounding boxes.
- **Native Packaging**: Sign release binaries/installers, enable ASLR/DEP/CFG on native C++ DLLs, and keep user-writable state under `%LOCALAPPDATA%`/`%APPDATA%`, never under `Program Files`.

---

## 2. Compliant Cross-App Automation & IPC Bus

Before building any connector to third-party Windows desktop apps, run `doc-sniffer` (`probe-local.js app "<AppInstallDir>"`) to fingerprint the actual installed runtime (Qt 6 vs Electron vs CEF vs WinUI 3 vs legacy Win32/DUILib).

| Priority | Channel | Engineering Invariants |
| :--- | :--- | :--- |
| **1 (Preferred)** | Official Vendor SDK / Local RPC / Webhook / CLI | Always check first; pin protocol version; handle rate limits and schema drift. |
| **2** | Windows UI Automation (UIA3) (`FlaUI`, `pywinauto(backend="uia")`, COM UIA3) | Inspect live `AutomationId`, `ControlType`, and `ControlPattern` (`Invoke`/`Value`/`Text`). Qt 6 & Chromium/Electron expose accessibility trees rather than Win32 child HWNDs. |
| **3 (Team-Owned)** | Windows Named Pipes (`\\.\pipe\<app>_<uid>_<ver>`) or gRPC / Localhost WS | Use length-prefixed framing (`uint32_le` length + JSON/Protobuf payload) with max-frame cap (e.g., 16 MB), protocol version handshake, and explicit request IDs for multiplexing. |

- **Strict Compliance Red Line**: Never use memory-offset patching, DLL/process injection, API hooking, or credential scraping to automate third-party software.

---

## 3. Securing Localhost Workers & Desktop Filesystems (P0 BLOCK)

A local Python/FastAPI/C++/GPU HTTP or WebSocket daemon is reachable by ANY website open in the user's browser unless hardened:

1. **Bind Loopback Only**: Bind strictly to `127.0.0.1` (or `::1`) on an OS-assigned ephemeral port (`port=0`)—never `0.0.0.0` unless explicitly configured for LAN with mTLS/auth.
2. **Per-Session High-Entropy Auth Token**: Parent desktop app generates a 256-bit CSPRNG token and passes it to the worker via **stdin pipe or inherited private env/pipe**—NEVER on the command line (`argv` is readable by other local processes via Task Manager/WMI). Require `Authorization: Bearer <token>` on every HTTP request and WebSocket first-frame handshake (never put tokens in URL query strings that land in logs).
3. **Anti-DNS-Rebinding & Origin Check**: Reject any request whose `Host` header is not exact `127.0.0.1:<port>` / `localhost:<port>`, and reject non-matching or wildcard `Origin` headers (never set `Access-Control-Allow-Origin: *` with credentials).
4. **Windows Named Pipe DACL**: Create Named Pipes with an explicit Security Descriptor (`D:(A;;GA;;;OW)` / current-user SID only) and `FILE_FLAG_FIRST_PIPE_INSTANCE` to prevent pipe squatting by other local accounts.
5. **Path Canonicalization**: Before opening any path received over IPC/HTTP, resolve `realpath` (eliminating `..`, trailing dots/spaces on Windows, NTFS ADS `file.txt:stream`, and symlink escapes) and verify `resolved.startsWith(allowedRoot + path.sep)`.
6. **OS Credential Store**: Persist API keys, refresh tokens, and DB encryption keys exclusively via Windows DPAPI (`CryptProtectData` / Windows Credential Manager), Electron `safeStorage`, macOS Keychain, or Linux `libsecret`—never plaintext JSON/YAML/`.ini` files.

---

## 4. Local Workstation Subprocess Lifecycle & Crash Recovery

Desktop apps orchestrating local Python, C++, Rust, or GPU sidecars must survive crashes, OOMs, and forced termination cleanly:

- **Zero Orphan Processes (Windows Job Objects)**: Spawn every child worker attached to a Windows Job Object configured with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. Even if the parent GUI is `taskkill /F`'d or segfaults, the OS kernel immediately reaps the entire worker process tree (including nested GPU/CUDA children). On Unix, use `PR_SET_PDEATHSIG` + process-group cleanup.
- **Parent-Alive Watchdog**: Worker also monitors parent stdin EOF (or parent PID handle) so broken pipes trigger deterministic self-shutdown and VRAM release.
- **Bounded Stdout/Stderr Capture**: Drain child `stdout`/`stderr` continuously into a bounded ring buffer (e.g., 64 KB) + rotating log file; unread pipes deadlock child processes on Windows once the 4 KB OS pipe buffer fills.
- **Readiness & Restart Budget**: Wait for explicit structured readiness handshake (`{"ready": true, "port": 54321, "pid": 9912}`) with timeout; apply exponential backoff with a max restart cap (e.g., 3 crashes in 60s -> surface actionable diagnostic UI instead of infinite crash-looping).
- **Atomic File Persistence**: Write project/workspace state to `<target>.tmp.<pid>`, flush + `fsync`, then atomically rename over `<target>` so power loss or crash never leaves half-written corrupt JSON/SQLite/asset files.
