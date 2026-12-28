# Unified Multimodal, Diffusion / Flow-Matching Algorithms & DiT Systems

Focus on **architecture mathematics, continuous-trajectory RLVR, and DiT systems acceleration** (for ComfyUI pipelines, ControlNet routing, and VLM critic loops, hand off to `llm-diffusion-studio`).

---

## 1. Unified MLLM + Diffusion / Flow-Matching Matrix (2025–2026)

| Paradigm | Pattern | Attention / Routing | Strength | Core Failure Mode & Fix |
| :--- | :--- | :--- | :--- | :--- |
| **AR + Flow Hybrid** | **Transfusion** / **Show-o2** | Single Transformer: causal text + **bidirectional visual latent blocks**; joint CE + Flow loss | Native interleaved reasoning/editing without VQ distortion | **Gradient interference**: noisy flow grads swamp LM grads -> modality-specific RMSNorm/QKV + grad-norm matched $\lambda_{\text{FM}}/\lambda_{\text{LM}}$ |
| **Mixture-of-Transformers (MoT)** | **BAGEL**-style dual pathway | Shared global self-attention; **decoupled FFN/QKV/Norm** per modality (ViT semantics vs VAE/DiT pixels) | Eliminates semantic-understanding vs pixel-synthesis conflict | 2× VRAM & data-mix sensitivity -> warm-start from pretrained MLLM+DiT; balance interleaved data ratios |
| **Decoupled Encoders** | **Janus-Pro** / Dual-Tokenizer | Separate semantic encoder (SigLIP/ViT) vs generation tokenizer on one backbone | Low-cost fix for semantic-vs-reconstruction clash | Discrete VQ AR lags continuous Flow-DiT on fine texture/OCR -> pair with continuous Flow head |
| **Frozen MLLM + Bridge → MMDiT** | **MetaQueries** / MLLM→MMDiT (Flux/SD3.5/Qwen-Image) | Learnable queries or penultimate MLLM states projected via MLP/Q-Former into MMDiT attention | Best quality/GPU-hr (ideal for **T1/T2**); reuses top MLLM + MMDiT | Bridge bottleneck loses layout/small text -> inject multi-layer MLLM features + 2D RoPE / regional masks |
| **Next-Scale / Masked Continuous** | **VAR** / **MAR** | Coarse-to-fine scale or masked Transformer + per-token diffusion MLP | Fast sampling, zero discrete VQ codebook collapse | Exposure bias across scales -> stochastic teacher forcing / noise aug on coarse scales |

---

## 2. Flow Matching & MMDiT Mathematical Invariants

Check these exact invariants before debugging prompts or samplers:
1. **Rectified Flow Convention**: Path $x_t=(1-t)x_0+t\epsilon$, target velocity $v^*=\epsilon-x_0$ (verify codebase $t=0/1$ sign!). Sample $u\sim\mathcal{N}(\mu,\sigma^2),\,t=\sigma(u)$ (**Logit-Normal**) during training to focus capacity on mid-SNR structure steps.
2. **Resolution-Dependent Timestep Shift (Critical for High-Res/Video)**: Higher $H\times W\times F$ raises SNR at fixed $t$, breaking global layout if unshifted. Apply:
   $$t' = \frac{s \cdot t}{1 + (s - 1) t}, \qquad s \propto \sqrt{\frac{N_{\text{tokens}}}{N_{\text{ref}}}}$$
   (or Flux dynamic shift $\mu(N_{\text{tokens}})$). Re-calibrate $s$ whenever scaling 512px → 1K/2K or image → video.
3. **VAE Calibration**: Modern 16-ch VAEs (Flux/SD3.5/Wan/HunyuanVideo) require **both** `shift_factor` and `scaling_factor`: $z=(z_{\text{raw}}-\text{shift})\cdot\text{scale}$. For causal 3D video VAEs ($(F,H,W)\to(1+(F-1)/4,H/8,W/8)$), verify frame-0 non-causal padding invariant.
4. **CFG vs Guidance-Distilled**: Standard MMDiT uses 2× NFE CFG; guidance-distilled checkpoints (e.g. Flux-Dev) inject `guidance_scale` via AdaLN at **1× NFE**—double-batch CFG wastes 2× compute and over-saturates.

