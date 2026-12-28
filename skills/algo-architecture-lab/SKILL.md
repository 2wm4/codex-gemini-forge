---
name: algo-architecture-lab
description: First-principles AI research, ML/DL & multimodal/diffusion architecture innovation, RLVR post-training, CUDA/Triton/HPC kernels, geometry/graph algorithms, and FDR-controlled ablation gating across workstation-to-cluster tiers. Load for architecture design, training/RLVR bugs, kernel/serving speedups, or ablation gating.
---

# AI Research, Architecture Discovery & ML Systems Lab

Diagnose the structural bottleneck first, calibrate to the active compute tier, synthesize mathematically grounded designs, and prove gains with leak-free, FDR-controlled ablations.

## 1. Compute-Tier Triage
| Tier | Hardware | Default Strategy |
| :--- | :--- | :--- |
| **T1 Workstation** | 1–2× RTX 4090/5090 (`sm89`/`sm120`, 24–32 GB, Win/WSL2) | 50M–1.5B proxy / QLoRA / Chunked-CE / Act-Ckpt; W4A16/FP8/NVFP4; pin `triton-windows` |
| **T2 Single-Node** | 8× H100/H200/B200 (`sm90`/`sm100`, NVLink, Linux) | 1B–14B / FSDP2+TP+CP; blockwise FP8 & NVFP4; FA3/FA4 + colocated/split RLVR |
| **T3 Multi-Node** | `>=2` nodes (IB/RoCE + NVLink) | Scaling-Law / 5D Parallel (DP+TP+PP+CP+EP) + DeepEP; Disaggregated P–D serving |

## 2. Bottleneck Router (Load Only Needed References)
| Active Bottleneck / Domain | Reference |
| :--- | :--- |
| Architecture/inductive bias (MLA/NSA/Mamba-2/DeltaNet/MoE/GNN/BVH), Co-design, IsoFLOP & `μP`/CompleteP | [architecture-and-scaling.md](./references/architecture-and-scaling.md) |
| Unified MLLM+Diffusion (Transfusion/MoT/Janus-Pro), Rectified Flow/MMDiT, Flow-GRPO RLVR, DiT caching/sparse/USP | [multimodal-diffusion-flow.md](./references/multimodal-diffusion-flow.md) |
| Pretraining (QK-Norm/Clip, blockwise FP8, Muon, Aux-Loss-Free MoE), SFT/DPO, RLVR (DAPO/Dr.GRPO/GSPO) & drift | [training-and-rlvr-systems.md](./references/training-and-rlvr-systems.md) |
| Roofline, Hopper/Blackwell (`sm90`/`sm100`/`sm120`), `torch.compile`/FlexAttn, Triton 3.3+/CuTe, SIMD, KV/NVFP4/P–D | [hpc-kernels-and-inference.md](./references/hpc-kernels-and-inference.md) |
| Factorial manifests, small-seed Permutation/Bootstrap CI, Holm–Bonferroni/BH-FDR, Effect Size, Pareto & Anti-Goodhart | [ablation-and-eval-rigor.md](./references/ablation-and-eval-rigor.md) |
| Zero-dependency statistical ablation, multi-variant FDR & Pareto CLI (stdlib) | [ablation_stats.py](./scripts/ablation_stats.py) |

**Handoffs**: Frontier papers & PyTorch/Triton/vLLM API churn -> `doc-sniffer` (`ml-research-and-genai.md`); ComfyUI/ControlNet/VLM apps -> `llm-diffusion-studio`; Agent/RAG eval -> `llm-agent-rag-eval`; PDEs -> `scientific-multiphysics`; 3D/shaders -> `3d-graphics-rigor`.

## 3. Invention & Gating Protocol
1. **Sniff + Pin**: Run 1 targeted `search_web`/`doc-sniffer` check; log exact `torch`/CUDA/SM/driver versions.
2. **Bottleneck Equation**: State the exact math or hardware term causing error, divergence, or latency.
3. **2–3 Orthogonal Candidates**: One clean structural delta per variant with complexity/VRAM delta, failure modes, and pass threshold.
4. **Statistical Gate**: Isolate `Baseline / +A / +B / +A+B` against exact/bounded oracles and pass `python scripts/ablation_stats.py --input runs.json`.

## 4. Circuit Breaker
- Reject leakage, seed cherry-picking, unsynced CUDA timing, dropped NaN/boundary slices, or `<5%` speedups that erode quality.
- **4-Iteration Hard Stop**: After `>=4` failed tweaks, STOP patching constants—re-diagnose the structural bottleneck and switch algorithmic family.
