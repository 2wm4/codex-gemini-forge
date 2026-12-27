---
name: game-dev-forge
description: End-to-end game development protocol covering game engine architecture (UE5/Unity/Godot/custom), gameplay systems, narrative/worldbuilding/quest graph design, game feel, progression/economy balancing, and deterministic playtest verification. Load when designing game frameworks, stories/quests, or gameplay features; use aaa-3d-art-lookdev for 3D assets and 3d-graphics-rigor for shaders/physics.
---

# Game Architecture, Narrative & Gameplay Engineering Forge

Deliver coherent, playable, maintainable games—bridging creative design (core loop, story, progression) with clean engine architecture and quantitative balancing.

## 1. Design Pillars & Core Loop Contract
Before writing gameplay code or world lore, lock a concise 1-page design contract:
- **Player Fantasy & Pillars**: 2–3 non-negotiable experiential pillars that resolve every trade-off.
- **Nested Loops**: Micro loop (10–30 s action/feedback), Core loop (5–15 min objective/risk-reward), Meta loop (progression/story arc/retention).
- **Data vs Code Separation**: All tunable stats (damage, cooldowns, drop rates, economy prices, dialogue text, hitstop/coyote frames) belong in data tables / DataAssets / JSON / ScriptableObjects—never scattered magic numbers in tick functions.

## 2. Modular Game Architecture
- **Simulation vs Presentation Split**: Keep deterministic gameplay rules/state cleanly separated from VFX, SFX, camera shake, and UI widgets so core logic can be simulated headless and replayed.
- **Scalable State Patterns**:
  - Use **ECS / GAS (UE5 Gameplay Ability System) / Hierarchical FSM / Behavior Trees** for abilities, buffs/debuffs, status tags, and AI—avoid sprawling `if/else` boolean soup on character classes.
  - Enforce **Event Bus / Signals** for loose coupling between combat, inventory, quest tracker, audio, and HUD.
- **Frame-Rate Independence & Game Feel**: Use fixed-timestep or clamped `dt` simulation; explicitly model input buffering, coyote time, animation cancel windows, hitstop, and camera damping as tunable feel parameters.
- **Save/Load & Networking Readiness**: Version every save schema (`save_version`), serialize only authoritative state (recompute derived caches on load), and keep server-authoritative validation boundaries clean for multiplayer games.

## 3. Worldbuilding, Narrative & Quest Graph Rigor
When designing stories, characters, dialogue trees, or quests:
- **Dramatic Coherence**: Tie faction motives, character flaws, and environmental storytelling directly to gameplay mechanics (ludonarrative alignment).
- **Verifiable Quest/Dialogue Graphs**: Represent quests and branching narratives as explicit state graphs (nodes, preconditions, world-state flags, outcomes, fallback paths).
- **Anti-Softlock Audit**: Verify every quest graph has zero unreachable states, zero dead-end soft-locks when players act out of order, and explicit fail-forward or recovery paths.

## 4. Quantitative Balancing & Verification
- **Headless Simulation First**: For combat DPS/TTK curves, loot probabilities, gacha/crafting economies, or difficulty scaling, write a fast deterministic / Monte Carlo verification script to verify expected win rates, resource faucets vs sinks (no runaway inflation or starvation), and edge-case exploits.
- **Engine L1/L2 Checks**: Compile/typecheck cleanly, verify zero null-ref / missing-asset warnings, test save/load round-trip fidelity, and validate core loop transitions end-to-end before claiming a feature playable.
