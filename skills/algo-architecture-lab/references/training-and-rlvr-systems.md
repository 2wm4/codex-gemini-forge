# Training Stability, Low-Precision Physics & RLVR Post-Training Systems

Treat every loss spike, gradient drift, MoE collapse, or RL reward hack as a deterministic numerical or systems bug—never blindly cut LR and pray.

---

## 1. Pre-Training Stability & Low-Precision Triage

| Symptom | Root Cause | Telemetry Check | Verified 2025–2026 Fix |
| :--- | :--- | :--- | :--- |
| **Sudden loss spike** | Attention logit blowup ($\max QK^\top/\sqrt{d_k}>50$); bad shard; slow AdamW $\beta_2$ | Layer `max_attn_logit`, pre-clip `grad_norm`, batch IDs | **QK-Norm** or **QK-Clip** (Kimi K2: rescale $W_Q,W_K$ when logit $>\tau$; preserves MLA absorption); output **z-loss** ($10^{-4}\log^2 Z$); AdamW $\beta_2=0.95$ |
| **Early BF16 plateau** | 7-bit mantissa underflows updates when $|\eta\Delta w|<2^{-8}|w|$ | Nonzero update fraction; FP32 vs BF16 master check | **FP32 master weights & optimizer** (or stochastic rounding); RMSNorm/Softmax/RoPE/CE in FP32 |
| **FP8 divergence** | Per-tensor delayed scaling clipped by SwiGLU/residual outliers | Activation kurtosis & amax overflow rate | **Blockwise FP8** (`1×128` act, `128×128` weight, DeepSeek-V3); keep embeds, router, softmax, norms, `lm_head` in BF16/FP32; FP32 Wgrad accum |
| **Slow grad drift** | Pre-LN residual variance grows $\propto L$ | Layer hidden RMS & $\|\Delta W\|/\|W\|$ (healthy $\sim 10^{-3}$) | Init residual output proj by $1/\sqrt{2L}$; **Peri-LN / Sandwich-LN**; check `μP`/CompleteP |
| **MoE collapse** (>50% load skew) | Rich-get-richer loop or aux loss fighting CE loss | `expert_load_max/mean`, Gini, dropped token % | **Aux-Loss-Free Bias** $b_i\leftarrow b_i+\gamma\,\text{sign}(\bar{c}-c_i)$ ($\gamma\!\approx\!10^{-3}\!\to\!0$ in decay) + tiny seq-aux ($10^{-4}$) + router z-loss |
| **Muon blowup** | Newton-Schulz applied to 1D norms/biases or sparse embeds | Weight spectral norm & `max_attn_logit` | **Muon strictly on 2D hidden weights**; **AdamW** on embeds/`lm_head`/norms/biases; scale $\sqrt{\max(1,d_{\text{out}}/d_{\text{in}})}$ + decoupled WD + **QK-Clip** |

**Mandatory Telemetry (Every 10–50 Steps)**: `loss`, `z_loss`, `grad_norm_pre_clip`, `clip_fraction`, `lr`, `max_attn_logit`, `update_rms_ratio`, `nan_inf_count`, MoE `load_max/mean` & `router_entropy`. Prefer **WSD (Warmup–Stable–Decay)** schedule to branch cooldown ablations cheaply.

---

## 2. SFT & Offline Preference Optimization (DPO / SimPO)
1. **Packing Cross-Doc Leakage**: Reset `position_ids` and pass block-diagonal masks (`cu_seqlens` / `FlexAttention` `BlockMask`). **Gate**: Edit doc 2 -> bit-identical logits on doc 1.
2. **Prompt Masking**: Mask prompt/system/tool tokens to `-100`; keep assistant stop tokens (`<|im_end|>`) supervised.
3. **DPO Likelihood Displacement**: Both $\log\pi(y_w)$ and $\log\pi(y_l)$ drop while margin grows, harming math/code. Log `chosen_logp`, `rejected_logp`, `margin` separately; add SFT NLL anchor ($\lambda_{\text{NLL}}\in[0.05,0.2]$), drop near-tie pairs, keep $\beta_{\text{DPO}}\in[0.05,0.1]$.

---

## 3. RLVR Deep Water (GRPO → DAPO / Dr.GRPO / GSPO & Systems Drift)

