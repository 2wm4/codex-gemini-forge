# Controlled Ablation, Research-Grade Statistical Rigor & Anti-Goodhart Protocol

An improvement that fails small-sample inference, multiple-testing correction, Pareto checks, or leakage audits is noise or metric gaming—not a valid result.

---

## 1. Reproducible Experiment Manifest & Factorial Design
Lock and persist a machine-readable **Experiment Manifest** with every run:
- **Frozen Controls**: Code revision/file hash, exact `torch`/CUDA/Triton/vLLM versions, dataset split SHA-256, tokenizer, eval script, precision, GPU SKU/driver/clocks, `OMP_NUM_THREADS`, warmup & sync protocol.
- **Factorial / Additive Isolation**: Never jump directly from `Baseline` to `Baseline + A + B + C`. Always isolate: `Baseline` vs `+A` vs `+B` vs `+A+B` (exposing negative interference or dead components).
- **Sample Size Floors**:
  - **Stochastic Training / RL / Seeds**: `>= 3` seeds minimum for T1 screening (triggers `LOW_POWER` advisory); `>= 5` independent seeds required for narrow deltas (`< 2%`) or publication-grade claims.
  - **Kernel / Serving Latency**: `>= 5` discarded warmup runs + `>= 30` CUDA-synchronized timed runs (`torch.cuda.Event`); lock GPU clocks for `< 10%` kernel wins.
  - **LLM / Multimodal / Agent Eval**: `>= 50` stratified tasks (including adversarial/unanswerable/edge slices) or fixed `>= 4` seeds × stratified prompt grid; report both `pass@k` and consistency (`pass^k`).

---

## 2. Research-Grade Statistical Gate (Small-Seed + Multi-Variant + Pareto)

Single-run speedups and `mean ± std` on right-skewed latency or bounded `[0, 1]` scores are invalid. Match the statistical test to sample size and hypothesis count:

| Regime | Statistical Method | Why It Matters |
| :--- | :--- | :--- |
| **Paired Instances / Seeds** (`n >= 6`) | **Paired Non-Parametric Bootstrap** (`B >= 5000`, seeded) | Removes prompt/seed difficulty variance; sharpens statistical power dramatically |
| **Small-Seed ML (`n = 3..5`)** | **Exact Paired Sign-Flip Permutation** ($2^n$) + **Paired/Welch Student-t CI** + `LOW_POWER` flag | Percentile bootstrap under-covers severely at `n = 3..5` (note: exact 2-sided sign-flip cannot reach $p < 0.05$ at $n \le 4$, proving why narrow gains need `n >= 5`!) |
| **Practical Magnitude** | **Cliff's $\delta$** (non-parametric rank dominance $\in [-1,1]$) & **Hedges' $g$** (small-sample bias-corrected effect size) + `min_speedup` (`>= 1.05x`) | Separates real engineering wins from statistically significant but trivial `0.3%` noise |
| **Multi-Variant Screening** (`M >= 2` variants/metrics) | **Holm–Bonferroni** (FWER, strict confirmatory) or **Benjamini–Hochberg (BH-FDR)** (exploratory screening) | Prevents **Winner's Curse**: testing 6 unadjusted variants at $\alpha=0.05$ creates a $1-0.95^6 = 26.5\%$ false-positive rate |
| **Multi-Objective Trade-Off** (Latency × VRAM × Quality) | **Pareto Frontier Dominance** over primary objective stats | Rejects "faster" kernels that silently blow VRAM or accuracy; surfaces every non-dominated operating point |

### Decision Rules (All Required for `PASS`)
1. **Primary Improvement (`mode: "improve"`)**: 95% CI strictly excludes null (`delta_ci_high < 0` or `delta_ci_low > 0`), practical threshold met (`speedup_median >= min_speedup` or `|delta| >= min_delta`), **and** in multi-variant mode, multiple-testing adjusted p-value (`p_holm` or `q_bh`) `< alpha`.
2. **Guardrail Non-Inferiority (`mode: "non_inferior"`)**: Worst-case 95% CI bound remains within `-max_regression` (e.g., `-0.005` accuracy or bounded numerical error `L_inf`).
3. **Zero NaN/Inf**: Any non-finite observation aborts with immediate error.

