#!/usr/bin/env python3
"""Zero-dependency research-grade statistical ablation, FDR & Pareto gating CLI.

Backward-compatible with v1 single-pair JSON inputs while adding:
  - Small-sample exact paired sign-flip permutation tests (n <= 12)
  - Paired / Welch Student-t confidence intervals & p-values (pure stdlib)
  - Automatic LOW_POWER advisories when sample count n < 5
  - Effect sizes: Cliff's delta (non-parametric) & Hedges' g (bias-corrected)
  - Multi-variant ablation tables with Holm-Bonferroni & Benjamini-Hochberg FDR
  - Multi-objective Pareto frontier dominance across cost/quality axes
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any

LOWER_HINTS = (
    "latency",
    "time",
    "ms",
    "sec",
    "loss",
    "err",
    "vram",
    "mem",
    "cost",
    "ppl",
    "perplexity",
    "bpb",
    "flops",
    "energy",
)


def percentile(sorted_vals: list[float], q: float) -> float:
    """Linear-interpolated percentile (R/NumPy type 7), q in [0, 1]."""
    n = len(sorted_vals)
    if n == 0:
        raise ValueError("Cannot compute percentile of empty sequence.")
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def validate_series(name: str, values: Any) -> list[float]:
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError(f"{name}: expected list with >= 2 numeric observations.")
    out: list[float] = []
    for i, v in enumerate(values):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{name}[{i}]: non-numeric value {v!r}.")
        fv = float(v)
        if not math.isfinite(fv):
            raise ValueError(f"{name}[{i}]: non-finite value {v!r} (NaN/Inf forbidden).")
        out.append(fv)
    return out


def summarize(vals: list[float]) -> dict[str, float]:
    s = sorted(vals)
    return {
        "n": len(s),
        "mean": round(statistics.fmean(s), 6),
        "median": round(percentile(s, 0.50), 6),
        "p95": round(percentile(s, 0.95), 6),
        "iqr": round(percentile(s, 0.75) - percentile(s, 0.25), 6),
        "min": round(s[0], 6),
        "max": round(s[-1], 6),
    }


def stat_fn(vals: list[float], kind: str) -> float:
    if kind == "mean":
        return statistics.fmean(vals)
    if kind == "median":
        return statistics.median(vals)
    if kind == "p95":
        return percentile(sorted(vals), 0.95)
    raise ValueError(f"Unsupported stat kind: {kind}")


def infer_direction(metric_name: str) -> str:
    low = metric_name.lower()
    return "lower" if any(h in low for h in LOWER_HINTS) else "higher"


# ---------------------------------------------------------------------------
# Pure-stdlib Student-t distribution (regularized incomplete beta + bisection)
# ---------------------------------------------------------------------------

def _betacf(a: float, b: float, x: float) -> float:
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def student_t_two_sided_p(t_abs: float, df: float) -> float:
    if df <= 0.0:
        return 1.0
    if not math.isfinite(t_abs):
        return 0.0
    if t_abs == 0.0:
        return 1.0
    x = df / (df + t_abs * t_abs)
    return min(1.0, max(0.0, regularized_incomplete_beta(x, 0.5 * df, 0.5)))


def student_t_critical(df: float, alpha: float) -> float:
    """Two-sided critical value t_{1 - alpha/2, df} via bisection."""
    if df <= 0.0 or not (0.0 < alpha < 1.0):
        raise ValueError(f"Invalid df={df} or alpha={alpha}.")
    lo = 0.0
    hi = 1.0
    while student_t_two_sided_p(hi, df) > alpha and hi < 1e9:
        hi *= 2.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if student_t_two_sided_p(mid, df) > alpha:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def compute_student_t_summary(
    base: list[float], cand: list[float], paired: bool, alpha: float
) -> dict[str, Any]:
    if paired:
        diffs = [c - b for b, c in zip(base, cand)]
        n = len(diffs)
        mean_d = statistics.fmean(diffs)
        sd = statistics.stdev(diffs)
        df = float(n - 1)
        se = sd / math.sqrt(n)
    else:
        n_b, n_c = len(base), len(cand)
        mean_d = statistics.fmean(cand) - statistics.fmean(base)
        vb = statistics.variance(base)
        vc = statistics.variance(cand)
        se_sq = vb / n_b + vc / n_c
        se = math.sqrt(se_sq)
        if se_sq == 0.0:
            df = float(n_b + n_c - 2)
        else:
            num = se_sq * se_sq
            den = ((vb / n_b) ** 2) / (n_b - 1) + ((vc / n_c) ** 2) / (n_c - 1)
            df = num / den if den > 0.0 else float(n_b + n_c - 2)

    if se == 0.0:
        p_val = 1.0 if mean_d == 0.0 else 0.0
        ci = [round(mean_d, 6), round(mean_d, 6)]
        t_stat = 0.0 if mean_d == 0.0 else None
    else:
        t_stat = mean_d / se
        p_val = student_t_two_sided_p(abs(t_stat), df)
        t_crit = student_t_critical(df, alpha)
        ci = [round(mean_d - t_crit * se, 6), round(mean_d + t_crit * se, 6)]

    return {
        "df": round(df, 4),
        "t_stat": round(t_stat, 6) if t_stat is not None else None,
        "p_two_sided": round(p_val, 6),
        "mean_delta_ci": ci,
    }


def exact_paired_sign_flip_p(base: list[float], cand: list[float]) -> float | None:
    """Exact two-sided paired sign-flip permutation p-value for n <= 12."""
    n = len(base)
    if n != len(cand) or n > 12:
        return None
    diffs = [c - b for b, c in zip(base, cand)]
    obs = abs(sum(diffs))
    if obs == 0.0:
        return 1.0
    total = 1 << n
    extreme = 0
    tol = 1e-12 * max(1.0, obs)
    for mask in range(total):
        s = 0.0
        for i, d in enumerate(diffs):
            s += d if ((mask >> i) & 1) else -d
        if abs(s) >= obs - tol:
            extreme += 1
    return round(extreme / total, 6)


def compute_effect_sizes(base: list[float], cand: list[float], paired: bool) -> dict[str, float | None]:
    # Cliff's delta (non-parametric rank dominance: +1 all cand > base, -1 all cand < base)
    gt = 0
    lt = 0
    for c in cand:
        for b in base:
            if c > b:
                gt += 1
            elif c < b:
                lt += 1
    cliffs_delta = round((gt - lt) / (len(base) * len(cand)), 6)

    # Hedges' g (small-sample bias-corrected standardized mean difference)
    hedges_g: float | None = None
    if paired:
        diffs = [c - b for b, c in zip(base, cand)]
        n = len(diffs)
        sd = statistics.stdev(diffs)
        if sd > 0.0 and n >= 3:
            j_corr = 1.0 - 3.0 / (4.0 * (n - 1) - 1.0)
            hedges_g = round(j_corr * (statistics.fmean(diffs) / sd), 6)
    else:
        n_b, n_c = len(base), len(cand)
        df_pool = n_b + n_c - 2
        if df_pool >= 2:
            vb = statistics.variance(base)
            vc = statistics.variance(cand)
            sp_sq = ((n_b - 1) * vb + (n_c - 1) * vc) / df_pool
            if sp_sq > 0.0:
                j_corr = 1.0 - 3.0 / (4.0 * df_pool - 1.0)
                hedges_g = round(
                    j_corr * ((statistics.fmean(cand) - statistics.fmean(base)) / math.sqrt(sp_sq)),
                    6,
                )

    return {"cliffs_delta": cliffs_delta, "hedges_g": hedges_g}


# ---------------------------------------------------------------------------
# Multiple-testing adjustments (Holm-Bonferroni & Benjamini-Hochberg FDR)
# ---------------------------------------------------------------------------

def adjust_pvalues(p_map: dict[str, float]) -> dict[str, dict[str, float]]:
    """Compute Holm-Bonferroni (FWER) and Benjamini-Hochberg (FDR) adjusted p-values."""
    m = len(p_map)
    if m == 0:
        return {}
    ordered = sorted(p_map.items(), key=lambda kv: (kv[1], kv[0]))

    # Holm-Bonferroni step-down
    holm_raw: list[float] = []
    running_max = 0.0
    for rank_0, (_, p) in enumerate(ordered):
        val = min(1.0, (m - rank_0) * p)
        running_max = max(running_max, val)
        holm_raw.append(running_max)

    # Benjamini-Hochberg step-up
    bh_raw = [0.0] * m
    running_min = 1.0
    for rank_0 in range(m - 1, -1, -1):
        _, p = ordered[rank_0]
        val = min(1.0, (m / (rank_0 + 1)) * p)
        running_min = min(running_min, val)
        bh_raw[rank_0] = running_min

    out: dict[str, dict[str, float]] = {}
    for idx, (key, _) in enumerate(ordered):
        out[key] = {
            "p_holm": round(holm_raw[idx], 6),
            "q_bh": round(bh_raw[idx], 6),
        }
    return out


# ---------------------------------------------------------------------------
# Single metric evaluation
# ---------------------------------------------------------------------------

def evaluate_metric(
    name: str,
    spec: dict[str, Any],
    *,
    default_paired: bool,
    resamples: int,
    alpha: float,
    seed: int,
    default_min_speedup: float,
    default_max_regression: float,
) -> dict[str, Any]:
    base = validate_series(f"{name}.baseline", spec.get("baseline"))
    cand = validate_series(f"{name}.candidate", spec.get("candidate"))
    paired = bool(spec.get("paired", default_paired))
    if paired and len(base) != len(cand):
        raise ValueError(
            f"{name}: paired=true requires equal lengths (baseline={len(base)}, candidate={len(cand)})."
        )

    direction = str(spec.get("direction") or infer_direction(name)).lower()
    if direction not in ("lower", "higher"):
        raise ValueError(f"{name}: direction must be 'lower' or 'higher', got {direction!r}.")

    mode = str(spec.get("mode", "improve")).lower()
    if mode not in ("improve", "non_inferior", "report_only"):
        raise ValueError(f"{name}: mode must be 'improve', 'non_inferior', or 'report_only'.")

    primary_stat = str(spec.get("stat") or ("median" if direction == "lower" else "mean")).lower()
    min_speedup = float(spec.get("min_speedup", default_min_speedup))
    min_delta = float(spec.get("min_delta", 0.0))
    max_regression = float(spec.get("max_regression", default_max_regression))

    base_sum = summarize(base)
    cand_sum = summarize(cand)

    base_stat = stat_fn(base, primary_stat)
    cand_stat = stat_fn(cand, primary_stat)
    delta_point = cand_stat - base_stat

    all_positive = min(base) > 0.0 and min(cand) > 0.0
    compute_speedup = direction == "lower" and all_positive
    speedup_median = (base_sum["median"] / cand_sum["median"]) if compute_speedup else None
    speedup_p95 = (base_sum["p95"] / cand_sum["p95"]) if compute_speedup else None

    rng = random.Random(seed)
    n_b = len(base)
    n_c = len(cand)
    boot_deltas: list[float] = []
    boot_speedups: list[float] = []

    for _ in range(resamples):
        if paired:
            idx = [rng.randrange(n_b) for _ in range(n_b)]
            b_s = [base[i] for i in idx]
            c_s = [cand[i] for i in idx]
        else:
            b_s = [base[rng.randrange(n_b)] for _ in range(n_b)]
            c_s = [cand[rng.randrange(n_c)] for _ in range(n_c)]

        b_v = stat_fn(b_s, primary_stat)
        c_v = stat_fn(c_s, primary_stat)
        boot_deltas.append(c_v - b_v)
        if compute_speedup:
            b_med = statistics.median(b_s)
            c_med = statistics.median(c_s)
            boot_speedups.append(b_med / c_med)

    boot_deltas.sort()
    lo_q = alpha / 2.0
    hi_q = 1.0 - alpha / 2.0
    delta_ci = [round(percentile(boot_deltas, lo_q), 6), round(percentile(boot_deltas, hi_q), 6)]

    # Phipson-Smyth smoothed two-sided bootstrap p-value against null delta == 0
    ge_zero = sum(1 for d in boot_deltas if d >= 0.0)
    le_zero = sum(1 for d in boot_deltas if d <= 0.0)
    p_two_sided = min(1.0, 2.0 * min((ge_zero + 1) / (resamples + 1), (le_zero + 1) / (resamples + 1)))

    speedup_ci: list[float] | None = None
    if compute_speedup:
        boot_speedups.sort()
        speedup_ci = [round(percentile(boot_speedups, lo_q), 6), round(percentile(boot_speedups, hi_q), 6)]

    student_t = compute_student_t_summary(base, cand, paired, alpha)
    exact_perm_p = exact_paired_sign_flip_p(base, cand) if paired else None
    effect_sizes = compute_effect_sizes(base, cand, paired)

    warnings: list[str] = []
    min_n = min(n_b, n_c)
    if min_n < 5:
        warnings.append(
            f"LOW_POWER: n={min_n} < 5; bootstrap percentile CI may undercover "
            f"(verify with >=5 seeds, paired Student-t CI, and exact permutation p)"
        )

    # Verdict logic (pre-multiple-testing adjustment)
    reasons: list[str] = []
    verdict = "PASS"

    if mode == "report_only":
        verdict = "REPORT_ONLY"
    elif mode == "improve":
        if direction == "lower":
            sig_better = delta_ci[1] < 0.0
            if not sig_better:
                verdict = "FAIL"
                reasons.append(f"delta CI {delta_ci} does not strictly lie below 0")
            if compute_speedup and min_speedup > 1.0:
                if speedup_ci is not None and speedup_ci[0] <= 1.0:
                    verdict = "FAIL"
                    reasons.append(f"speedup CI {speedup_ci} crosses 1.0")
                if speedup_median is not None and speedup_median < min_speedup:
                    verdict = "FAIL"
                    reasons.append(f"median speedup {speedup_median:.4f}x < min_speedup {min_speedup:.4f}x")
            elif min_delta > 0.0 and (-delta_point) < min_delta:
                verdict = "FAIL"
                reasons.append(f"improvement {-delta_point:.6f} < min_delta {min_delta:.6f}")
        else:
            sig_better = delta_ci[0] > 0.0
            if not sig_better:
                verdict = "FAIL"
                reasons.append(f"delta CI {delta_ci} does not strictly exceed 0")
            if min_delta > 0.0 and delta_point < min_delta:
                verdict = "FAIL"
                reasons.append(f"improvement {delta_point:.6f} < min_delta {min_delta:.6f}")
    elif mode == "non_inferior":
        if direction == "higher":
            if delta_ci[0] < -max_regression:
                verdict = "FAIL"
                reasons.append(
                    f"delta CI lower bound {delta_ci[0]:.6f} violates non-inferiority margin -{max_regression:.6f}"
                )
        else:
            if delta_ci[1] > max_regression:
                verdict = "FAIL"
                reasons.append(
                    f"delta CI upper bound {delta_ci[1]:.6f} violates non-inferiority margin +{max_regression:.6f}"
                )

    result: dict[str, Any] = {
        "direction": direction,
        "mode": mode,
        "paired": paired,
        "primary_stat": primary_stat,
        "baseline": base_sum,
        "candidate": cand_sum,
        "delta": round(delta_point, 6),
        "delta_ci": delta_ci,
        "pct_change": round((delta_point / abs(base_stat)) * 100.0, 4) if base_stat != 0.0 else None,
        "bootstrap_p_two_sided": round(p_two_sided, 6),
        "student_t": student_t,
        "exact_permutation_p": exact_perm_p,
        "effect_sizes": effect_sizes,
        "warnings": warnings,
        "verdict": verdict,
        "reasons": reasons,
    }
    if compute_speedup and speedup_median is not None and speedup_p95 is not None:
        result["speedup_median"] = round(speedup_median, 6)
        result["speedup_p95"] = round(speedup_p95, 6)
        result["speedup_ci"] = speedup_ci
    return result


# ---------------------------------------------------------------------------
# Pareto Frontier Dominance (Multi-Variant Mode)
# ---------------------------------------------------------------------------

def compute_pareto_frontier(
    variants_points: dict[str, dict[str, float]],
    objectives: dict[str, str],
) -> dict[str, Any]:
    """Identify non-dominated variants across specified objectives ('lower' | 'higher')."""
    names = list(variants_points.keys())
    dominated_by: dict[str, list[str]] = {v: [] for v in names}

    def dominates(a: str, b: str) -> bool:
        pa = variants_points[a]
        pb = variants_points[b]
        strictly_better = False
        for m, direction in objectives.items():
            va, vb = pa[m], pb[m]
            if direction == "lower":
                if va > vb:
                    return False
                if va < vb:
                    strictly_better = True
            else:
                if va < vb:
                    return False
                if va > vb:
                    strictly_better = True
        return strictly_better

    for i, a in enumerate(names):
        for j, b in enumerate(names):
            if i != j and dominates(a, b):
                dominated_by[b].append(a)

    frontier = [v for v in names if not dominated_by[v]]
    return {
        "objectives": objectives,
        "points": {v: {m: round(variants_points[v][m], 6) for m in objectives} for v in names},
        "frontier": frontier,
        "dominated_by": {v: doms for v, doms in dominated_by.items() if doms},
    }


# ---------------------------------------------------------------------------
# Payload normalization & evaluation (Single-Pair + Multi-Variant)
# ---------------------------------------------------------------------------

def normalize_pair_payload(payload: dict[str, Any]) -> tuple[bool, dict[str, dict[str, Any]]]:
    default_paired = bool(payload.get("paired", False))
    if "metrics" in payload and isinstance(payload["metrics"], dict):
        return default_paired, payload["metrics"]

    if "baseline" in payload and "candidate" in payload:
        b = payload["baseline"]
        c = payload["candidate"]
        if isinstance(b, list) and isinstance(c, list):
            return default_paired, {"latency_ms": {"baseline": b, "candidate": c, "direction": "lower", "mode": "improve"}}
        if isinstance(b, dict) and isinstance(c, dict):
            common = [k for k in b.keys() if k in c]
            if not common:
                raise ValueError("baseline and candidate dicts share no common metric keys.")
            has_lower = any(infer_direction(k) == "lower" for k in common)
            metrics: dict[str, dict[str, Any]] = {}
            for k in common:
                d = infer_direction(k)
                mode = "non_inferior" if (d == "higher" and has_lower) else "improve"
                metrics[k] = {"baseline": b[k], "candidate": c[k], "direction": d, "mode": mode}
            return default_paired, metrics

    raise ValueError("Input JSON must contain 'variants', 'metrics', or 'baseline'/'candidate'.")


def evaluate_multi_variant(
    payload: dict[str, Any],
    *,
    paired_override: bool | None,
    resamples: int,
    alpha: float,
    seed: int,
    min_speedup: float,
    max_regression: float,
    correction: str,
) -> dict[str, Any]:
    variants = dict(payload["variants"])
    baseline_name = str(payload.get("baseline_name", "baseline"))
    if baseline_name not in variants and isinstance(payload.get("baseline"), dict):
        variants = {baseline_name: payload["baseline"], **variants}
    if not isinstance(variants, dict) or len(variants) < 2:
        raise ValueError("'variants' must be a dict with baseline and >= 1 candidate variant.")
    if baseline_name not in variants:
        raise ValueError(f"baseline_name {baseline_name!r} not found in variants {list(variants.keys())}.")

    default_paired = bool(payload.get("paired", False))
    if paired_override is not None:
        default_paired = paired_override

    metric_specs = payload.get("metric_specs") or {}
    base_metrics = variants[baseline_name]
    if not isinstance(base_metrics, dict) or not base_metrics:
        raise ValueError(f"Baseline variant {baseline_name!r} must map metric names to numeric lists.")

    # Infer specs for any metric present in baseline without explicit metric_specs
    all_metric_names = list(metric_specs.keys()) if metric_specs else list(base_metrics.keys())
    has_lower = any(
        str(metric_specs.get(m, {}).get("direction") or infer_direction(m)).lower() == "lower"
        for m in all_metric_names
    )
    resolved_specs: dict[str, dict[str, Any]] = {}
    for m in all_metric_names:
        raw_spec = dict(metric_specs.get(m, {}))
        d = str(raw_spec.get("direction") or infer_direction(m)).lower()
        mode = str(raw_spec.get("mode") or ("non_inferior" if (d == "higher" and has_lower) else "improve")).lower()
        stat = str(raw_spec.get("stat") or ("median" if d == "lower" else "mean")).lower()
        raw_spec.update({"direction": d, "mode": mode, "stat": stat})
        resolved_specs[m] = raw_spec

    cand_names = [v for v in variants.keys() if v != baseline_name]
    variant_results: dict[str, dict[str, Any]] = {}
    improve_pvals: dict[str, float] = {}

    for v_idx, v_name in enumerate(cand_names):
        v_data = variants[v_name]
        m_results: dict[str, Any] = {}
        for m_idx, m_name in enumerate(all_metric_names):
            if m_name not in base_metrics or m_name not in v_data:
                raise ValueError(f"Metric {m_name!r} missing from {baseline_name!r} or {v_name!r}.")
            spec = dict(resolved_specs[m_name])
            spec["baseline"] = base_metrics[m_name]
            spec["candidate"] = v_data[m_name]
            res = evaluate_metric(
                f"{v_name}.{m_name}",
                spec,
                default_paired=default_paired,
                resamples=resamples,
                alpha=alpha,
                seed=seed + (v_idx * 101 + m_idx) * 1009,
                default_min_speedup=min_speedup,
                default_max_regression=max_regression,
            )
            m_results[m_name] = res
            if res["mode"] == "improve":
                improve_pvals[f"{v_name}::{m_name}"] = res["bootstrap_p_two_sided"]
        variant_results[v_name] = {"metrics": m_results, "verdict": "PASS", "failed_metrics": []}

    # Multiple-testing correction across all primary improve hypotheses
    adjusted = adjust_pvalues(improve_pvals)
    apply_corr = correction in ("holm", "bh") and len(improve_pvals) >= 2

    passing_variants: list[str] = []
    for v_name in cand_names:
        failed_m: list[str] = []
        for m_name, res in variant_results[v_name]["metrics"].items():
            key = f"{v_name}::{m_name}"
            if key in adjusted:
                res["p_holm"] = adjusted[key]["p_holm"]
                res["q_bh"] = adjusted[key]["q_bh"]
                if apply_corr:
                    adj_val = res["p_holm"] if correction == "holm" else res["q_bh"]
                    if adj_val >= alpha:
                        res["verdict"] = "FAIL"
                        res["reasons"].append(
                            f"multiple-testing {correction} adjusted p={adj_val:.6f} >= alpha={alpha}"
                        )
            if res["verdict"] == "FAIL":
                failed_m.append(m_name)
        variant_results[v_name]["failed_metrics"] = failed_m
        variant_results[v_name]["verdict"] = "PASS" if not failed_m else "FAIL"
        if not failed_m:
            passing_variants.append(v_name)

    # Pareto frontier across marked metrics (or all metrics if none explicitly tagged)
    pareto_metrics = [m for m in all_metric_names if resolved_specs[m].get("pareto")]
    if not pareto_metrics:
        pareto_metrics = all_metric_names
    pareto_objectives = {m: resolved_specs[m]["direction"] for m in pareto_metrics}
    variants_points: dict[str, dict[str, float]] = {}
    for v_name, v_data in variants.items():
        pts: dict[str, float] = {}
        for m in pareto_metrics:
            series = validate_series(f"{v_name}.{m}", v_data[m])
            pts[m] = stat_fn(series, resolved_specs[m]["stat"])
        variants_points[v_name] = pts
    pareto = compute_pareto_frontier(variants_points, pareto_objectives)
    feasible_names = [baseline_name] + passing_variants
    feasible_points = {k: variants_points[k] for k in feasible_names}
    pareto["feasible_frontier"] = compute_pareto_frontier(feasible_points, pareto_objectives)["frontier"]

    return {
        "schema_version": "2.0",
        "mode": "multi_variant",
        "config": {
            "baseline_name": baseline_name,
            "resamples": resamples,
            "confidence_level": round(1.0 - alpha, 4),
            "seed": seed,
            "default_paired": default_paired,
            "correction": correction,
            "num_improve_hypotheses": len(improve_pvals),
        },
        "variants": variant_results,
        "passing_variants": passing_variants,
        "pareto": pareto,
        "overall_verdict": "PASS" if passing_variants else "FAIL",
    }


def evaluate_payload(
    payload: dict[str, Any],
    *,
    paired_override: bool | None = None,
    resamples: int = 5000,
    alpha: float = 0.05,
    seed: int = 42,
    min_speedup: float = 1.05,
    max_regression: float = 0.005,
    correction: str = "holm",
) -> dict[str, Any]:
    if "variants" in payload and isinstance(payload["variants"], dict):
        return evaluate_multi_variant(
            payload,
            paired_override=paired_override,
            resamples=resamples,
            alpha=alpha,
            seed=seed,
            min_speedup=min_speedup,
            max_regression=max_regression,
            correction=correction,
        )

    default_paired, metric_specs = normalize_pair_payload(payload)
    if paired_override is not None:
        default_paired = paired_override

    results: dict[str, Any] = {}
    improve_pvals: dict[str, float] = {}

    for idx, (m_name, m_spec) in enumerate(metric_specs.items()):
        m_res = evaluate_metric(
            m_name,
            m_spec,
            default_paired=default_paired,
            resamples=resamples,
            alpha=alpha,
            seed=seed + idx * 1009,
            default_min_speedup=min_speedup,
            default_max_regression=max_regression,
        )
        results[m_name] = m_res
        if m_res["mode"] == "improve":
            improve_pvals[m_name] = m_res["bootstrap_p_two_sided"]

    adjusted = adjust_pvalues(improve_pvals)
    apply_corr = correction in ("holm", "bh") and len(improve_pvals) >= 2
    failed_metrics: list[str] = []
    for m_name, m_res in results.items():
        if m_name in adjusted:
            m_res["p_holm"] = adjusted[m_name]["p_holm"]
            m_res["q_bh"] = adjusted[m_name]["q_bh"]
            if apply_corr:
                adj_val = m_res["p_holm"] if correction == "holm" else m_res["q_bh"]
                if adj_val >= alpha:
                    m_res["verdict"] = "FAIL"
                    m_res["reasons"].append(
                        f"multiple-testing {correction} adjusted p={adj_val:.6f} >= alpha={alpha}"
                    )
        if m_res["verdict"] == "FAIL":
            failed_metrics.append(m_name)

    return {
        "schema_version": "2.0",
        "mode": "single_pair",
        "config": {
            "resamples": resamples,
            "confidence_level": round(1.0 - alpha, 4),
            "seed": seed,
            "default_paired": default_paired,
            "correction": correction,
        },
        "metrics": results,
        "overall_verdict": "PASS" if not failed_metrics else "FAIL",
        "failed_metrics": failed_metrics,
    }


# ---------------------------------------------------------------------------
# Built-in verification suite
# ---------------------------------------------------------------------------

def run_self_test() -> int:
    # 0) Verify Student-t critical values against known exact tables (< 1e-4)
    for df, expected_t in [(1, 12.7062), (4, 2.7764), (10, 2.2281), (100, 1.9840)]:
        got = student_t_critical(df, 0.05)
        assert abs(got - expected_t) < 2e-4, f"t_crit(df={df})={got}, expected {expected_t}"

    # 1) Backward-compatible clear speedup + non-inferior accuracy -> PASS
    case1 = evaluate_payload(
        {
            "baseline": {
                "latency_ms": [12.1, 12.4, 11.9, 12.6, 12.2, 12.3, 12.8, 12.0, 12.5, 12.2],
                "accuracy": [0.850, 0.852, 0.848, 0.851, 0.849, 0.850],
            },
            "candidate": {
                "latency_ms": [8.4, 8.6, 8.3, 8.9, 8.5, 8.4, 8.7, 8.5, 8.6, 8.4],
                "accuracy": [0.851, 0.850, 0.849, 0.852, 0.850, 0.851],
            },
        },
        resamples=2000,
        seed=42,
    )
    assert case1["overall_verdict"] == "PASS", case1
    assert case1["metrics"]["latency_ms"]["speedup_median"] > 1.4
    assert case1["metrics"]["latency_ms"]["effect_sizes"]["cliffs_delta"] == -1.0

    # 2) Noisy overlapping latency -> FAIL
    case2 = evaluate_payload(
        {
            "metrics": {
                "latency_ms": {
                    "baseline": [10.0, 12.5, 9.8, 11.2, 10.6, 11.9, 9.9, 10.8],
                    "candidate": [10.1, 11.8, 9.7, 11.4, 10.2, 12.1, 9.8, 10.7],
                    "direction": "lower",
                    "mode": "improve",
                    "min_speedup": 1.05,
                }
            }
        },
        resamples=2000,
        seed=42,
    )
    assert case2["overall_verdict"] == "FAIL", case2

    # 3) Fast candidate with accuracy regression -> FAIL (guardrail)
    case3 = evaluate_payload(
        {
            "metrics": {
                "latency_ms": {
                    "baseline": [10.0, 10.2, 10.1, 9.9, 10.3, 10.0],
                    "candidate": [6.0, 6.1, 5.9, 6.2, 6.0, 6.1],
                    "direction": "lower",
                    "mode": "improve",
                    "min_speedup": 1.05,
                },
                "accuracy": {
                    "baseline": [0.900, 0.902, 0.898, 0.901, 0.899, 0.900],
                    "candidate": [0.875, 0.878, 0.872, 0.876, 0.874, 0.877],
                    "direction": "higher",
                    "mode": "non_inferior",
                    "max_regression": 0.005,
                },
            }
        },
        resamples=2000,
        seed=42,
    )
    assert case3["overall_verdict"] == "FAIL" and "accuracy" in case3["failed_metrics"], case3

    # 4) Paired seed accuracy improvement with exact permutation & Hedges' g -> PASS
    case4 = evaluate_payload(
        {
            "paired": True,
            "metrics": {
                "accuracy": {
                    "baseline": [0.60, 0.72, 0.81, 0.55, 0.90, 0.67, 0.76, 0.84],
                    "candidate": [0.63, 0.75, 0.84, 0.58, 0.92, 0.70, 0.79, 0.87],
                    "direction": "higher",
                    "mode": "improve",
                    "min_delta": 0.02,
                }
            },
        },
        resamples=2000,
        seed=42,
    )
    assert case4["overall_verdict"] == "PASS", case4
    # 8/8 positive paired diffs -> exact sign-flip p = 2 / 2^8 = 0.0078125
    assert abs(case4["metrics"]["accuracy"]["exact_permutation_p"] - (2.0 / 256.0)) < 1e-5, case4
    assert case4["metrics"]["accuracy"]["effect_sizes"]["hedges_g"] > 5.0

    # 5) Small-seed n=3 triggers LOW_POWER advisory & exact permutation p = 0.25
    case5 = evaluate_payload(
        {
            "paired": True,
            "metrics": {
                "accuracy": {
                    "baseline": [0.70, 0.71, 0.72],
                    "candidate": [0.73, 0.74, 0.75],
                    "direction": "higher",
                    "mode": "improve",
                }
            },
        },
        resamples=2000,
        seed=42,
    )
    assert any("LOW_POWER" in w for w in case5["metrics"]["accuracy"]["warnings"]), case5
    assert abs(case5["metrics"]["accuracy"]["exact_permutation_p"] - 0.25) < 1e-6, case5

    # 6) Exact Holm-Bonferroni & BH-FDR verification
    adj = adjust_pvalues({"h1": 0.01, "h2": 0.04, "h3": 0.03, "h4": 0.20})
    assert abs(adj["h1"]["p_holm"] - 0.04) < 1e-6
    assert abs(adj["h3"]["p_holm"] - 0.09) < 1e-6
    assert abs(adj["h2"]["p_holm"] - 0.09) < 1e-6  # step-down monotone max(0.09, 0.08)
    assert abs(adj["h1"]["q_bh"] - 0.04) < 1e-6
    assert abs(adj["h2"]["q_bh"] - (4 / 3 * 0.04)) < 1e-5
    assert abs(adj["h3"]["q_bh"] - (4 / 3 * 0.04)) < 1e-5  # step-up monotone min

    # 7) Multi-variant factorial ablation + Holm correction + Pareto dominance
    case7 = evaluate_payload(
        {
            "paired": True,
            "baseline_name": "baseline",
            "metric_specs": {
                "latency_ms": {"direction": "lower", "mode": "improve", "min_speedup": 1.05, "pareto": True},
                "vram_gb": {"direction": "lower", "mode": "report_only", "pareto": True},
                "accuracy": {"direction": "higher", "mode": "non_inferior", "max_regression": 0.005, "pareto": True},
            },
            "variants": {
                "baseline": {
                    "latency_ms": [20.0, 20.4, 19.8, 20.2, 20.1, 20.3, 19.9, 20.2],
                    "vram_gb": [18.0, 18.0, 18.0, 18.0, 18.0, 18.0, 18.0, 18.0],
                    "accuracy": [0.840, 0.842, 0.838, 0.841, 0.839, 0.840, 0.841, 0.839],
                },
                "+A_fused": {
                    "latency_ms": [14.0, 14.2, 13.9, 14.1, 14.0, 14.3, 13.8, 14.1],
                    "vram_gb": [14.0, 14.0, 14.0, 14.0, 14.0, 14.0, 14.0, 14.0],
                    "accuracy": [0.841, 0.843, 0.839, 0.842, 0.840, 0.841, 0.841, 0.840],
                },
                "+B_quant_bad": {
                    "latency_ms": [11.0, 11.2, 10.9, 11.1, 11.0, 11.3, 10.8, 11.1],
                    "vram_gb": [10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0],
                    "accuracy": [0.805, 0.807, 0.803, 0.806, 0.804, 0.805, 0.806, 0.804],
                },
                "+C_noisy": {
                    "latency_ms": [19.8, 20.5, 19.7, 20.1, 20.0, 20.4, 19.8, 20.1],
                    "vram_gb": [18.5, 18.5, 18.5, 18.5, 18.5, 18.5, 18.5, 18.5],
                    "accuracy": [0.839, 0.841, 0.838, 0.840, 0.838, 0.839, 0.840, 0.838],
                },
            },
        },
        resamples=2000,
        seed=42,
        correction="holm",
    )
    assert case7["overall_verdict"] == "PASS", case7
    assert case7["passing_variants"] == ["+A_fused"], case7["passing_variants"]
    assert "+A_fused" in case7["pareto"]["frontier"]
    assert case7["pareto"]["feasible_frontier"] == ["+A_fused"], case7["pareto"]
    assert "baseline" in case7["pareto"]["dominated_by"]
    assert "+C_noisy" in case7["pareto"]["dominated_by"]

    # 8) NaN rejection
    nan_rejected = False
    try:
        evaluate_payload({"baseline": [1.0, float("nan")], "candidate": [0.8, 0.9]})
    except ValueError:
        nan_rejected = True
    assert nan_rejected, "NaN input must be rejected"

    report = {
        "self_test": "PASS",
        "cases_verified": 8,
        "single_pair_sample": {
            "speedup_median": case1["metrics"]["latency_ms"]["speedup_median"],
            "speedup_ci": case1["metrics"]["latency_ms"]["speedup_ci"],
            "cliffs_delta": case1["metrics"]["latency_ms"]["effect_sizes"]["cliffs_delta"],
        },
        "small_seed_advisory": {
            "exact_permutation_p_n3": case5["metrics"]["accuracy"]["exact_permutation_p"],
            "warnings": case5["metrics"]["accuracy"]["warnings"],
        },
        "multi_variant_sample": {
            "passing_variants": case7["passing_variants"],
            "pareto_frontier": case7["pareto"]["frontier"],
            "feasible_frontier": case7["pareto"]["feasible_frontier"],
            "dominated_variants": list(case7["pareto"]["dominated_by"].keys()),
        },
    }
    print(json.dumps(report, indent=2))
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Research-grade Bootstrap/Permutation/FDR/Pareto statistical ablation verifier."
    )
    p.add_argument("--input", type=str, help="Path to JSON file ('-' for stdin).")
    p.add_argument("--paired", action="store_true", default=None, help="Force paired resampling & tests.")
    p.add_argument("--resamples", type=int, default=5000, help="Bootstrap resamples (default: 5000).")
    p.add_argument("--alpha", type=float, default=0.05, help="Significance level alpha (default: 0.05 -> 95%% CI).")
    p.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42).")
    p.add_argument("--min-speedup", type=float, default=1.05, help="Min practical speedup for lower-is-better metrics.")
    p.add_argument("--max-regression", type=float, default=0.005, help="Max regression for non_inferior guardrails.")
    p.add_argument(
        "--correction",
        choices=("holm", "bh", "none"),
        default="holm",
        help="Multiple-testing correction when >= 2 improve hypotheses are evaluated (default: holm).",
    )
    p.add_argument("--no-fail-exit", action="store_true", help="Exit 0 even if overall_verdict is FAIL.")
    p.add_argument("--self-test", action="store_true", help="Run built-in verification suite and exit.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.self_test:
        return run_self_test()
    if not args.input:
        print("Error: --input <file.json | -> or --self-test is required.", file=sys.stderr)
        return 1

    raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    payload = json.loads(raw)
    report = evaluate_payload(
        payload,
        paired_override=args.paired,
        resamples=args.resamples,
        alpha=args.alpha,
        seed=args.seed,
        min_speedup=args.min_speedup,
        max_regression=args.max_regression,
        correction=args.correction,
    )
    print(json.dumps(report, indent=2))
    if report["overall_verdict"] != "PASS" and not args.no_fail_exit:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
