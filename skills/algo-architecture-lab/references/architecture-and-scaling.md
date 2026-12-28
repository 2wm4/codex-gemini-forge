# Architecture Discovery, Hardware Co-Design & Scaling Extrapolation

Diagnose the limiting mathematical or hardware term first, co-design mechanisms with memory/interconnect physics, and verify scale-invariance before scaling up.

---

## 1. Bottleneck-to-Architecture Selection Matrix (2025–2026 SOTA)

| Structural Bottleneck | Dominant SOTA Mechanism | Complexity / Memory Delta | Failure Modes & Guardrails |
| :--- | :--- | :--- | :--- |
| **Long-context KV wall** (`>32K–1M` decode BW bound) | **MLA** (Multi-head Latent Attention): low-rank KV $c_t^{KV}\!\in\!\mathbb{R}^{d_c}$ + decoupled RoPE $k_t^R$; absorb $W^{UQ}W^{UK\top}$ at decode | Cuts KV footprint 80–93% vs MHA while matching capacity | Decoupled RoPE dims don't absorb; verify fused MLA kernel (`FlashMLA`/`FlashInfer`) or HBM traffic regresses |
| **Quadratic prefill** (`64K–1M` tokens) | **NSA** (Native Sparse Attention) / **DSA**: hardware-aligned 3-branch (coarse block compress + fine block select + local sliding window) | Sub-quadratic prefill & decode on 64–128 tok SRAM tiles | Unaligned token sparsity wastes Tensor Cores; train end-to-end (post-hoc pruning hurts multi-hop recall) |
| **Multi-million stream / linear memory** | **SSM / Delta Hybrids**: **Mamba-2** (SSD) or **Gated DeltaNet** ($S_t=\alpha_t S_{t-1}(I-\beta_t k_t k_t^\top)+\beta_t v_t k_t^\top$) interleaved with GQA/MLA (3:1–7:1) | $O(N)$ time, $O(1)$ recurrent state per linear layer | Pure linear/SSM lags exact copying & MQAR -> retain periodic full-attention layers + passkey stress probe |
| **Online state capacity** | **TTT / Titans / Fast-Weight Memory**: inner gradient-descent update on matrix/MLP state over key-value stream | Higher associative capacity per byte than linear decay | Inner-loop instability -> chunk parallel mini-batches (`C=16–64`) with bounded step gate & weight decay |
| **Dense capacity vs FLOPs/token** | **Fine-Grained MoE + Aux-Loss-Free**: shared dense + many small routed experts (3–12% active); $b_i \leftarrow b_i + \gamma\,\text{sign}(\bar{c}-c_i)$ | Decouples $N_{\text{tot}}$ from active FLOPs $6 N_{\text{act}} D$ | All-to-All EP comm hurts on T1/PCIe; VRAM scales with $N_{\text{tot}}$; MoE RLVR flips routing (`training-and-rlvr-systems.md`) |
| **Fixed-depth reasoning** | **RLVR Variable CoT** + verifier search (Best-of-N/MCTS) OR **Recurrent Latent Depth** (looped shared blocks / Coconut) | Trades test-time tokens/loops for log-linear accuracy gains | Fails if base `pass@k = 0`; allocate test-time compute adaptively by difficulty/uncertainty |
| **Graphs, molecules & 3D fields** | **Equivariant GNNs** ($E(n)$/SE(3) EGNN, MACE) or **Graph Transformers (GPS)** + LapPE/RWSE + rewiring | Enforces physical symmetries; cuts sample complexity | Over-squashing & over-smoothing past depth 6 -> add virtual global nodes, residual norm scaling, or spectral rewiring |
| **Spatial search, collision, ANN** | **SAH-BVH / LBVH** (Morton codes, 4/8-wide SIMD); **HNSW / DiskANN / IVF-PQ** (>20D); **CSR/BSR** sparse math | $O(N^2)\!\to\!O(N\log N)$ build, $O(\log N)$ query | Co-located primitives collapse BVH depth -> centroid fallback; KD-tree fails >20D -> HNSW/IVF |

*(For Unified MLLM + Diffusion / Rectified Flow / MMDiT / Video DiT, load `multimodal-diffusion-flow.md`.)*

---

## 2. Architecture–Hardware Co-Design Equations

Validate any proposed architecture against memory/compute physics before coding:

