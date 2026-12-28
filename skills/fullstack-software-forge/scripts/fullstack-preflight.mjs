#!/usr/bin/env node
/**
 * fullstack-preflight.mjs — Zero-dependency polyglot security, IPC, DB-migration,
 * supply-chain, C++ FFI, and OpenAPI contract preflight gate.
 *
 * Usage:
 *   node fullstack-preflight.mjs --root "."
 *   node fullstack-preflight.mjs --root "." --strict --json
 *   node fullstack-preflight.mjs --root "." --fail-on block --json
 *   node fullstack-preflight.mjs --self-test
 *
 * Exit codes:
 *   0 = PASS (under active --fail-on / --strict threshold)
 *   1 = BLOCK findings detected (P0 hard red-lines)
 *   2 = WARN findings detected under --strict / --fail-on warn, or invalid CLI invocation
 */

import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const SELF_SCRIPT_PATH = path.resolve(fileURLToPath(import.meta.url));

const SKIP_DIRS = new Set([
  '.git', 'node_modules', 'dist', 'build', 'out', 'target', '.next', '.nuxt',
  '.svelte-kit', '.turbo', '.venv', 'venv', '__pycache__', '.pytest_cache',
  'coverage', 'vendor', 'Binaries', 'Intermediate', 'Saved', '.gradle', '.idea',
]);

const CODE_EXTS = new Set([
  '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx',
  '.py', '.java', '.kt', '.go', '.rs', '.cs',
]);
const CPP_EXTS = new Set(['.c', '.cc', '.cpp', '.cxx', '.h', '.hh', '.hpp', '.hxx']);
const CONFIG_EXTS = new Set(['.json', '.yaml', '.yml', '.toml', '.env', '.ini', '.conf', '.properties']);
const MAX_FILE_BYTES = 1024 * 1024; // 1 MB

function parseArgs(argv) {
  const opts = { root: '.', strict: false, failOn: 'block', json: false, selfTest: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--root' && argv[i + 1]) {
      opts.root = argv[++i];
    } else if (a === '--strict') {
      opts.strict = true;
      opts.failOn = 'warn';
    } else if (a === '--fail-on' && argv[i + 1]) {
      const lvl = argv[++i].toLowerCase();
      if (!['block', 'critical', 'high', 'warn', 'medium', 'low', 'none'].includes(lvl)) {
        console.error(`Invalid --fail-on level: ${lvl}`);
        process.exit(2);
      }
      opts.failOn = lvl;
      if (['warn', 'medium', 'low'].includes(lvl)) opts.strict = true;
    } else if (a === '--json') {
      opts.json = true;
    } else if (a === '--self-test') {
      opts.selfTest = true;
    } else if (a === '--help' || a === '-h') {
      console.log('Usage: node fullstack-preflight.mjs [--root <dir>] [--strict] [--fail-on block|warn|none] [--json] [--self-test]');
      process.exit(0);
    } else {
      console.error(`Unknown argument: ${a}`);
      process.exit(2);
    }
  }
  return opts;
}

