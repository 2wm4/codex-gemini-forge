---
name: deep-refactor-horizon
description: Drift-resistant execution protocol for multi-file software refactors, architecture migrations, and long-horizon tasks across Gemini 4 Neon (orchestration) and Hydrogen (fast slices). Load when modifying 3+ files, restructuring modules, or coordinating parallel subagent work.
---

# Long-Horizon Refactor & Architecture Execution

Apply this protocol for multi-file refactors, architectural changes, cross-module migrations, or sustained debugging sessions.

## 1. Up-Front Contract (Internalize Before Editing)
Establish four concrete anchors from the codebase before touching files:
- **Goal**: Exact observable end state and affected consumers.
- **Invariants**: Public APIs, data schemas, rendering/physics contracts, or tests that must remain unbroken.
- **Scope**: Minimal set of files to edit; leave unrelated code untouched.
- **Done When**: Exact commands (`typecheck`, build, targeted tests) that prove completion.

## 2. Drift Prevention & Incremental Integrity
- Inspect every caller and dependency before changing a shared signature; prefer one cohesive edit pass per file rather than fragmented micro-edits.
- Keep the codebase buildable at clean checkpoints so regressions are immediately attributable.
- If a refactor uncovers an unexpected architectural flaw or pre-existing bug outside scope, do not silently paper over it or derail the main task: complete the scoped goal cleanly and report the separate finding with exact file/line references.

## 3. Subagent Parallelization Discipline
- Parallelize via subagents (`research`, `self`, or `run_workflow`) only when subtasks are genuinely independent, read-heavy, or span disjoint modules where parallelism saves meaningful time or improves quality.
- Do not spawn subagents for tightly coupled edits or small tasks that finish faster locally.
- Every subagent prompt must specify: exact scope, target files, expected return format, and completion boundary. Ensure all inter-agent messages and final reports are concise, legible, and properly spaced.

## 4. Clean External Outputs
When generating user-facing docs, commit messages, PR descriptions, or release notes, separate internal debugging deliberations from audience-facing facts: state what changed, why, how it was verified, and any assumptions or follow-ups—omit internal dead ends.
