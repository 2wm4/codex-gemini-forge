# HPC Roofline Profiling, CUDA/Triton Kernels & Inference Systems

Measure first, place the hot kernel on the exact accelerator Roofline, and attack bottlenecks in descending order of leverage.

---

## 1. Hardware Roofline & 2025–2026 Accelerator Microarchitecture Table

Compute kernel **Arithmetic Intensity** $I = \frac{\text{FLOPs}}{\text{Bytes from HBM/GDDR}}$ against target GPU **Ridge Point** $I^* = \frac{\text{Peak Compute}}{\text{Peak Memory BW}}$ (verify exact SKU/TDP clocks locally):

| Accelerator Tier | Arch (`sm`) | Peak Dense BF16 / FP8 / FP4 | Memory BW | Ridge $I^*$ (BF16 / FP8) | Dominant Architectural Shift |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **T1 RTX 4090** | Ada (`sm89`) | ~165–330 / ~660 / — TFLOPS | ~1.01 TB/s | ~163–327 / ~650 | FA2/FlashInfer; FP8 E4M3; `triton-windows` parity critical on Win |
| **T1 RTX 5090** | Blackwell (`sm120`) | ~419 / ~838 / ~1676 TFLOPS | ~1.79 TB/s | ~234 / ~468 | Native **NVFP4** (`E2M1` + micro-block scales); requires CUDA 12.8+ & Triton 3.3+ |
| **T2 H100 SXM** | Hopper (`sm90`) | ~989 / ~1979 / — TFLOPS | 3.35 TB/s | ~295 / ~590 | Async **TMA** + `wgmma` + warp specialization (**FlashAttention-3**) |
| **T2/T3 B200** | Blackwell (`sm100`) | ~2250 / ~4500 / ~9000 TFLOPS | ~8.0 TB/s | ~281 / ~563 | **TMEM** + `tcgen05` MMA; asymmetric SFU/exp2 scaling (**FlashAttention-4**); native NVFP4 |

| Roofline Regime | Telemetry Signature | Typical Workloads | Highest-Leverage Optimization |
| :--- | :--- | :--- | :--- |
| **Memory-BW Bound** ($I < I^*$) | `>60%` HBM BW, `<20%` Tensor util | Norms, RoPE, Softmax, activations, LLM **Decode** ($I \approx B$ in BF16) | **Kernel fusion** (SRAM residency), **quantization** (W4A16/FP8/NVFP4 weights & KV), coalesced SoA, recomputation (FlashAttn / act-ckpt) |
| **Compute Bound** ($I > I^*$) | `>60%` Tensor Core util | Large-batch GEMM, LLM **Prefill**, high-res DiT, long dense Attn | Lower-precision MMA (FP8/NVFP4), tile tuning to hardware MMA shapes, block-sparsity (NSA/STA/FlexAttn), algorithmic FLOP cuts |
| **Launch / Sync Bound** | GPU util `<40%` with idle gaps on timeline | Small-batch decode, Python control flow, `.item()`/`.cpu()` syncs | **CUDA Graphs**, `torch.compile`, static-shape bucketing, async DataLoader (`pin_memory=True, non_blocking=True`) |
| **Comm Bound** | NCCL AllReduce / All-to-All `>25%` step time | TP/EP/FSDP across PCIe or cross-node links | Overlap comm with compute (FSDP2 async prefetch, DeepEP dual-batch overlap), FP8 comm compression, keep TP inside NVLink |

---

## 2. PyTorch 2.6–2.8+ Profiling & `torch.compile` Triage

### 2.1 Anti-Async-Timing Discipline
- **Never** time CUDA kernels with bare `time.perf_counter()` without `torch.cuda.synchronize()`. Always use `torch.cuda.Event(enable_timing=True)`, discard `>= 5` warmup iterations, record `>= 30` timed iterations, and report **median + P95 + peak VRAM** (`torch.cuda.max_memory_allocated()`).
- **Profiler Escalation**: `torch.profiler` (Python overhead & sync stalls) -> **Nsight Systems (`nsys`)** (CUDA Graph gaps, CPU-GPU overlap, NCCL) -> **Nsight Compute (`ncu`)** (kernel Roofline, occupancy, L1/L2 hit rate, warp stalls: `long_scoreboard` = HBM latency, `short_scoreboard` = ALU/SMEM dep, `mio_throttle` = SFU/SMEM congestion, `barrier` = warp skew).