function walkFiles(rootDir) {
  const files = [];
  function recurse(currentDir) {
    let entries;
    try {
      entries = fs.readdirSync(currentDir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      if (SKIP_DIRS.has(entry.name)) continue;
      const fullPath = path.join(currentDir, entry.name);
      if (entry.isDirectory()) {
        recurse(fullPath);
      } else if (entry.isFile()) {
        files.push(fullPath);
      }
    }
  }
  recurse(rootDir);
  return files;
}

function readFileChecked(filePath) {
  try {
    const stat = fs.statSync(filePath);
    if (stat.size > MAX_FILE_BYTES) return null;
    const buf = fs.readFileSync(filePath);
    if (buf.includes(0)) return null; // skip binary files
    const hasBom = buf.length >= 3 && buf[0] === 0xEF && buf[1] === 0xBB && buf[2] === 0xBF;
    const text = (hasBom ? buf.subarray(3) : buf).toString('utf8');
    return { text, hasBom };
  } catch {
    return null;
  }
}

function redactSecret(line) {
  return String(line || '')
    .trim()
    .slice(0, 140)
    .replace(/\b(AKIA[0-9A-Z]{4})[0-9A-Z]{8}([0-9A-Z]{4})\b/g, '$1********$2')
    .replace(/\b((?:ghp|gho|ghu|ghs|github_pat|sk_live)_[A-Za-z0-9]{4})[A-Za-z0-9_]{8,}([A-Za-z0-9]{4})\b/g, '$1********$2')
    .replace(/((?:PASSWORD|SECRET|TOKEN|API_KEY|PRIVATE_KEY)[A-Z0-9_]*\s*[:=]\s*["']?)([^"'\s#]{4})[^"'\s#]*([^"'\s#]{2})/gi, '$1$2****$3');
}

function hasIgnoreMarker(line) {
  return /(?:\/\/|#|--)\s*preflight-ignore\b/i.test(line);
}

function addFinding(findings, { rule, severity, category, file, line, message, fix, snippet }) {
  const entry = { rule, severity, category, file, line: line || 1, message, fix };
  if (snippet) entry.snippet = redactSecret(snippet);
  findings.push(entry);
}

function scanSecrets(relPath, baseName, text, findings) {
  const lines = text.split(/\r?\n/);
  const secretPatterns = [
    { re: /\bAKIA[0-9A-Z]{16}\b/, label: 'AWS Access Key ID' },
    { re: /\b(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{20,}\b/, label: 'GitHub Token' },
    { re: /\bgithub_pat_[A-Za-z0-9_]{20,}\b/, label: 'GitHub Fine-Grained PAT' },
    { re: /\bsk_live_[A-Za-z0-9]{16,}\b/, label: 'Stripe Live Secret Key' },
    { re: /-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----/, label: 'Private Key Material' },
    {
      re: /\b(?:postgres|postgresql|mysql|mongodb(?:\+srv)?|redis):\/\/[^:\s/${}'"`]+:([^@\s/${}'"`]{6,})@(?!localhost\b|127\.0\.0\.1\b)/i,
      label: 'Hardcoded Database URI Password',
    },
  ];

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (hasIgnoreMarker(line)) continue;
    for (const pat of secretPatterns) {
      if (pat.re.test(line)) {
        addFinding(findings, {
          rule: 'SEC-SECRET-HARDCODED',
          severity: 'BLOCK',
          category: 'OWASP-A04',
          file: relPath,
          line: i + 1,
          message: `Detected potential ${pat.label} in repository source/config.`,
          fix: 'Move secrets to OS vault (DPAPI/Keychain), secret manager, or runtime env injection.',
          snippet: line,
        });
      }
    }
  }

  // Flag committed real .env files (excluding .env.example / .env.sample / .env.template)
  if (/^\.env(\..+)?$/i.test(baseName) && !/\.(example|sample|template|dist)$/i.test(baseName)) {
    for (let i = 0; i < lines.length; i += 1) {
      const m = lines[i].match(/^\s*([A-Z0-9_]*(?:SECRET|TOKEN|PASSWORD|API_KEY|PRIVATE_KEY)[A-Z0-9_]*)\s*=\s*["']?([^"'\s#]+)["']?/i);
      if (m && !/^(changeme|replace_me|example|placeholder|your_|dummy|<|\$\{)/i.test(m[2])) {
        addFinding(findings, {
          rule: 'SEC-SECRET-ENVFILE',
          severity: 'BLOCK',
          category: 'OWASP-A04',
          file: relPath,
          line: i + 1,
          message: `Committed .env file contains non-placeholder secret key '${m[1]}'.`,
          fix: 'Add .env* to .gitignore and keep only placeholder keys in .env.example.',
        });
      }
    }
  }
}

function scanDesktopIpc(relPath, baseName, ext, text, findings) {
  const lines = text.split(/\r?\n/);

  if (CODE_EXTS.has(ext)) {
    const electronChecks = [
      { re: /\bnodeIntegration\s*:\s*true\b/, msg: 'Electron nodeIntegration: true exposes full Node APIs to renderer.' },
      { re: /\bcontextIsolation\s*:\s*false\b/, msg: 'Electron contextIsolation: false allows renderer prototype pollution into preload.' },
      { re: /\bwebSecurity\s*:\s*false\b/, msg: 'Electron webSecurity: false disables SOP/CORS protections.' },
      { re: /\ballowRunningInsecureContent\s*:\s*true\b/, msg: 'Electron allowRunningInsecureContent: true permits mixed HTTP content.' },
      { re: /\benableRemoteModule\s*:\s*true\b/, msg: 'Deprecated insecure Electron remote module enabled.' },
      { re: /exposeInMainWorld\s*\([^)]*,\s*(?:\{[^}]*\b)?ipcRenderer\b/, msg: 'Raw ipcRenderer exposed via contextBridge (breaks least-privilege IPC).' },
    ];
    for (let i = 0; i < lines.length; i += 1) {
      if (hasIgnoreMarker(lines[i])) continue;
      for (const chk of electronChecks) {
        if (chk.re.test(lines[i])) {
          addFinding(findings, {
            rule: 'SEC-DESKTOP-ELECTRON',
            severity: 'BLOCK',
            category: 'DESKTOP-IPC',
            file: relPath,
            line: i + 1,
            message: chk.msg,
            fix: 'Enforce contextIsolation: true, nodeIntegration: false, sandbox: true, and narrow preload invoke wrappers.',
          });
        }
      }
    }
  }

  // Tauri v2 capability JSON & tauri.conf.json checks
  const normRel = relPath.replace(/\\/g, '/');
  if (ext === '.json' && (normRel.includes('capabilities/') || baseName === 'tauri.conf.json')) {
    try {
      const parsed = JSON.parse(text);
      if (baseName === 'tauri.conf.json') {
        const sec = parsed?.app?.security;
        if (sec && (sec.csp === null || sec.dangerousDisableAssetCspModification === true)) {
          addFinding(findings, {
            rule: 'SEC-DESKTOP-TAURI-CSP',
            severity: 'BLOCK',
            category: 'DESKTOP-IPC',
            file: relPath,
            line: 1,
            message: 'Tauri config disables CSP (csp: null or dangerousDisableAssetCspModification: true).',
            fix: 'Configure an explicit strict CSP in tauri.conf.json.',
          });
        }
      }
      if (Array.isArray(parsed?.permissions)) {
        for (const perm of parsed.permissions) {
          if (typeof perm === 'string' && /(?:fs:allow-read-all|fs:allow-write-all|shell:allow-execute)/i.test(perm)) {
            addFinding(findings, {
              rule: 'SEC-DESKTOP-TAURI-CAP',
              severity: 'BLOCK',
              category: 'DESKTOP-IPC',
              file: relPath,
              line: 1,
              message: `Overly broad Tauri v2 permission '${perm}' without explicit scope.`,
              fix: 'Replace with tightly scoped object permission limited to $APPDATA or explicit allowlisted commands.',
            });
          } else if (perm && typeof perm === 'object' && Array.isArray(perm.allow)) {
            for (const entry of perm.allow) {
              const pVal = typeof entry === 'string' ? entry : entry?.path || entry?.url;
              if (pVal === '**' || pVal === '/' || pVal === '*' || pVal === '/*') {
                addFinding(findings, {
                  rule: 'SEC-DESKTOP-TAURI-SCOPE',
                  severity: 'BLOCK',
                  category: 'DESKTOP-IPC',
                  file: relPath,
                  line: 1,
                  message: `Tauri capability '${perm.identifier || 'unknown'}' grants wildcard scope '${pVal}'.`,
                  fix: 'Restrict path/URL scope to a dedicated workspace directory (e.g. $APPDATA/workspace/*).',
                });
              }
            }
          }
        }
      }
    } catch {
      // Malformed JSON handled elsewhere
    }
  }
}

function scanLocalhostCorsAndRuntime(relPath, ext, text, findings) {
  if (!CODE_EXTS.has(ext)) return;
  const lines = text.split(/\r?\n/);

  // Multi-line wildcard CORS + credentials detection (respecting preflight-ignore only on CORS lines)
  const corsReOrigin = /origin\s*[:=]\s*(?:['"]\*['"]|\[['"]\*['"]\]|true\b)|Access-Control-Allow-Origin['"]?\s*[:,]\s*['"]\*['"]/i;
  const corsReCreds = /(?:credentials|allow_credentials|supports_credentials)\s*[:=]\s*(?:true|True)\b|Access-Control-Allow-Credentials['"]?\s*[:,]\s*['"]true['"]/i;
  const unignoredText = lines.filter((l) => !hasIgnoreMarker(l)).join('\n');
  if (corsReOrigin.test(unignoredText) && corsReCreds.test(unignoredText)) {
    addFinding(findings, {
      rule: 'SEC-CORS-WILDCARD-CREDS',
      severity: 'BLOCK',
      category: 'OWASP-A02',
      file: relPath,
      line: 1,
      message: 'Wildcard CORS origin combined with credentials=true breaks origin isolation.',
      fix: 'Replace wildcard origin with an explicit origin allowlist.',
    });
  }

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (hasIgnoreMarker(line)) continue;

    // Unsafe deserialization / dynamic eval
    if (/\bpickle\.loads?\s*\(/.test(line) || /\byaml\.load\s*\((?![^)]*SafeLoader|[^)]*BaseLoader)/.test(line)) {
      addFinding(findings, {
        rule: 'SEC-UNSAFE-DESER',
        severity: 'BLOCK',
        category: 'OWASP-A08',
        file: relPath,
        line: i + 1,
        message: 'Unsafe deserialization (pickle.loads or yaml.load without SafeLoader).',
        fix: 'Use JSON/Protobuf or yaml.safe_load().',
      });
    }

    // Command injection via shell=True / shell: true or os.system()
    if (
      (ext === '.py' && (/\bsubprocess\.[A-Za-z_]+\s*\([^)]*\bshell\s*=\s*True\b/.test(line) || /\bos\.system\s*\(/.test(line))) ||
      (/\bshell\s*[:=]\s*(?:true|True)\b/.test(line) && (/\$\{|f["']|\+\s*[a-zA-Z_]/.test(line) || (i > 0 && /\$\{|f["']/.test(lines[i - 1]))))
    ) {
      addFinding(findings, {
        rule: 'SEC-CMD-INJECTION',
        severity: 'BLOCK',
        category: 'OWASP-A05',
        file: relPath,
        line: i + 1,
        message: 'Subprocess invoked with shell=true/os.system() risking OS command injection.',
        fix: 'Pass executable and argument array with shell: false / shell=False.',
      });
    }

    // XSS / dynamic code evaluation (dangerouslySetInnerHTML, v-html, innerHTML, document.write, eval, new Function)
    if (
      /\bdangerouslySetInnerHTML\b/.test(line) ||
      /\bv-html\s*=/.test(line) ||
      /\.innerHTML\s*=/.test(line) ||
      /\bdocument\.write\s*\(/.test(line) ||
      /(?:^|[^\w.$])eval\s*\(/.test(line) ||
      /\bnew\s+Function\s*\(/.test(line)
    ) {
      addFinding(findings, {
        rule: 'SEC-XSS-EVAL',
        severity: 'BLOCK',
        category: 'OWASP-A05',
        file: relPath,
        line: i + 1,
        message: 'Unsafe HTML sink or dynamic eval/Function detected (XSS / arbitrary code execution risk).',
        fix: 'Use safe DOM text APIs or DOMPurify + strict nonce CSP; remove eval/new Function.',
      });
    }

    // SQL interpolation risks
    if (/(?:`[^`]*\b(?:SELECT|INSERT|UPDATE|DELETE)\b[^`]*\$\{|f["'][^"']*\b(?:SELECT|INSERT|UPDATE|DELETE)\b[^"']*\{)/i.test(line)) {
      addFinding(findings, {
        rule: 'SEC-SQLI-INTERPOLATION',
        severity: 'BLOCK',
        category: 'OWASP-A05',
        file: relPath,
        line: i + 1,
        message: 'SQL query appears to use direct string interpolation instead of bind parameters.',
        fix: 'Use parameterized queries ($1 / ? / ORM bindings).',
      });
    }

    // PII / secret logging leak
    if (/\b(?:console\.(?:log|info|debug|warn|error)|logger\.(?:info|debug|warn|error)|logging\.(?:info|debug|warning|error))\s*\([^)]*\b(?:password|passwd|authorization|accessToken|refreshToken|apiKey|secretKey|privateKey)\b/i.test(line)) {
      addFinding(findings, {
        rule: 'SEC-PII-LOG-LEAK',
        severity: 'BLOCK',
        category: 'OWASP-A09',
        file: relPath,
        line: i + 1,
        message: 'Direct logging of credential/secret variable risks PII/token leakage.',
        fix: 'Route logs through a central PII redaction filter and omit raw credentials.',
      });
    }

    // Fail-open / swallowed exception (WARN)
    if (/\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}/.test(line) || /^\s*except(?:\s+\w+)?\s*:\s*pass\s*$/.test(line)) {
      addFinding(findings, {
        rule: 'SEC-FAIL-OPEN-CATCH',
        severity: 'WARN',
        category: 'OWASP-A10',
        file: relPath,
        line: i + 1,
        message: 'Empty catch/except block silently swallows errors (OWASP A10 fail-open risk).',
        fix: 'Log structured error with trace_id and propagate or fail closed explicitly.',
      });
    }
  }
}

function scanSqlMigrations(relPath, ext, text, findings) {
  const normRel = relPath.replace(/\\/g, '/').toLowerCase();
  const isSql = ext === '.sql';
  const isMigration = isSql || normRel.includes('migrations/') || normRel.includes('alembic/versions/') || normRel.includes('drizzle/');
  if (!isSql && !isMigration) return;
  if (!isSql) return; // Only apply raw DDL regexes to .sql files

  const lines = text.split(/\r?\n/);
  const allowDestructive = /--\s*allow-destructive-migration\b/i.test(text);
  const allowBlockingIdx = /--\s*allow-blocking-index\b/i.test(text);

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (/^\s*--/.test(line) || hasIgnoreMarker(line)) continue;

    if (!allowDestructive && /\b(?:DROP\s+TABLE|DROP\s+COLUMN|TRUNCATE\s+TABLE|ALTER\s+COLUMN\s+\w+\s+TYPE)\b/i.test(line)) {
      addFinding(findings, {
        rule: 'DB-MIGRATION-DESTRUCTIVE',
        severity: 'BLOCK',
        category: 'DB-SAFETY',
        file: relPath,
        line: i + 1,
        message: 'Destructive DDL statement detected without explicit expand->backfill->contract waiver.',
        fix: 'Use additive expand-backfill-contract rollout, or annotate audited contract phase with -- allow-destructive-migration.',
      });
    }

    if (!allowBlockingIdx && /\bCREATE\s+(?:UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)/i.test(line) && !/sqlite/i.test(normRel)) {
      addFinding(findings, {
        rule: 'DB-MIGRATION-BLOCKING-INDEX',
        severity: 'WARN',
        category: 'DB-SAFETY',
        file: relPath,
        line: i + 1,
        message: 'Non-concurrent CREATE INDEX may lock table writes on PostgreSQL.',
        fix: 'Use CREATE INDEX CONCURRENTLY (or annotate -- allow-blocking-index for SQLite/empty tables).',
      });
    }
  }
}

function scanSupplyChainOps(rootDir, relPath, baseName, text, findings) {
  const lower = baseName.toLowerCase();
  const lines = text.split(/\r?\n/);

  if (lower === 'dockerfile' || lower.startsWith('dockerfile.')) {
    let hasUser = false;
    for (let i = 0; i < lines.length; i += 1) {
      const line = lines[i].trim();
      if (line.startsWith('#') || hasIgnoreMarker(line)) continue;
      if (/^FROM\s+\S+:latest(?:\s|$)/i.test(line)) {
        addFinding(findings, {
          rule: 'OPS-DOCKER-LATEST',
          severity: 'BLOCK',
          category: 'OWASP-A03',
          file: relPath,
          line: i + 1,
          message: 'Dockerfile pins mutable :latest base image tag.',
          fix: 'Pin an immutable version tag and/or @sha256: digest.',
        });
      }
      if (/^USER\s+(?!root\b|0\b)\S+/i.test(line)) {
        hasUser = true;
      }
      if (/^ENV\s+[A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY)[A-Z0-9_]*\s*[=\s]\s*(?!\$\{)[^\s]+/i.test(line)) {
        addFinding(findings, {
          rule: 'OPS-DOCKER-SECRET',
          severity: 'BLOCK',
          category: 'OWASP-A04',
          file: relPath,
          line: i + 1,
          message: 'Plaintext secret baked into Dockerfile ENV layer.',
          fix: 'Inject runtime secrets via env/secret mounts, never bake into image layers.',
        });
      }
    }
    if (!hasUser) {
      addFinding(findings, {
        rule: 'OPS-DOCKER-ROOT',
        severity: 'WARN',
        category: 'OWASP-A02',
        file: relPath,
        line: 1,
        message: 'Dockerfile does not switch to a non-root USER.',
        fix: 'Create and switch to a non-root user before CMD/ENTRYPOINT.',
      });
    }
  }

  if (/^(?:docker-)?compose(?:\.[^.]+)?\.ya?ml$/i.test(baseName)) {
    for (let i = 0; i < lines.length; i += 1) {
      const line = lines[i];
      if (/^\s*#/.test(line) || hasIgnoreMarker(line)) continue;
      if (/^\s*image:\s*\S+:latest\s*$/i.test(line)) {
        addFinding(findings, {
          rule: 'OPS-COMPOSE-LATEST',
          severity: 'BLOCK',
          category: 'OWASP-A03',
          file: relPath,
          line: i + 1,
          message: 'Compose service uses mutable :latest image tag.',
          fix: 'Pin explicit release tag or @sha256: digest.',
        });
      }
      if (/(?:PASSWORD|SECRET|API_KEY|TOKEN)\s*[:=]\s*["']?(?!\$\{)[A-Za-z0-9._/+=-]{8,}["']?/i.test(line)) {
        addFinding(findings, {
          rule: 'OPS-COMPOSE-SECRET',
          severity: 'BLOCK',
          category: 'OWASP-A04',
          file: relPath,
          line: i + 1,
          message: 'Hardcoded secret value inside Compose file.',
          fix: 'Reference ${ENV_VAR} or Docker secrets instead of inline values.',
        });
      }
    }
  }

  // Root-level lockfile hygiene check (when scanning package.json / Cargo.toml)
  if (baseName === 'package.json') {
    const dir = path.dirname(path.join(rootDir, relPath));
    const hasLock = ['package-lock.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb']
      .some((lf) => fs.existsSync(path.join(dir, lf)) || fs.existsSync(path.join(rootDir, lf)));
    if (!hasLock) {
      addFinding(findings, {
        rule: 'OPS-MISSING-LOCKFILE',
        severity: 'WARN',
        category: 'OWASP-A03',
        file: relPath,
        line: 1,
        message: 'package.json found without a committed lockfile (supply-chain reproducibility risk).',
        fix: 'Commit package-lock.json / pnpm-lock.yaml / yarn.lock and install with frozen lockfile in CI.',
      });
    }
  }
}

function scanOpenApiContract(relPath, baseName, ext, text, findings) {
  if (ext !== '.json' || !/(?:openapi|swagger).*\.json$/i.test(baseName)) return;
  let spec;
  try {
    spec = JSON.parse(text);
  } catch {
    addFinding(findings, {
      rule: 'CONTRACT-OPENAPI-PARSE',
      severity: 'BLOCK',
      category: 'CONTRACT',
      file: relPath,
      line: 1,
      message: 'OpenAPI JSON contract failed to parse.',
      fix: 'Fix JSON syntax errors in the API contract.',
    });
    return;
  }
  if (!spec || typeof spec !== 'object' || (!spec.openapi && !spec.swagger)) return;

  if (!String(spec.openapi || '').startsWith('3.')) {
    addFinding(findings, {
      rule: 'CONTRACT-OPENAPI-VERSION',
      severity: 'WARN',
      category: 'CONTRACT',
      file: relPath,
      line: 1,
      message: `Legacy OpenAPI/Swagger version '${spec.openapi || spec.swagger}' detected.`,
      fix: 'Standardize on OpenAPI 3.1.x with RFC 9457 ProblemDetails error schemas.',
    });
  }

  const hasSecuritySchemes = Boolean(spec.components?.securitySchemes && Object.keys(spec.components.securitySchemes).length > 0);
  if (!hasSecuritySchemes) {
    addFinding(findings, {
      rule: 'CONTRACT-OPENAPI-NO-AUTH',
      severity: 'WARN',
      category: 'CONTRACT',
      file: relPath,
      line: 1,
      message: 'OpenAPI spec defines no components.securitySchemes.',
      fix: 'Declare bearer/OAuth2/session securitySchemes explicitly in components.securitySchemes.',
    });
  }

  const pathsObj = spec.paths || {};
  for (const [route, methods] of Object.entries(pathsObj)) {
    if (!methods || typeof methods !== 'object') continue;
    for (const m of ['post', 'put', 'patch', 'delete']) {
      const op = methods[m];
      if (!op) continue;
      const responses = op.responses || {};
      const hasErrorResp = Object.keys(responses).some((code) => /^[45]\d\d$|^default$/i.test(code));
      if (!hasErrorResp) {
        addFinding(findings, {
          rule: 'CONTRACT-OPENAPI-NO-ERROR',
          severity: 'WARN',
          category: 'CONTRACT',
          file: relPath,
          line: 1,
          message: `Mutating operation ${m.toUpperCase()} ${route} declares no 4xx/5xx/default error response.`,
          fix: 'Document RFC 9457 application/problem+json error responses (400/401/403/409/422).',
        });
      }
    }
  }
}

function scanCppFfi(relPath, ext, text, findings) {
  if (!CPP_EXTS.has(ext)) return;
  const lines = text.split(/\r?\n/);
  const banned = /\b(?:strcpy|strcat|sprintf|vsprintf|gets)\s*\(/;
  for (let i = 0; i < lines.length; i += 1) {
    if (hasIgnoreMarker(lines[i]) || /^\s*\/\//.test(lines[i])) continue;
    const m = lines[i].match(banned);
    if (m) {
      addFinding(findings, {
        rule: 'CPP-FFI-UNSAFE-FUNC',
        severity: 'BLOCK',
        category: 'CPP-FFI',
        file: relPath,
        line: i + 1,
        message: `Banned unbounded C function '${m[0].replace('(', '')}' risks buffer overflow at native boundary.`,
        fix: 'Use std::span, snprintf with explicit capacity, or bounded copy primitives.',
      });
    }
  }
}

function runAudit(rootDir) {
  const absRoot = path.resolve(rootDir);
  if (!fs.existsSync(absRoot)) {
    throw new Error(`Target root does not exist: ${absRoot}`);
  }
  const files = walkFiles(absRoot);
  const findings = [];
  let scannedCount = 0;

  for (const absFile of files) {
    if (path.resolve(absFile) === SELF_SCRIPT_PATH) continue;
    const relPath = path.relative(absRoot, absFile);
    const baseName = path.basename(absFile);
    const ext = path.extname(baseName).toLowerCase();

    const isDockerfile = baseName.toLowerCase() === 'dockerfile' || baseName.toLowerCase().startsWith('dockerfile.');
    const isEnv = /^\.env(\..+)?$/i.test(baseName);
    const shouldScan = CODE_EXTS.has(ext) || CPP_EXTS.has(ext) || CONFIG_EXTS.has(ext) || ext === '.sql' || isDockerfile || isEnv;
    if (!shouldScan) continue;

    const fileData = readFileChecked(absFile);
    if (fileData === null) continue;
    const { text, hasBom } = fileData;
    scannedCount += 1;

    if (hasBom && (ext === '.json' || CONFIG_EXTS.has(ext) || CODE_EXTS.has(ext))) {
      addFinding(findings, {
        rule: 'HYGIENE-UTF8-BOM',
        severity: ext === '.json' ? 'BLOCK' : 'WARN',
        category: 'HYGIENE',
        file: relPath,
        line: 1,
        message: 'UTF-8 BOM (EF BB BF) detected; breaks strict JSON/tool parsers and Antigravity configs.',
        fix: 'Rewrite file as UTF-8 without BOM.',
      });
    }

    scanSecrets(relPath, baseName, text, findings);
    scanDesktopIpc(relPath, baseName, ext, text, findings);
    scanLocalhostCorsAndRuntime(relPath, ext, text, findings);
    scanSqlMigrations(relPath, ext, text, findings);
    scanSupplyChainOps(absRoot, relPath, baseName, text, findings);
    scanOpenApiContract(relPath, baseName, ext, text, findings);
    scanCppFfi(relPath, ext, text, findings);
  }

  const blockCount = findings.filter((f) => f.severity === 'BLOCK').length;
  const warnCount = findings.filter((f) => f.severity === 'WARN').length;
  return {
    root: absRoot,
    files_scanned: scannedCount,
    block_count: blockCount,
    warn_count: warnCount,
    status: blockCount > 0 ? 'FAIL_BLOCK' : warnCount > 0 ? 'PASS_WITH_WARN' : 'PASS',
    findings,
  };
}

function runSelfTest() {
  const tmpBase = fs.mkdtempSync(path.join(os.tmpdir(), 'fullstack-preflight-test-'));
  try {
    const cleanDir = path.join(tmpBase, 'clean');
    const dirtyDir = path.join(tmpBase, 'dirty');
    fs.mkdirSync(path.join(cleanDir, 'src-tauri', 'capabilities'), { recursive: true });
    fs.mkdirSync(path.join(cleanDir, 'migrations'), { recursive: true });
    fs.mkdirSync(path.join(cleanDir, 'native'), { recursive: true });
    fs.mkdirSync(path.join(dirtyDir, 'src-tauri', 'capabilities'), { recursive: true });
    fs.mkdirSync(path.join(dirtyDir, 'migrations'), { recursive: true });
    fs.mkdirSync(path.join(dirtyDir, 'native'), { recursive: true });

    // 1. Clean polyglot fixture
    fs.writeFileSync(path.join(cleanDir, 'package.json'), JSON.stringify({ name: 'clean-app' }));
    fs.writeFileSync(path.join(cleanDir, 'package-lock.json'), JSON.stringify({ lockfileVersion: 3 }));
    fs.writeFileSync(path.join(cleanDir, 'main.ts'), `
      const win = new BrowserWindow({
        webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true }
      });
      const res = await db.query('SELECT id FROM items WHERE tenant_id = $1', [tenantId]);
    `);
    fs.writeFileSync(path.join(cleanDir, 'src-tauri', 'capabilities', 'main.json'), JSON.stringify({
      identifier: 'main-cap',
      windows: ['main'],
      permissions: [{ identifier: 'fs:allow-read', allow: [{ path: '$APPDATA/workspace/*' }] }],
    }));
    fs.writeFileSync(path.join(cleanDir, 'migrations', '001_add_idx.sql'), `
      SET lock_timeout = '2s';
      CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_tenant ON orders(tenant_id);
    `);
    fs.writeFileSync(path.join(cleanDir, 'Dockerfile'), `
      FROM node:22.14.0-alpine@sha256:0000000000000000000000000000000000000000000000000000000000000000
      USER node
      CMD ["node", "server.mjs"]
    `);
    fs.writeFileSync(path.join(cleanDir, 'openapi.json'), JSON.stringify({
      openapi: '3.1.0',
      info: { title: 'Clean API', version: '1.0.0' },
      components: { securitySchemes: { bearerAuth: { type: 'http', scheme: 'bearer' } } },
      paths: { '/v1/orders': { post: { responses: { '201': {}, '422': {} } } } },
    }));
    fs.writeFileSync(path.join(cleanDir, 'native', 'kernel.cpp'), `
      #include <cstdio>
      int copy_safe(char* out, size_t cap, const char* in) { return snprintf(out, cap, "%s", in); }
    `);

    // 2. Dirty seeded fixture (must trigger every pack)
    const fakeAws = 'AKIA' + 'IOSFODNN7EXAMPLE'; // dynamically joined so script itself stays clean
    fs.writeFileSync(path.join(dirtyDir, 'package.json'), JSON.stringify({ name: 'dirty-app' }));
    fs.writeFileSync(path.join(dirtyDir, 'bad.ts'), `
      const awsKey = "${fakeAws}";
      const w = new BrowserWindow({ webPreferences: { nodeIntegration: true, contextIsolation: false } });
      const cors = { origin: '*', credentials: true };
      const q = \`SELECT * FROM users WHERE id = \${userId}\`;
      const xss = <div dangerouslySetInnerHTML={{ __html: userBio }} />;
      contextBridge.exposeInMainWorld('api', { ipcRenderer });
      spawn(\`cmd \${userInput}\`, { shell: true });
      console.log('debug', password);
      try { doWork(); } catch (e) {}
      const ignored = "${fakeAws}"; // preflight-ignore
    `);
    fs.writeFileSync(path.join(dirtyDir, 'worker.py'), `
      import pickle, subprocess
      data = pickle.loads(raw_bytes)
      subprocess.run(cmd, shell=True)
    `);
    fs.writeFileSync(path.join(dirtyDir, 'bom_config.json'), Buffer.concat([Buffer.from([0xEF, 0xBB, 0xBF]), Buffer.from('{"ok": true}\n')]));
    fs.writeFileSync(path.join(dirtyDir, 'src-tauri', 'capabilities', 'wide.json'), JSON.stringify({
      identifier: 'bad-cap',
      permissions: [{ identifier: 'fs:allow-read', allow: [{ path: '**' }] }],
    }));
    fs.writeFileSync(path.join(dirtyDir, 'migrations', '002_drop.sql'), `DROP TABLE legacy_users;\n`);
    fs.writeFileSync(path.join(dirtyDir, 'Dockerfile'), `FROM python:latest\nENV API_KEY=supersecretvalue123\n`);
    fs.writeFileSync(path.join(dirtyDir, 'native', 'bad.cpp'), `void bad(char* d, const char* s) { strcpy(d, s); }\n`);
    fs.writeFileSync(path.join(dirtyDir, 'openapi.json'), JSON.stringify({
      openapi: '3.1.0',
      paths: { '/v1/items': { post: { responses: { '200': {} } } } },
    }));

    const cleanReport = runAudit(cleanDir);
    const dirtyReport = runAudit(dirtyDir);
    const dirtyRules = new Set(dirtyReport.findings.map((f) => f.rule));

    const expectedDirtyRules = [
      'SEC-SECRET-HARDCODED',
      'SEC-DESKTOP-ELECTRON',
      'SEC-DESKTOP-TAURI-SCOPE',
      'SEC-CORS-WILDCARD-CREDS',
      'SEC-CMD-INJECTION',
      'SEC-XSS-EVAL',
      'SEC-SQLI-INTERPOLATION',
      'SEC-PII-LOG-LEAK',
      'SEC-FAIL-OPEN-CATCH',
      'SEC-UNSAFE-DESER',
      'HYGIENE-UTF8-BOM',
      'DB-MIGRATION-DESTRUCTIVE',
      'OPS-DOCKER-LATEST',
      'OPS-DOCKER-SECRET',
      'OPS-DOCKER-ROOT',
      'OPS-MISSING-LOCKFILE',
      'CPP-FFI-UNSAFE-FUNC',
      'CONTRACT-OPENAPI-NO-AUTH',
      'CONTRACT-OPENAPI-NO-ERROR',
    ];

    const missing = expectedDirtyRules.filter((r) => !dirtyRules.has(r));
    const secFindings = dirtyReport.findings.filter((f) => f.rule === 'SEC-SECRET-HARDCODED');
    const ignoreAndRedactOk = secFindings.length === 1 && secFindings[0].snippet && !secFindings[0].snippet.includes(fakeAws);
    const passed = cleanReport.block_count === 0 && cleanReport.warn_count === 0 && missing.length === 0 && ignoreAndRedactOk;

    const summary = {
      self_test: passed ? 'PASS' : 'FAIL',
      ignore_and_redact_ok: ignoreAndRedactOk,
      clean_fixture: {
        files_scanned: cleanReport.files_scanned,
        block_count: cleanReport.block_count,
        warn_count: cleanReport.warn_count,
        status: cleanReport.status,
      },
      dirty_fixture: {
        files_scanned: dirtyReport.files_scanned,
        block_count: dirtyReport.block_count,
        warn_count: dirtyReport.warn_count,
        detected_rules: Array.from(dirtyRules).sort(),
        missing_expected_rules: missing,
      },
      fingerprint: crypto.createHash('sha256').update(JSON.stringify(expectedDirtyRules)).digest('hex').slice(0, 12),
    };
    console.log(JSON.stringify(summary, null, 2));
    process.exit(passed ? 0 : 1);
  } finally {
    fs.rmSync(tmpBase, { recursive: true, force: true });
  }
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.selfTest) {
    runSelfTest();
    return;
  }

  let report;
  try {
    report = runAudit(opts.root);
  } catch (err) {
    console.error(JSON.stringify({ status: 'ERROR', message: err.message }));
    process.exit(2);
  }

  if (opts.json) {
    console.log(JSON.stringify(report, null, 2));
  } else {
    console.log(`[fullstack-preflight] root=${report.root} files=${report.files_scanned} status=${report.status} BLOCK=${report.block_count} WARN=${report.warn_count}`);
    for (const f of report.findings) {
      console.log(`  [${f.severity}] ${f.rule} (${f.category}) ${f.file}:${f.line} — ${f.message}`);
    }
  }

  if (opts.failOn === 'none') process.exit(0);
  if (report.block_count > 0) process.exit(1);
  if (opts.strict && report.warn_count > 0) process.exit(2);
  process.exit(0);
}

main();
