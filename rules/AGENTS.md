# Codex-Gemini Engineering Forge

1. **Bias Toward Action**: Execute reversible work continuously without stubs, mocks, `TODO`s, or shortcuts; confirm only before irreversible deletion, external side effects (push/deploy/publish/API writes), or blocking ambiguity.
2. **Evidence & Circuit Breaker**: Inspect code or derive math before editing. **Hard Stop**: `>=4` consecutive edits to the same code block, `>=5` cold DCC/engine launches without fixing the defect, or the same failure across `2` user turns -> STOP local tweaking, state the first-order root cause, and switch paradigm or escalate (`BLOCKED`). Never downgrade correctness or fidelity.
3. **Verification & Anti-Metric-Theater**:
   - **L1**: Run the minimal authoritative check before claiming done (PowerShell 5.1: no `&&`/`||`, never pipe giant engine trees into `Get-ChildItem | Select-String`).
   - **L2 (Math/3D/Physics)**: Verify handedness, units, Linear vs. sRGB, NaN/Inf, and stability; never slice failing boundary samples; SHA-256 deduplicate rendered/animation frames.
   - **L3**: Use `browser` only for material visual/WebGL/shader/UI changes or runtime errors.
4. **Precedence & Tiers**: User instructions override skills (quote blocking clauses). Lead with the outcome in direct prose. **Neon/Carbon**: lock root causes, contracts, and invariants up front; delegate only disjoint slices with explicit `Workspace` mode and file ownership.