---

## 3. Continuous-Trajectory RLVR (`Flow-GRPO` / `DanceGRPO`)

Deterministic Flow ODEs ($dx_t=v_\theta(x_t,t)dt$) lack stochastic exploration and tractable policy log-probs.

### 3.1 Marginal-Preserving ODE → SDE Conversion
Convert the Flow ODE to an equivalent reverse-time SDE during RL rollout:
$$dx_t = \left[v_\theta(x_t, t) + \frac{\sigma_t^2}{2 t}\big(x_t + (1-t)v_\theta(x_t, t)\big)\right]dt + \sigma_t \, d\bar{w}_t$$
- Euler–Maruyama gives Gaussian transition $p_\theta(x_{t-\Delta t}\mid x_t)=\mathcal{N}(\mu_\theta, \sigma_t^2\Delta t\,I)$ and exact closed-form $\log\pi_\theta$ for group-relative advantages $A_i=r_i-\bar{r}$ (`G=8–24` trajectories/prompt, unnormalized Dr.GRPO advantage).
- Clamp $\sigma_t=a\sqrt{t/(1-t)}$ near $t\to 0,1$ to prevent variance blowup.

### 3.2 Verifiable Visual Rewards & Anti-Hacking
- **Programmatic / Hybrid Verifiers**: OCR exact-match, object-detector layout IoU + counts (GenEval/DPG), pose/depth reprojection, Face/ID cosine alongside aesthetic/VLM scorers.
- **Reward Hacking Guardrails**: Unlike text RLVR, continuous visual RL rapidly over-saturates or mode-collapses at $\beta_{\text{KL}}=0$. Enforce **$\beta_{\text{KL}}>0$** vs frozen $v_{\text{ref}}$, track **multi-seed diversity (LPIPS / DINOv2 dispersion)**, validate on a **held-out unseen reward model**, and train selectively on structure-forming mid/early timesteps.

---

## 4. DiT & Video Generation Systems Acceleration

High-res/video DiT is **attention-compute bound** ($S=F'H'W'\in[30\text{K},150\text{K}]$ tokens):

| Lever | Mechanism | Speedup | Failure Mode & Guardrail |
| :--- | :--- | :--- | :--- |
| **Trajectory Distillation** | Reflow, Consistency, DMD2/Adversarial | 28–50 → 4–8 NFE (4–8×) | Texture/diversity loss if teacher-student CFG mismatches |
| **Feature Caching** | **TeaCache / TaylorSeer / First-Block-Cache**: reuse or Taylor-extrapolate DiT residual when change $<\tau$ | 1.5–2.5× (training-free) | High $\tau$ causes video ghosting or blurred OCR -> calibrate $\tau$ vs LPIPS/OCR, never skip first/last 2 steps |
| **3D Sparse Attention** | **Radial / STA / Sparse VideoGen / FlexAttention**: spatio-temporal local tiles + sparse global blocks | 2–5× at $S\ge 32\text{K}$ | Must align to `64×64`/`128×128` FlashAttention tiles or overhead erases FLOP cut |
| **Sequence Parallelism (T2/T3)** | **USP Hybrid**: DeepSpeed-Ulysses (head All-to-All inside NVLink) + Ring Attention (P2P KV across nodes) | Linear scaling past $S>100\text{K}$ | Enforce `num_heads % sp_degree == 0`; overlap Ring P2P with FlashAttention |
| **Low-Precision DiT** | **FP8 (`W8A8`) / NVFP4 (`sm100/sm120`) / SVDQuant** (4-bit + low-rank 16-bit outlier branch) | 1.6–2.8× & 50–70% VRAM | Keep timestep/AdaLN modulation, patch embed, and final proj in BF16/FP32; verify tiny text/skin visually |

**Compute-Tier Map**: **T1 (4090/5090)**: Frozen MLLM + LoRA/Connector + FP8/SVDQuant + TeaCache + VAE tiling; **T2 (8× H100/B200)**: USP + Flow-GRPO + native FP8/NVFP4 + FlexAttn sparse video; **T3 (Multi-Node)**: Transfusion/MoT pretraining with grad-norm balancing + USP + FSDP2.