Critic-free group RL estimates advantages from $G$ rollouts $\{o_i\}_{i=1}^G$ per prompt. Fix these **5 exact 2025–2026 pathologies**:

| RLVR Pathology | Telemetry Signature | Root Cause | SOTA Fix (2025–2026) |
| :--- | :--- | :--- | :--- |
| **Entropy Collapse** | Policy entropy $\to 0$; `pass@16` collapses to `pass@1` | Symmetric clip $[1-\epsilon,1+\epsilon]$ suppresses exploratory low-prob tokens | **DAPO Clip-Higher**: $\epsilon_{\text{low}}=0.20,\;\epsilon_{\text{high}}=0.28$; track entropy floor |
| **Dead Zero-Var Batches** | High % all-1 or all-0 prompt groups ($A_i\equiv 0$) | Effective batch shrinks as easy prompts saturate | **Dynamic Sampling**: oversample rollouts & filter zero-variance groups to fill batch |
| **Length & Difficulty Bias** | Wrong rollouts ramble to cap; easy prompts dominate | Vanilla GRPO divides by $|o_i|$ and by $\text{std}(r)$ | **Dr.GRPO / Token-Level Loss**: unnormalized $A_i=r_i-\bar{r}$, constant/batch-token norm + **Overlong Soft Shaping** |
| **MoE Routing Flip** | Token ratio $r_t$ explodes only on MoE after few steps | Small weight updates flip top-$k$ routed experts between rollout & update | **GSPO**: sequence-level geometric-mean ratio $s_i(\theta)=\left(\frac{\pi_\theta(o_i|q)}{\pi_{\text{old}}(o_i|q)}\right)^{1/|o_i|}$ + seq clip; OR **Rollout Routing Replay (R3)** |
| **Train–Rollout Drift** | Step-0 $\max_t|\log\pi_{\text{train}}-\log\pi_{\text{rollout}}|>0.1$; KL spikes/NaN | Rollout (vLLM/SGLang FP8/FA3/dynamic batch) vs trainer (FSDP BF16/SDPA) & non-batch-invariant reductions | Log `max_abs_logp_diff` & `kl_rollout_train`; align kernels/precision, apply **Truncated Importance Sampling (TIS)** ($\min(r_t, C_{\text{TIS}})$), or batch-invariant reductions |

### KL Control & Reward Hacking Forensics
- **KL Budget**: Verifiable math/code RLVR uses $\beta_{\text{KL}}\in[0,10^{-3}]$ + asymmetric clip + entropy watch; rewind if KL climbs while held-out verifier stalls.
- **Rollout Audit (Every N Steps)**: Inspect 20 high-reward + 20 longest rollouts for hardcoded test bypasses, parser/regex exploits, or verbosity hacking. **Hard Gate**: Always evaluate on an **unseen held-out verifier** isolated from rollout rewards.

---

## 4. Compute-Tier Memory & Parallelism Recipes

Verify VRAM fits before launch ($\text{Weights}+\text{Grads}+\text{Opt}+\text{Act}+\text{KV}$; unsharded AdamW mixed-precision $\approx 16\text{ B/param}$ + activations):
- **T1 Workstation (24–32 GB)**: QLoRA (NF4/FP8 base + BF16 LoRA) or `<=3B` full FT with **Activation Checkpointing + Chunked Fused Cross-Entropy** (never materialize `[B*S,V]` FP32 logits) + `8-bit AdamW`/CPU offload. RLVR: sequential colocated rollout/trainer + `empty_cache()`, `G=4–8`.
- **T2 Single-Node (8× H100/H200/B200)**: **FSDP2** (`fully_shard`/DTensor) for `7B–32B`; intra-NVLink **TP** (`<=8`) for `70B`; **CP (Ring)** for `S>=32K`. RLVR: colocated or `4+4` split vLLM/SGLang + FSDP2 with fast NCCL weight sync & `max_abs_logp_diff` gate.
- **T3 Multi-Node**: **5D Parallelism** (`TP` intra-NVLink, `EP` + **DeepEP** overlapping All-to-All with backward GEMMs, `PP` 1F1B/Zero-Bubble, `DP/FSDP2`, `CP`). RLVR: async off-policy pools with strict staleness cap ($\Delta\text{step}\le K_{\max}$) + GSPO/TIS correction.