### 2.2 `torch.compile`, `FlexAttention` & Stable ABI
- Inspect with `TORCH_LOGS="graph_breaks,recompiles,perf_hints"` (and `fullgraph=True` on hot modules):
  - Kill graph breaks: strip `.item()`, `.tolist()`, `print()`, and data-dependent Python branches; wrap custom Triton/CUDA ops with `@torch.library.custom_op` + `register_fake`.
  - Kill recompile storms: bucket dynamic lengths (powers of 2 / multiples of 64) or declare `torch._dynamo.mark_dynamic` / `dynamic=True`; use PyTorch 2.6+ `torch.compiler.set_stance(...)` and PyTorch 2.7+ **Mega Cache** for portable compiled artifacts.
  - **Custom Attention Ladder**: Always prototype block-sparse, document-packed, or sliding-window masks in **`torch.nn.attention.flex_attention`** (compiled with `BlockMask`) before authoring raw CUDA attention.
  - **C++/CUDA Extensions (PyTorch 2.8+)**: Target the limited stable ABI (`STABLE_TORCH_LIBRARY` / `torch::stable::Tensor`) to avoid recompiling extensions across minor PyTorch bumps.
  - **T1 Windows Trap**: Match `triton-windows` strictly to the installed PyTorch minor release (`AttrsDescriptor` mismatch breaks Inductor immediately); remember `torch.load` defaults to `weights_only=True` in PyTorch 2.6+.

---

## 3. Kernel Authoring Ladder: `Inductor` -> `Triton 3.3+` -> `CuTe / CUDA`

Climb only as low as measured Roofline headroom justifies:
1. **`torch.compile` (Inductor)**: Wins for elementwise chains, RMSNorm+RoPE, pointwise activations, and `FlexAttention` masks.
2. **Custom Triton 3.3+**: Required for tiled online reductions, **Chunked Fused Cross-Entropy** (avoiding `[B*S, V]` FP32 logit materialization), blockwise FP8 (`1×128` / `128×128`) quantize+GEMM epilogues, MoE token scatter/grouped-GEMM, and custom SSM/DeltaNet chunk scans.
   - Map `tl.arange(0, BLOCK_N)` to unit-stride contiguous dim (`stride == 1`) for 128-byte coalesced loads; eliminate SMEM 32-bank conflicts via padding/XOR swizzle; autotune `BLOCK_M/N/K`, `num_warps`, `num_stages`.
   - Use **persistent kernels** + TMA tensor descriptors on Hopper/Blackwell (`sm90`/`sm100`/`sm120`) to hide tile launch and prologue latency.
3. **CuTe DSL / CUTLASS / Raw CUDA**: Drop here only when Triton hits register spills, lacks fine-grained warp-group specialization (`tcgen05`/TMEM on Blackwell), or needs custom **FlashAttention-4** pipelines (software-emulated polynomial `exp2` + rescaling skip to break Blackwell's SFU exponential bottleneck relative to doubled Tensor Core throughput).
4. **Mandatory Numerical Oracle**: Validate every custom kernel against an FP64/FP32 eager reference on **non-power-of-2 shapes**, unaligned strides, zero/denormal/extreme magnitudes, and backward gradients (`gradcheck` / finite diff).

---

## 4. CPU & Geometry/Graph Systems Order of Leverage
1. **Algorithmic Complexity**: Replace $O(N^2)$ with SAH-BVH/LBVH, HNSW/IVF-PQ, CSR/BSR, or spatial hash grids.
2. **Cache-Line Layout**: Convert **AoS -> SoA** (or **AoSoA** tiled to 8/16-wide AVX2/AVX-512 SIMD lanes) so inner loops touch only hot fields; pre-allocate arenas (zero inner-loop `malloc`); pad per-thread reduction accumulators to 64 B (kill false sharing).
3. **Vectorization & Affinity**: Enforce unit stride, `__restrict__`, branchless masks (`cmov`), and pinned `OMP_NUM_THREADS` / `MKL_NUM_THREADS`.

---

## 5. LLM Inference Systems & Serving Pareto

Decouple **Prefill (TTFT, compute-bound)** from **Decode (TPOT/ITL, memory-BW-bound)**:
- **Serving Runtime**: Continuous Batching + Chunked Prefill + Prefix Caching (`vLLM V1` ZMQ-decoupled engine / `SGLang` RadixAttention). On **T3** strict SLA deployments, run **Disaggregated Prefill–Decode** pools over NVLink/RDMA so long prefills never stall interactive decode ITL.
- **KV-Cache Compression**: Combine architectural GQA/MLA with **FP8 or NVFP4 KV-Cache** (NVFP4 yields ~3.3–3.4× KV capacity on Blackwell `sm100/sm120` via `cutlass_scaled_mm` / FlashInfer). Always verify fused kernel dispatch—silent fallback to BF16 dequant destroys latency!
- **Quantization Regime Selection**:
  - **Low-batch / T1 interactive decode ($B \le 8$)**: **`W4A16`** (AWQ/GPTQ/Marlin) or **NVFP4** (`sm120`) cuts HBM weight reads 2–3.5×.
  - **High-batch / prefill ($B \ge 32$)**: **`W8A8` FP8** (Hopper/Blackwell) or **NVFP4** (`sm100/sm120`) unlocks 2–4× Tensor Core compute throughput.
- **Speculative Decoding**: Deploy **EAGLE / Medusa / draft-model** speculation strictly in BW-bound low-batch decode; gate on **end-to-end P95 ITL**, not bare acceptance length (high batch sizes invert speculation into a net slowdown).
