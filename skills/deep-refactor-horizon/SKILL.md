---
name: deep-refactor-horizon
description: Drift-resistant execution protocol for multi-file software refactors, architecture migrations, and long-horizon tasks across Gemini Neon/Carbon (planning), Helium/Hydrogen (fast execution), and Antigravity Orchestrator. Load when modifying 3+ files, restructuring modules, or coordinating parallel subagents.
---

# Long-Horizon Refactor & Architecture Execution

Apply this protocol for multi-file (`3+`) refactors, architecture/schema migrations, cross-module rewrites, or multi-agent execution.

## 1. Up-Front Contract & Blast-Radius Lock
Establish four anchors from the codebase before editing:
- **Goal**: Observable end state, consumer impact, and rollback strategy.
- **Invariants**: Public APIs, DB/wire/IPC schemas, rendering/physics contracts, and tests that must stay unbroken.
- **Blast Radius & Scope**: Map every caller, dynamic import, DI/reflection hook, and serialized consumer; lock minimal owned files and leave unrelated code untouched.
- **Done When**: Exact verification commands (`typecheck`, build, targeted integration/contract tests, static preflight) proving zero regression.

## 2. Seam-First Execution, Circuit Breaker & Orchestrator Handoff
- **Green Checkpoints**: Use Strangler Fig, Branch-by-Abstraction, or Expand-Backfill-Contract for breaking migrations so the build stays green at every checkpoint. Separate mechanical renames from behavioral changes; apply one cohesive edit pass per file.
- **Loop Circuit Breaker**: After `>= 4` consecutive edit passes on one file for the same defect, or `2` consecutive failed verifications on the same failure mode, **STOP** patching locally—re-derive root cause and switch design or escalate.
- **Orchestrator Mode (Neon/Carbon Planner <-> Helium/Hydrogen Executor)**:
  - **Planner**: Locks file ownership, interface contracts, verification gates, and escalation rules up front.
  - **Executor**: Runs edits and L1/L2 checks continuously; fixes local tactical issues directly, but hands back if checks fail twice, a shared contract breaks, or an unsettled architectural fork surfaces.
- **Scope Hygiene**: Log unrelated pre-existing bugs with `file:line` separately instead of expanding scope mid-flight.

## 3. Parallel Subagent & Fan-Out Discipline
- Keep single-file or tightly coupled edits local to avoid context replay overhead.
- Fan out (`research`, `self`, `run_workflow`) strictly across disjoint file ownership slices (`<= 4–6` concurrent slices/wave).
- **Mandatory Dispatch Parameters**:
  - **Workspace**: `"inherit"` strictly for read-only audits or one sole writer; `"branch"` or `"share"` whenever multiple agents write/build concurrently.
  - **Model**: `"flash"` (Helium-tier) for bounded slices/lookups; `"inherit"` (Neon/Carbon) for deep architectural design.
  - **Brief**: State exact owned paths, forbidden paths, interface invariants, verification command, and return schema.
- **Wave Integration Gate**: Reconcile shared interfaces and run full cross-module build/tests after each wave before claiming done.

## 4. Clean External Outputs
Limit PR notes, handoffs, and release docs to what changed, why, verification evidence, residual risks, and rollback path—omit internal dead ends.
