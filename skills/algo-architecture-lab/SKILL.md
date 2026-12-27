---
name: algo-architecture-lab
description: AI-driven algorithm design, ML/DL architecture innovation, computational geometry/graph optimization, and high-performance computing (C++/Rust/CUDA/SIMD/profiling) lab. Load when inventing or improving algorithms/neural architectures, diagnosing performance bottlenecks, or running controlled baseline-vs-ablation benchmarks.
---

# Algorithm, ML Architecture Discovery & HPC Lab

Turn Gemini's analytical reasoning into disciplined scientific invention: diagnose the true structural bottleneck, synthesize mathematically grounded improvements, and prove gains with controlled, reproducible benchmarks.

## 1. Bottleneck & Structural Diagnosis (Before Ideating)
Never optimize or redesign blindly. First classify the limiting factor:
- **Algorithmic / Asymptotic**: Super-linear time/space ($O(N^2)$ search, redundant recomputation, suboptimal graph/spatial index, poor convergence rate).
- **ML / Statistical**: Representation/inductive-bias mismatch, optimization instability/gradient pathology, data distribution shift, context/attention scaling, or sample inefficiency.
- **Systems / Hardware (Roofline)**: Memory-bandwidth bound vs compute-bound, cache misses/AoS-vs-SoA layout, branch divergence, synchronization/lock contention, PCIe/host-device transfer overhead, or Python interpreter dispatch overhead.

## 2. SOTA Grounding & First-Principles Synthesis
1. **Sniff the Frontier**: For ML architectures, numerical solvers, or modern algorithmic domains, run 1 focused `doc-sniffer` Fast Web Sniff (`sniff.js "<query>" arxiv|hf|github` or `search_web`) to anchor current SOTA and avoid reinventing superseded baselines.
2. **Failure-Mode Decomposition**: Explicitly state *why* the current algorithm/architecture fails on the target domain scenario (mathematical, geometric, statistical, or hardware cause).
3. **Structured Candidate Matrix**: Propose 2–3 **structurally distinct** hypotheses (not cosmetic hyperparameter tweaks), specifying for each:
   - Core mechanism & theoretical justification (complexity, approximation bound, inductive bias, or memory access pattern).
   - Expected failure modes, edge cases, and implementation risk.
   - Falsifiable prediction (what metric must move and by how much to validate the hypothesis).

## 3. Reproducible Baseline First
Before writing the novel algorithm/architecture:
- Lock a deterministic, seeded **Baseline** implementation.
- Lock an authoritative **Benchmark Harness** covering: realistic workload distribution, adversarial/boundary edge cases (empty, degenerate, extreme scale, ill-conditioned), exact correctness oracle (brute-force reference or invariant check), and timing/memory warmup protocol.

## 4. Controlled Ablation & HPC Profiling
Evaluate every change scientifically:
1. **Correctness First**: Assert exact or bounded-tolerance equivalence against the oracle across randomized and boundary inputs before timing.
2. **Ablation Table**: Compare `Baseline` vs `+Change A` vs `+Change A+B` on identical seeds, splits, and hardware; isolate which component actually drove the win.
3. **HPC Profiling Discipline**:
   - Measure before rewriting (CPU profiler / perf / Tracy / PyTorch Profiler / Nsight / memory allocator stats).
   - Optimize in order of leverage: Algorithm & Data Structure (BVH/KD-Tree/CSR/SoA/batching) -> Memory Locality & Zero-Alloc Hot Paths -> Vectorization (SIMD/AVX2/NEON) / Multi-threading -> GPU Compute (CUDA/Triton/WGSL/HLSL).
   - Pin thread counts, warm up JIT/caches, report median + p95 latency and peak RSS/VRAM (never single-run cherry-picks).

## 5. Anti-Goodhart & Circuit Breaker
- Reject data leakage, test-set peeking, cherry-picked random seeds, unverified complexity claims, or micro-optimizations that break numerical accuracy or maintainability for <5% gain.
- If a candidate design fails to beat baseline after `>= 4` iterations, STOP patching constants—re-examine the structural bottleneck hypothesis and pivot to a different algorithmic family.