---

## 3. Automated CLI Gate (`scripts/ablation_stats.py`)

Zero-dependency Python 3.10+ stdlib adjudicator supporting both **single-pair** (100% backward compatible) and **multi-variant + FDR + Pareto** inputs:
```bash
# Single-pair check (legacy & quick checks)
python scripts/ablation_stats.py --input pair_runs.json --resamples 5000 --seed 42

# Multi-variant ablation with Holm-Bonferroni correction & Pareto frontier
python scripts/ablation_stats.py --input multi_runs.json --correction holm --resamples 5000 --seed 42
```
Multi-variant input schema:
```json
{
  "paired": true,
  "baseline_name": "baseline",
  "metric_specs": {
    "latency_ms": { "direction": "lower", "mode": "improve", "min_speedup": 1.05, "pareto": true },
    "vram_gb":    { "direction": "lower", "mode": "report_only", "pareto": true },
    "accuracy":   { "direction": "higher", "mode": "non_inferior", "max_regression": 0.005, "pareto": true }
  },
  "variants": {
    "baseline": { "latency_ms": [...], "vram_gb": [...], "accuracy": [...] },
    "+A":       { "latency_ms": [...], "vram_gb": [...], "accuracy": [...] },
    "+A+B":     { "latency_ms": [...], "vram_gb": [...], "accuracy": [...] }
  }
}
```
Exit code `0` = `PASS` (at least one candidate passes all guardrails in multi-variant mode, or the candidate passes in single-pair mode); exit code `2` = `FAIL`. Attach the emitted JSON directly to every report.

---

## 4. Data Leakage & Benchmark Contamination Audit
Run before trusting any unexpected jump:
1. **Preprocessing Isolation**: Fit scalers, tokenizers, PCA, BM25/dense indices, and target encoders strictly on `train`. Scan `train`/`val`/`test` overlap via exact SHA-256 + MinHash near-dedup (`Jaccard >= 0.8`).
2. **Temporal & Group Disjointness**: Enforce forward-time or group-disjoint splits for time-series, user-session, medical, financial, or repo-level code benchmarks (never random row splits across correlated items).
3. **Zero Test-Set Peeking**: Choose LR, early stopping, prompts, and thresholds strictly on `val`; evaluate `test` once for final reporting.
4. **LLM / Multimodal Contamination**: Check 13-gram overlap against public benchmarks; pair static suites with **post-cutoff / procedurally perturbed / live held-out** evaluations (if renaming variables or shifting numbers collapses scores, the model memorized).

---

## 5. Anti-Goodhart & Metric-Theater Guardrails

| Primary Target | Common Metric-Gaming Failure | Mandatory Paired Guardrail |
| :--- | :--- | :--- |
| **CUDA/Triton/Inference Speedup** | Silent NaN/Inf, precision loss, async timing illusion, fallback path | Bounded `L_inf`/`L2`/cosine vs FP32/FP64 oracle, CUDA-Event P95, non-inferior task accuracy |
| **RLVR / Policy Reward** | Verifier exploit, length inflation, entropy collapse, template memorization | Unseen held-out verifier accuracy, mean/P95 length, policy entropy, manual audit of 20 top-reward rollouts |
| **Diffusion / Flow-GRPO** | Over-saturated adversarial textures exploiting CLIP/aesthetic scorer, mode collapse | Held-out unseen reward model, multi-seed diversity (LPIPS/DINOv2), OCR/layout programmatic check, `2×2` visual audit |
| **Quantization / Compression** | WikiText PPL holds while math, coding, or long-context needle retrieval fails | Downstream reasoning + long-context recall + worst-case tail slice |
| **Agent / Hybrid RAG** | Hallucinating on unanswerable queries; lucky single-run `pass@1` | Unanswerable abstention rate, citation precision, `pass^k` consistency, cost per solved task |

**Hard Rule**: Never drop failing boundary inputs, extreme tensor shapes, or outlier seeds to clean up plots. Report worst-case slices beside medians.
