---
name: deep-refactor-horizon
description: Drift-resistant execution protocol for multi-file software refactors, architecture migrations, and long-horizon tasks across Gemini Neon/Carbon (planning), Helium/Hydrogen (fast execution), and Antigravity Orchestrator. Load when modifying 3+ files, restructuring modules, or coordinating parallel subagents.
---

# Long-Horizon Refactor & Architecture Execution

Apply this protocol for multi-file refactors, architectural changes, cross-module migrations, or sustained debugging sessions.

## 1. Up-Front Contract (Internalize Before Editing)
Establish four concrete anchors from the codebase before touching files:
- **Goal**: Exact observable end state and affected consumers.
- **Invariants**: Public APIs, data schemas, rendering/physics contracts, or tests that must remain unbroken.
- **Scope**: Minimal set of files to edit; leave unrelated code untouched.
- **Done When**: Exact commands (`typecheck`, build, targeted tests) that prove completion.

## 2. Drift Prevention, Circuit Breaker & Orchestrator Handoff
- Inspect every caller and dependency before changing a shared signature; prefer one cohesive edit pass per file rather than fragmented micro-edits.
- Keep the codebase buildable at clean checkpoints so regressions are immediately attributable.
- **Loop Circuit Breaker**: If a file requires `>= 4` consecutive edit passes to resolve the same failure, STOP patching locally—re-derive the root cause from first principles or switch design approach.
- **Orchestrator mode (Neon/Carbon Planner <-> Helium/Hydrogen Executor)**:
  - **Planner**: Define explicit file ownership, interface contracts, verification commands, and escalation triggers up front.
  - **Executor**: Execute edits and checks continuously without stalling on verifiable details; fix local tactical errors directly, but hand back to the Planner if a verification step fails twice, a dependency contract breaks, or an unsettled architectural decision surfaces.
- If a refactor uncovers an unrelated pre-existing bug outside scope, complete the scoped goal cleanly and report the separate finding with exact file/line references.

## 3. Parallel Subagent Discipline (Helium-Optimized)
- Keep single-file, small, or tightly coupled edits in the current agent to avoid unnecessary context replay.
- Fan out to subagents (`research`, `self`, `run_workflow`) only when subtasks are genuinely independent with non-overlapping ownership.
- **Mandatory Dispatch Parameters**:
  - **Workspace Mode**: Use `Workspace: "inherit"` strictly for read-only lookups/audits or a single writer; use `Workspace: "branch"` or `"share"` whenever multiple subagents write/build concurrently to prevent race collisions.
  - **Model Tier**: Pass `Model: "flash"` (or Helium-tier) for bounded lookups/slices and `Model: "inherit"` (Neon/Carbon) for deep architectural analysis.
  - **Fan-Out Budget**: Cap concurrent fan-out to `<= 4–6` disjoint slices per wave (avoid runaway subagent trees that burn quota and fragment context).
  - **Brief Contract**: Specify exact target files/boundaries, non-overlapping ownership, expected return format, and completion criteria.

## 4. Clean External Outputs
Separate internal debugging deliberations from audience-facing docs, commit messages, PR descriptions, or release notes: state what changed, why, how it was verified, and any assumptions or follow-ups—omit internal dead ends.