1. **KV-Cache vs Weight Footprint (Decode)**:
   $$\text{Bytes}_{\text{KV}}(B,S) = 2 B S L \, d_{\text{kv\_eff}} \, b_{\text{kv}}, \qquad \text{Bytes}_{\text{W}} = N_{\text{act}} \, b_w$$
   - GQA: $d_{\text{kv\_eff}} = n_{\text{kv}} d_h$; MLA: $d_{\text{kv\_eff}} = (d_c + d_h^R)/2$.
   - **Rule**: When $\text{Bytes}_{\text{KV}} > \text{Bytes}_{\text{W}}$ at target $(B, S)$, shrinking FFN weights won't accelerate decode—shrink KV (MLA, linear hybrids, FP8/NVFP4 KV) first.
2. **Decode Arithmetic Intensity & MoE Starvation**:
   - Dense GEMV at batch $B$ and $b_w$ bytes/param has $I \approx 2B/b_w$ FLOP/B (BF16: $I\approx B$; FP8: $I\approx 2B$). Decode stays memory-BW bound until $B \gtrsim I^* b_w / 2$.
   - MoE splits batch across $E$ experts ($B_{\text{exp}} \approx Bk/E$); when $B_{\text{exp}} \ll 64$, grouped GEMM under-utilizes Tensor Cores.
3. **Prefill Attention-vs-FFN Crossover**:
   - FLOPs/token $\approx 6 N_{\text{act}} + 12 L S d_{\text{model}}$. Attention dominates past $S \gtrsim 6 d_{\text{model}}$ (dense); beyond this, NSA/block-sparse or SSM hybrids beat FFN pruning.
4. **Mandatory Structural Invariant Tests**:
   - **Causal Non-Leakage**: Perturb token $t+1$; assert $\max_{i \le t}\|y_i - y'_i\|_\infty = 0$ (deterministic mode).
   - **Equivariance**: Random $(R,t)\in\text{SE}(3)$; assert $\|f(Rx+t)-(Rf(x)+t)\|_\infty < 10^{-5}$ (FP32).
   - **Asymptotic Slope**: Benchmark $S\in\{1\times,2\times,4\times\}$; confirm empirical slope matches $O(N)$ vs $O(N^2)$.

---

## 3. Compute-Tiered Proxy Scaling & Extrapolation

### 3.1 Proxy Ladder by Compute Tier
- **T1 Workstation (24–32 GB)**: 50M–350M proxies across 3 budgets ($C_0, 4C_0, 16C_0$) + mechanistic probes (MQAR, parity, modular math, passkey). Measure held-out **BPB** + synthetic curves—never 0%-accuracy hard reasoning benchmarks.
- **T2 Single-Node (8× H100/B200)**: 350M–3B IsoFLOP sweeps (`>=5` sizes/budget across 3 budgets) + real NVLink TP/CP/EP comm profiling.
- **T3 Multi-Node**: Fit scaling exponents $(\alpha,\beta,L_\infty)$ at 1B–7B before 30B+ runs; benchmark inter-node EP All-to-All overlap at real EP degree.

### 3.2 Dual Frontier: IsoFLOP + Iso-Inference
- Chinchilla training-optimal sits near $D/N\approx 20$, while serving-optimal production models over-train to $D/N\in[100,1000+]$.
- Compare candidates on **both**: (1) **IsoFLOP** validation BPB across `>=3` compute budgets ($1\times,4\times,16\times$), fitting $L(C)=L_\infty+A C^{-\alpha}$ with Huber loss and checking largest-point residuals; and (2) **Iso-Latency / Iso-VRAM** quality at target serving $(B,S)$.

### 3.3 Hyperparameter Transfer (`μP` / `CompleteP`)
Standard Parameterization shifts optimal LR with width $d$ or depth $L$, silently falsifying rankings under one fixed LR.
- Adopt **`μP`** (scale hidden AdamW LR $\propto 1/m_d$) or **`CompleteP`** (joint width+depth scaling with $1/\sqrt{L}$ residuals).
- **3-Width Coordinate Check**: Run $d\in\{256,512,1024\}$ for 100 steps; assert activation $\text{RMS}(h_l)$ and update $\text{RMS}(\Delta h_l)$ overlap within $\Theta(1)$.
- **Minimum Fairness Gate**: Even without `μP`, sweep `>=3` log-spaced LRs per architecture at proxy scale.

### 3.4 Proxy Non-Transfer Red Flags
1. **Emergent RLVR**: Needs base `pass@k > 0`; validate architecture on BPB/probes at T1/T2, verify RLVR at $\ge 1.5\text{B–}7\text{B}$.
2. **MoE EP Comm**: Small single-GPU proxies mask router specialization and cross-node All-to-All latency.
3. **Long-Context Extrapolation**: 4K PPL does not predict 128K retrieval; run RULER/MQAR at $4\times–16\times$ train length.
