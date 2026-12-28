#!/usr/bin/env python3
"""Zero-dependency 6-engine Verification & Validation (V&V) audit tool (Python 3 stdlib only).

Engines:
  1. convergence       - MMS / exact-reference O(h^p) (pairwise, OLS, R^2, finest-pair guard)
  2. gci               - True 3-grid Roache GCI WITHOUT exact solution (uniform/non-uniform r, AR)
  3. invariants        - Conservation + OLS secular-drift vs bounded-symplectic-oscillation detector
  4. dissipation       - Thermodynamic / Lyapunov / free-energy monotonicity (dF/dt<=tol or dS/dt>=-tol)
  5. matrix_invariants - Stoichiometric / charge conservation E*n(t) = E*n(0) + positivity
     quantum_cptp      - Complex density matrix CPTP (Hermiticity, Tr=1, purity<=1, Jacobi lambda_min>=0)
  6. stochastic/fields - MCMC/MD Sokal automatic-windowing tau_int, N_eff, corrected SE, & field bounds
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def _is_real(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _is_finite(val: Any) -> bool:
    return _is_real(val) and math.isfinite(float(val))


def _check_finite_seq(seq: Any, label: str) -> tuple[list[float], list[str]]:
    errors: list[str] = []
    if not isinstance(seq, list) or len(seq) == 0:
        return [], [f"{label}: expected non-empty list of numbers"]
    out: list[float] = []
    for idx, item in enumerate(seq):
        if not _is_finite(item):
            errors.append(f"{label}[{idx}]: non-finite or non-numeric ({item!r})")
        else:
            out.append(float(item))
    return out, errors


def _ols_line(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0.0:
        raise ValueError("Identical abscissa values; cannot fit OLS line.")
    slope = sxy / sxx
    intercept = my - slope * mx
    if syy == 0.0:
        r2 = 1.0 if slope == 0.0 else 0.0
    else:
        ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
        r2 = max(0.0, 1.0 - ss_res / syy)
    return slope, intercept, r2


def evaluate_convergence(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_convergence"))
    reasons: list[str] = []
    hs, h_errs = _check_finite_seq(spec.get("step_sizes"), "step_sizes")
    es, e_errs = _check_finite_seq(spec.get("errors"), "errors")
    reasons.extend(h_errs + e_errs)
    if h_errs or e_errs:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": reasons}
    if len(hs) != len(es):
        reasons.append(f"Length mismatch: step_sizes({len(hs)}) != errors({len(es)})")
    if len(hs) < 2:
        reasons.append("At least 2 refinement levels required.")
    if any(h <= 0.0 for h in hs):
        reasons.append("All step_sizes must be strictly positive.")
    if any(e <= 0.0 for e in es):
        reasons.append("All errors must be strictly positive.")
    if reasons:
        return {"name": name, "status": "FAIL", "finite": True, "reasons": reasons}

    pairs = sorted(zip(hs, es), key=lambda kv: kv[0], reverse=True)
    hs_s, es_s = [p[0] for p in pairs], [p[1] for p in pairs]
    for i in range(len(hs_s) - 1):
        if hs_s[i] <= hs_s[i + 1]:
            return {"name": name, "status": "FAIL", "finite": True, "reasons": [f"Duplicate step_size: {hs_s[i]}"]}

    ratios = [hs_s[i] / hs_s[i + 1] for i in range(len(hs_s) - 1)]
    pairwise = [math.log(es_s[i] / es_s[i + 1]) / math.log(ratios[i]) for i in range(len(ratios))]
    ols_p, _, r2 = _ols_line([math.log(h) for h in hs_s], [math.log(e) for e in es_s])
    last_p = pairwise[-1]
    monotone = all(es_s[i + 1] < es_s[i] for i in range(len(es_s) - 1))
    c_vals = [e / (h**ols_p) for h, e in zip(hs_s, es_s)]
    c_spread = max(c_vals) / min(c_vals) if min(c_vals) > 0.0 else None

    if bool(spec.get("monotone_required", True)) and not monotone:
        reasons.append("Errors did not decrease monotonically under refinement.")
    exp = spec.get("expected_order")
    tol = float(spec.get("order_tolerance", 0.15))
    if exp is not None:
        if not _is_finite(exp):
            reasons.append(f"Invalid expected_order: {exp!r}")
        else:
            exp_f = float(exp)
            if ols_p < exp_f - tol:
                reasons.append(f"OLS order {ols_p:.4f} < {exp_f:.4f} - {tol:.4f}")
            if bool(spec.get("check_last_pair", True)) and last_p < exp_f - tol:
                reasons.append(f"Finest-pair order {last_p:.4f} < {exp_f:.4f} - {tol:.4f}")
    min_r2 = spec.get("min_r2")
    if min_r2 is not None and _is_finite(min_r2) and r2 < float(min_r2):
        reasons.append(f"Log-log R^2 {r2:.5f} < min_r2 {float(min_r2):.5f}")

    return {
        "name": name, "status": "PASS" if not reasons else "FAIL", "finite": True,
        "levels": len(hs_s), "step_sizes_sorted": hs_s, "errors_sorted": es_s,
        "refinement_ratios": [round(r, 6) for r in ratios],
        "pairwise_orders": [round(p, 6) for p in pairwise],
        "ols_order": round(ols_p, 6), "last_pair_order": round(last_p, 6), "ols_r2": round(r2, 6),
        "monotonic_decreasing": monotone,
        "asymptotic_const_spread": round(c_spread, 6) if c_spread is not None else None,
        "reasons": reasons,
    }


def _solve_gci_order(r21: float, r32: float, eps32: float, eps21: float) -> tuple[float, int]:
    ratio = eps32 / eps21
    s = 1 if ratio >= 0.0 else -1
    log_abs_ratio, ln_r21 = math.log(abs(ratio)), math.log(r21)
    if abs(r21 - r32) <= 1e-12 * max(r21, r32):
        return abs(log_abs_ratio) / ln_r21, s

    def residual(p: float) -> float:
        num, den = r21**p - s, r32**p - s
        if num <= 0.0 or den <= 0.0:
            return float("nan")
        return p - abs(log_abs_ratio + math.log(num / den)) / ln_r21

    p = max(0.05, abs(log_abs_ratio) / ln_r21)
    for _ in range(200):
        num, den = r21**p - s, r32**p - s
        if num <= 0.0 or den <= 0.0:
            break
        p_new = 0.5 * p + 0.5 * (abs(log_abs_ratio + math.log(num / den)) / ln_r21)
        if abs(p_new - p) < 1e-12:
            return p_new, s
        p = max(1e-4, min(30.0, p_new))

    lo, hi = 1e-4, 25.0
    flo, fhi = residual(lo), residual(hi)
    if math.isfinite(flo) and math.isfinite(fhi) and flo * fhi <= 0.0:
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            fmid = residual(mid)
            if not math.isfinite(fmid):
                break
            if abs(fmid) < 1e-12 or (hi - lo) < 1e-12:
                return mid, s
            if flo * fmid <= 0.0:
                hi, fhi = mid, fmid
            else:
                lo, flo = mid, fmid
    return p, s


def evaluate_gci(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_gci"))
    reasons: list[str] = []
    hs, h_errs = _check_finite_seq(spec.get("step_sizes"), "step_sizes")
    fs, f_errs = _check_finite_seq(spec.get("values"), "values")
    reasons.extend(h_errs + f_errs)
    if h_errs or f_errs:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": reasons}
    if len(hs) != 3 or len(fs) != 3:
        reasons.append("Roache GCI requires exactly 3 refinement levels.")
    if any(h <= 0.0 for h in hs):
        reasons.append("All step_sizes must be strictly positive.")
    if reasons:
        return {"name": name, "status": "FAIL", "finite": True, "reasons": reasons}

    (h3, f3), (h2, f2), (h1, f1) = sorted(zip(hs, fs), key=lambda kv: kv[0], reverse=True)
    if h3 <= h2 or h2 <= h1:
        return {"name": name, "status": "FAIL", "finite": True, "reasons": ["All 3 step_sizes must be distinct."]}

    r32, r21 = h3 / h2, h2 / h1
    eps32, eps21 = f3 - f2, f2 - f1
    fs_factor = float(spec.get("safety_factor", 1.25))
    if abs(eps21) <= 1e-30 or abs(eps32) <= 1e-30:
        return {"name": name, "status": "FAIL", "finite": True, "reasons": ["Zero grid difference; GCI undefined."]}

    conv_ratio = eps21 / eps32
    if conv_ratio < 0.0:
        conv_type = "oscillatory"
        if bool(spec.get("reject_oscillatory", True)):
            reasons.append(f"Oscillatory convergence (eps21/eps32 = {conv_ratio:.4f} < 0).")
    elif abs(conv_ratio) >= 1.0:
        conv_type = "divergent"
        reasons.append(f"Grid divergence (|eps21/eps32| = {abs(conv_ratio):.4f} >= 1).")
    else:
        conv_type = "monotonic"

    p_obs, sign_s = _solve_gci_order(r21, r32, eps32, eps21)
    denom21, denom32 = r21**p_obs - 1.0, r32**p_obs - 1.0
    if denom21 <= 0.0 or denom32 <= 0.0:
        return {"name": name, "status": "FAIL", "finite": True, "reasons": [f"Non-positive Richardson denom (p={p_obs:.4f})."]}

    f_ext = (r21**p_obs * f1 - f2) / denom21
    zero_eps = float(spec.get("zero_ref_eps", 1e-15))
    gci21_abs = fs_factor * abs(eps21) / denom21
    gci32_abs = fs_factor * abs(eps32) / denom32

    gci21_rel: float | None = None
    ar_obs: float | None = None
    if abs(f1) > zero_eps and abs(f2) > zero_eps:
        gci21_rel = gci21_abs / abs(f1)
        gci32_rel = gci32_abs / abs(f2)
        if gci21_rel > 0.0:
            ar_obs = gci32_rel / ((r21**p_obs) * gci21_rel)

    exp, order_tol = spec.get("expected_order"), float(spec.get("order_tolerance", 0.2))
    ar_th: float | None = None
    if exp is not None and _is_finite(exp):
        p_th = float(exp)
        if p_obs < p_th - order_tol:
            reasons.append(f"Observed GCI order {p_obs:.4f} < {p_th:.4f} - {order_tol:.4f}")
        g21_th = fs_factor * abs(eps21) / (r21**p_th - 1.0)
        g32_th = fs_factor * abs(eps32) / (r32**p_th - 1.0)
        if abs(f1) > zero_eps and abs(f2) > zero_eps and g21_th > 0.0:
            ar_th = (g32_th / abs(f2)) / ((r21**p_th) * (g21_th / abs(f1)))
        elif g21_th > 0.0:
            ar_th = g32_th / ((r21**p_th) * g21_th)

    ar_tol = spec.get("asymptotic_range_tol")
    if ar_tol is not None and _is_finite(ar_tol):
        ar_check = ar_th if ar_th is not None else ar_obs
        if ar_check is not None and abs(ar_check - 1.0) > float(ar_tol):
            reasons.append(f"Asymptotic range {ar_check:.4f} outside 1.0 +/- {float(ar_tol):.4f}")

    max_rel, max_abs = spec.get("max_gci_fine_rel"), spec.get("max_gci_fine_abs")
    if max_rel is not None and _is_finite(max_rel):
        if gci21_rel is None:
            reasons.append("Relative GCI undefined (|f1| near 0); supply max_gci_fine_abs.")
        elif gci21_rel > float(max_rel):
            reasons.append(f"Fine GCI_21 {gci21_rel:.6e} > {float(max_rel):.6e}")
    if max_abs is not None and _is_finite(max_abs) and gci21_abs > float(max_abs):
        reasons.append(f"Fine GCI_21_abs {gci21_abs:.6e} > {float(max_abs):.6e}")

    return {
        "name": name, "status": "PASS" if not reasons else "FAIL", "finite": True,
        "convergence_type": conv_type, "sign_s": sign_s,
        "step_sizes_sorted": [h3, h2, h1], "values_sorted": [f3, f2, f1],
        "r32": round(r32, 6), "r21": round(r21, 6), "observed_order": round(p_obs, 6),
        "f_extrapolated": f_ext, "gci_fine_abs": gci21_abs, "gci_coarse_abs": gci32_abs,
        "gci_fine_rel": gci21_rel, "gci_fine_pct": round(100.0 * gci21_rel, 6) if gci21_rel is not None else None,
        "asymptotic_range_obs": round(ar_obs, 6) if ar_obs is not None else None,
        "asymptotic_range_th": round(ar_th, 6) if ar_th is not None else None,
        "reasons": reasons,
    }


def evaluate_invariant(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_invariant"))
    vals, v_errs = _check_finite_seq(spec.get("values"), "values")
    if v_errs:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": v_errs}

    reasons: list[str] = []
    if spec.get("times") is not None:
        ts, t_errs = _check_finite_seq(spec["times"], "times")
        if t_errs:
            return {"name": name, "status": "FAIL", "finite": False, "reasons": t_errs}
        if len(ts) != len(vals):
            return {"name": name, "status": "FAIL", "finite": True, "reasons": ["times/values length mismatch"]}
    else:
        ts = [float(i) for i in range(len(vals))]

    ref_raw = spec.get("reference_value")
    if ref_raw is not None:
        if not _is_finite(ref_raw):
            return {"name": name, "status": "FAIL", "finite": False, "reasons": [f"Non-finite reference_value: {ref_raw!r}"]}
        q0 = float(ref_raw)
    else:
        q0 = vals[0]

    abs_drifts = [abs(v - q0) for v in vals]
    max_abs, final_abs = max(abs_drifts), abs_drifts[-1]
    min_v, max_v = min(vals), max(vals)
    zero_eps = float(spec.get("zero_ref_eps", 1e-15))
    max_rel = (max_abs / abs(q0)) if abs(q0) > zero_eps else None
    final_rel = (final_abs / abs(q0)) if abs(q0) > zero_eps else None

    drift_slope = drift_r2 = secular_ratio = net_linear_drift = 0.0
    tspan = ts[-1] - ts[0]
    if len(vals) >= 3 and tspan > 0.0:
        drift_slope, _, drift_r2 = _ols_line(ts, vals)
        net_linear_drift = abs(drift_slope * tspan)
        secular_ratio = net_linear_drift / max(1e-30, max_abs)

    tol_rel, tol_abs = spec.get("max_rel_drift"), spec.get("max_abs_drift")
    if tol_rel is not None:
        if not _is_finite(tol_rel) or float(tol_rel) < 0.0:
            reasons.append(f"Invalid max_rel_drift: {tol_rel!r}")
        elif max_rel is None:
            if tol_abs is None:
                reasons.append(f"|Q0|={abs(q0):.3e} <= {zero_eps:.1e}; provide max_abs_drift.")
        elif max_rel > float(tol_rel):
            reasons.append(f"max|dQ/Q0| = {max_rel:.6e} > {float(tol_rel):.6e}")
    if tol_abs is not None:
        if not _is_finite(tol_abs) or float(tol_abs) < 0.0:
            reasons.append(f"Invalid max_abs_drift: {tol_abs!r}")
        elif max_abs > float(tol_abs):
            reasons.append(f"max|dQ| = {max_abs:.6e} > {float(tol_abs):.6e}")

    max_rate = spec.get("max_abs_drift_rate")
    if max_rate is not None and _is_finite(max_rate) and abs(drift_slope) > float(max_rate):
        reasons.append(f"|dQ/dt| = {abs(drift_slope):.6e} > {float(max_rate):.6e}")

    if bool(spec.get("reject_secular_drift", False)):
        r2_thr = float(spec.get("secular_r2_threshold", 0.7))
        ratio_thr = float(spec.get("secular_ratio_threshold", 0.5))
        min_abs = float(spec.get("secular_min_abs", 1e-12))
        if drift_r2 >= r2_thr and secular_ratio >= ratio_thr and net_linear_drift > min_abs:
            reasons.append(f"Secular drift detected (slope={drift_slope:.4e}, R^2={drift_r2:.4f}, ratio={secular_ratio:.4f}).")

    if bool(spec.get("non_negative", False)) and min_v < 0.0:
        reasons.append(f"Positivity violated: min(Q) = {min_v:.6e} < 0")

    return {
        "name": name, "status": "PASS" if not reasons else "FAIL", "finite": True,
        "samples": len(vals), "q0": q0, "min": min_v, "max": max_v,
        "max_abs_drift": max_abs, "final_abs_drift": final_abs,
        "max_rel_drift": max_rel, "final_rel_drift": final_rel,
        "drift_slope": drift_slope, "drift_r2": round(drift_r2, 6),
        "secular_drift_ratio": round(secular_ratio, 6), "reasons": reasons,
    }

def evaluate_dissipation(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_dissipation"))
    vals, v_errs = _check_finite_seq(spec.get("values"), "values")
    if v_errs:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": v_errs}
    if len(vals) < 2:
        return {"name": name, "status": "FAIL", "finite": True, "reasons": ["At least 2 points required."]}

    direction = str(spec.get("direction", "non_increasing"))
    if direction not in ("non_increasing", "non_decreasing"):
        return {"name": name, "status": "FAIL", "finite": True, "reasons": [f"Invalid direction '{direction}'."]}

    tol = float(spec.get("step_tolerance", 1e-12))
    diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
    violations = [d for d in diffs if d > tol] if direction == "non_increasing" else [-d for d in diffs if d < -tol]
    max_viol = max(violations) if violations else 0.0
    net_change = vals[-1] - vals[0]

    reasons: list[str] = []
    if violations:
        reasons.append(f"Monotonicity ({direction}) violated {len(violations)}x; max={max_viol:.6e} > {tol:.6e}")
    if bool(spec.get("require_net_progress", False)):
        if direction == "non_increasing" and net_change >= -tol:
            reasons.append(f"Expected net decrease but net_change = {net_change:.6e}")
        elif direction == "non_decreasing" and net_change <= tol:
            reasons.append(f"Expected net increase but net_change = {net_change:.6e}")

    return {
        "name": name, "status": "PASS" if not reasons else "FAIL", "finite": True,
        "direction": direction, "steps": len(diffs), "initial": vals[0], "final": vals[-1],
        "net_change": net_change, "violation_count": len(violations), "max_violation": max_viol,
        "reasons": reasons,
    }


def evaluate_matrix_invariant(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_matrix_invariant"))
    mat_raw, states_raw = spec.get("matrix"), spec.get("states")
    if not isinstance(mat_raw, list) or not mat_raw or not isinstance(states_raw, list) or not states_raw:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": ["'matrix' and 'states' must be non-empty 2D lists."]}

    mat: list[list[float]] = []
    ncols = None
    for r_idx, row in enumerate(mat_raw):
        r_vals, r_errs = _check_finite_seq(row, f"matrix[{r_idx}]")
        if r_errs:
            return {"name": name, "status": "FAIL", "finite": False, "reasons": r_errs}
        if ncols is None:
            ncols = len(r_vals)
        elif len(r_vals) != ncols:
            return {"name": name, "status": "FAIL", "finite": True, "reasons": [f"Ragged matrix row {r_idx}."]}
        mat.append(r_vals)

    states: list[list[float]] = []
    for t_idx, st in enumerate(states_raw):
        s_vals, s_errs = _check_finite_seq(st, f"states[{t_idx}]")
        if s_errs:
            return {"name": name, "status": "FAIL", "finite": False, "reasons": s_errs}
        if len(s_vals) != ncols:
            return {"name": name, "status": "FAIL", "finite": True, "reasons": [f"states[{t_idx}] width != {ncols}."]}
        states.append(s_vals)

    row_names = spec.get("row_names") or [f"row_{i}" for i in range(len(mat))]
    tol_abs, tol_rel = spec.get("max_abs_drift", 1e-11), spec.get("max_rel_drift")
    non_neg, neg_tol = bool(spec.get("non_negative_states", True)), float(spec.get("state_neg_tol", 0.0))

    reasons: list[str] = []
    min_state = min(min(st) for st in states)
    if non_neg and min_state < -neg_tol:
        reasons.append(f"Negative state detected: min(n) = {min_state:.6e} < -{neg_tol:.6e}")

    row_reports: list[dict[str, Any]] = []
    max_global_abs = 0.0
    for i, row in enumerate(mat):
        series = [sum(a * b for a, b in zip(row, st)) for st in states]
        b0 = series[0]
        m_abs = max(abs(v - b0) for v in series)
        max_global_abs = max(max_global_abs, m_abs)
        m_rel = (m_abs / abs(b0)) if abs(b0) > 1e-15 else None
        r_label = str(row_names[i]) if i < len(row_names) else f"row_{i}"
        if tol_abs is not None and _is_finite(tol_abs) and m_abs > float(tol_abs):
            reasons.append(f"{r_label}: max|d(En)| = {m_abs:.6e} > {float(tol_abs):.6e}")
        if tol_rel is not None and _is_finite(tol_rel) and m_rel is not None and m_rel > float(tol_rel):
            reasons.append(f"{r_label}: max|d(En)/b0| = {m_rel:.6e} > {float(tol_rel):.6e}")
        row_reports.append({"row": r_label, "b0": b0, "max_abs_drift": m_abs, "max_rel_drift": m_rel})

    return {
        "name": name, "status": "PASS" if not reasons else "FAIL", "finite": True,
        "rows": len(mat), "timesteps": len(states), "min_state": min_state,
        "max_global_abs_drift": max_global_abs, "row_reports": row_reports, "reasons": reasons,
    }


def _jacobi_symmetric_eigenvalues(mat: list[list[float]], max_sweeps: int = 100) -> list[float]:
    n = len(mat)
    a = [row[:] for row in mat]
    for _ in range(max_sweeps):
        off_max = 0.0
        for p in range(n):
            for q in range(p + 1, n):
                apq = abs(a[p][q])
                if apq > off_max:
                    off_max = apq
                if apq <= 1e-15:
                    continue
                app, aqq, pq = a[p][p], a[q][q], a[p][q]
                tau = (aqq - app) / (2.0 * pq)
                t = (1.0 / (tau + math.sqrt(1.0 + tau * tau))) if tau >= 0.0 else (-1.0 / (-tau + math.sqrt(1.0 + tau * tau)))
                c = 1.0 / math.sqrt(1.0 + t * t)
                s = t * c
                a[p][p], a[q][q] = app - t * pq, aqq + t * pq
                a[p][q] = a[q][p] = 0.0
                for k in range(n):
                    if k != p and k != q:
                        akp, akq = a[k][p], a[k][q]
                        a[k][p] = a[p][k] = c * akp - s * akq
                        a[k][q] = a[q][k] = s * akp + c * akq
        if off_max <= 1e-14:
            break
    return sorted(a[i][i] for i in range(n))


def evaluate_quantum_cptp(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_quantum_cptp"))
    rho_raw = spec.get("rho")
    if not isinstance(rho_raw, list) or not rho_raw:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": ["'rho' must be non-empty square matrix."]}

    n = len(rho_raw)
    rho: list[list[complex]] = []
    for i, row in enumerate(rho_raw):
        if not isinstance(row, list) or len(row) != n:
            return {"name": name, "status": "FAIL", "finite": True, "reasons": [f"rho[{i}] length != {n}."]}
        crow: list[complex] = []
        for j, entry in enumerate(row):
            if _is_finite(entry):
                crow.append(complex(float(entry), 0.0))
            elif isinstance(entry, list) and len(entry) == 2 and _is_finite(entry[0]) and _is_finite(entry[1]):
                crow.append(complex(float(entry[0]), float(entry[1])))
            else:
                return {"name": name, "status": "FAIL", "finite": False, "reasons": [f"Invalid rho[{i}][{j}]: {entry!r}"]}
        rho.append(crow)

    herm_tol = float(spec.get("hermitian_tol", 1e-10))
    tr_tol = float(spec.get("trace_tol", 1e-10))
    eig_tol = float(spec.get("eig_tol", 1e-10))

    herm_err = max(abs(rho[i][j] - rho[j][i].conjugate()) for i in range(n) for j in range(n))
    tr = sum(rho[i][i] for i in range(n))
    tr_err = abs(tr - 1.0)
    purity = sum(rho[i][k] * rho[k][i] for i in range(n) for k in range(n)).real

    m2 = [[0.0] * (2 * n) for _ in range(2 * n)]
    for i in range(n):
        for j in range(n):
            hij = 0.5 * (rho[i][j] + rho[j][i].conjugate())
            m2[i][j] = m2[i + n][j + n] = hij.real
            m2[i][j + n], m2[i + n][j] = -hij.imag, hij.imag

    all_eigs_2n = _jacobi_symmetric_eigenvalues(m2)
    eigs = [0.5 * (all_eigs_2n[2 * k] + all_eigs_2n[2 * k + 1]) for k in range(n)]
    lam_min, lam_max = eigs[0], eigs[-1]

    reasons: list[str] = []
    if herm_err > herm_tol:
        reasons.append(f"Non-Hermitian rho: {herm_err:.6e} > {herm_tol:.6e}")
    if tr_err > tr_tol:
        reasons.append(f"|Tr(rho) - 1| = {tr_err:.6e} > {tr_tol:.6e}")
    if lam_min < -eig_tol:
        reasons.append(f"CPTP positivity violated: lambda_min = {lam_min:.6e} < -{eig_tol:.6e}")
    if purity > 1.0 + tr_tol:
        reasons.append(f"Unphysical purity Tr(rho^2) = {purity:.6f} > 1 + {tr_tol:.1e}")

    return {
        "name": name, "status": "PASS" if not reasons else "FAIL", "finite": True,
        "dim": n, "hermitian_error": herm_err, "trace_real": tr.real, "trace_imag": tr.imag,
        "trace_error": tr_err, "purity": round(purity, 8),
        "eigenvalues": [round(ev, 10) for ev in eigs], "lambda_min": lam_min, "lambda_max": lam_max,
        "reasons": reasons,
    }


def evaluate_stochastic(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_stochastic"))
    vals, v_errs = _check_finite_seq(spec.get("values"), "values")
    if v_errs:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": v_errs}
    n = len(vals)
    if n < 8:
        return {"name": name, "status": "FAIL", "finite": True, "reasons": ["At least 8 samples required."]}

    mean = sum(vals) / n
    centered = [v - mean for v in vals]
    var = sum(c * c for c in centered) / (n - 1)
    std = math.sqrt(var)
    se_naive = std / math.sqrt(n)
    c_win = float(spec.get("sokal_c", 5.0))
    max_lag = min(n // 2, int(spec.get("max_lag", n // 2)))

    if var <= 1e-30:
        tau_int, window_m = 0.5, 0
    else:
        c0 = sum(c * c for c in centered) / n
        tau_int, window_m = 0.5, 0
        for k in range(1, max_lag + 1):
            ck = sum(centered[i] * centered[i + k] for i in range(n - k)) / n
            tau_int += ck / c0
            window_m = k
            if k >= c_win * max(0.5, tau_int):
                break
        tau_int = max(0.5, tau_int)

    n_eff = n / (2.0 * tau_int)
    se_corr = std / math.sqrt(max(1e-12, n_eff))
    inflation = math.sqrt(2.0 * tau_int)

    reasons: list[str] = []
    min_neff = spec.get("min_n_eff")
    if min_neff is not None and _is_finite(min_neff) and n_eff < float(min_neff):
        reasons.append(f"N_eff = {n_eff:.2f} < min_n_eff {float(min_neff):.2f}")
    max_tau = spec.get("max_tau_int")
    if max_tau is not None and _is_finite(max_tau) and tau_int > float(max_tau):
        reasons.append(f"tau_int = {tau_int:.3f} > max_tau_int {float(max_tau):.3f}")

    z_score: float | None = None
    exp_mean = spec.get("expected_mean")
    if exp_mean is not None and _is_finite(exp_mean):
        z_score = abs(mean - float(exp_mean)) / max(1e-30, se_corr)
        max_z = float(spec.get("max_z_score", 3.0))
        if z_score > max_z:
            reasons.append(f"Mean {mean:.6e} deviates from {float(exp_mean):.6e} by z={z_score:.2f} > {max_z:.2f}")

    return {
        "name": name, "status": "PASS" if not reasons else "FAIL", "finite": True,
        "samples": n, "mean": mean, "std": std, "sokal_window_m": window_m,
        "tau_int": round(tau_int, 6), "n_eff": round(n_eff, 4),
        "se_naive": se_naive, "se_corrected": se_corr, "se_inflation_factor": round(inflation, 6),
        "z_score": round(z_score, 4) if z_score is not None else None, "reasons": reasons,
    }


def evaluate_field(spec: dict[str, Any]) -> dict[str, Any]:
    name = str(spec.get("name", "unnamed_field"))
    vals, v_errs = _check_finite_seq(spec.get("values"), "values")
    if v_errs:
        return {"name": name, "status": "FAIL", "finite": False, "reasons": v_errs}

    reasons: list[str] = []
    min_v, max_v, mean_v = min(vals), max(vals), sum(vals) / len(vals)
    if bool(spec.get("non_negative", False)) and min_v < 0.0:
        reasons.append(f"Positivity violated: min = {min_v:.6e} < 0")
    min_b, max_b = spec.get("min_bound"), spec.get("max_bound")
    if min_b is not None and _is_finite(min_b) and min_v < float(min_b):
        reasons.append(f"min = {min_v:.6e} < min_bound {float(min_b):.6e}")
    if max_b is not None and _is_finite(max_b) and max_v > float(max_b):
        reasons.append(f"max = {max_v:.6e} > max_bound {float(max_b):.6e}")

    return {"name": name, "status": "PASS" if not reasons else "FAIL", "finite": True, "samples": len(vals), "min": min_v, "max": max_v, "mean": mean_v, "reasons": reasons}


def evaluate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Top-level JSON input must be an object.")
    section_map = [
        ("convergence", evaluate_convergence), ("gci", evaluate_gci),
        ("invariants", evaluate_invariant), ("dissipation", evaluate_dissipation),
        ("matrix_invariants", evaluate_matrix_invariant), ("quantum_cptp", evaluate_quantum_cptp),
        ("stochastic", evaluate_stochastic), ("fields", evaluate_field),
    ]
    results: dict[str, list[dict[str, Any]]] = {}
    all_checks: list[dict[str, Any]] = []
    for key, fn in section_map:
        items = payload.get(key, [])
        if not isinstance(items, list):
            raise ValueError(f"Section '{key}' must be a JSON array.")
        evaluated = [fn(item) for item in items]
        results[key] = evaluated
        all_checks.extend(evaluated)

    total = len(all_checks)
    passed = sum(1 for r in all_checks if r["status"] == "PASS")
    failed = total - passed
    finite_all = all(bool(r.get("finite", False)) for r in all_checks)
    overall = "PASS" if (total > 0 and failed == 0 and finite_all) else "FAIL"
    report: dict[str, Any] = {
        "case": payload.get("name", "vv_audit_report"), "status": overall, "finite_all": finite_all,
        "summary": {"total": total, "passed": passed, "failed": failed},
        "reasons": [] if total > 0 else ["No checks supplied in payload."],
    }
    for key, _ in section_map:
        if results[key]:
            report[key] = results[key]
    return report


def _solve_1d_heat_cn(n_cells: int, t_end: float = 0.25) -> tuple[float, float, float]:
    h, n_int = 1.0 / n_cells, n_cells - 1
    n_steps = max(1, int(round(t_end / h)))
    dt = t_end / n_steps
    lam = dt / (h * h)
    u = [math.sin(math.pi * (i + 1) * h) for i in range(n_int)]
    a, b, c = -0.5 * lam, 1.0 + lam, -0.5 * lam
    for _ in range(n_steps):
        rhs = [0.5 * lam * (u[i - 1] if i > 0 else 0.0) + (1.0 - lam) * u[i] + 0.5 * lam * (u[i + 1] if i < n_int - 1 else 0.0) for i in range(n_int)]
        cp, dp = [0.0] * n_int, [0.0] * n_int
        cp[0], dp[0] = c / b, rhs[0] / b
        for i in range(1, n_int):
            denom = b - a * cp[i - 1]
            cp[i], dp[i] = c / denom, (rhs[i] - a * dp[i - 1]) / denom
        u[-1] = dp[-1]
        for i in range(n_int - 2, -1, -1):
            u[i] = dp[i] - cp[i] * u[i + 1]
    decay = math.exp(-(math.pi**2) * t_end)
    l2_err = math.sqrt(h * sum((u[i] - decay * math.sin(math.pi * (i + 1) * h)) ** 2 for i in range(n_int)))
    return h, u[n_int // 2], l2_err


def _integrate_kepler_energies(method: str, dt: float, n_steps: int) -> tuple[list[float], list[float]]:
    x, y, vx, vy = 0.5, 0.0, 0.0, math.sqrt(3.0)
    def accel(px: float, py: float) -> tuple[float, float]:
        r3 = (px * px + py * py) ** 1.5
        return -px / r3, -py / r3
    def energy(px: float, py: float, vpx: float, vpy: float) -> float:
        return 0.5 * (vpx * vpx + vpy * vpy) - 1.0 / math.sqrt(px * px + py * py)
    times, energies = [0.0], [energy(x, y, vx, vy)]
    ax, ay = accel(x, y)
    stride = max(1, n_steps // 200)
    for step in range(1, n_steps + 1):
        if method == "verlet":
            x += vx * dt + 0.5 * ax * dt * dt
            y += vy * dt + 0.5 * ay * dt * dt
            ax2, ay2 = accel(x, y)
            vx += 0.5 * (ax + ax2) * dt
            vy += 0.5 * (ay + ay2) * dt
            ax, ay = ax2, ay2
        else:
            def deriv(s: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
                dax, day = accel(s[0], s[1])
                return s[2], s[3], dax, day
            s0 = (x, y, vx, vy)
            k1 = deriv(s0)
            k2 = deriv((s0[0] + 0.5 * dt * k1[0], s0[1] + 0.5 * dt * k1[1], s0[2] + 0.5 * dt * k1[2], s0[3] + 0.5 * dt * k1[3]))
            k3 = deriv((s0[0] + 0.5 * dt * k2[0], s0[1] + 0.5 * dt * k2[1], s0[2] + 0.5 * dt * k2[2], s0[3] + 0.5 * dt * k2[3]))
            k4 = deriv((s0[0] + dt * k3[0], s0[1] + dt * k3[1], s0[2] + dt * k3[2], s0[3] + dt * k3[3]))
            x += (dt / 6.0) * (k1[0] + 2.0 * k2[0] + 2.0 * k3[0] + k4[0])
            y += (dt / 6.0) * (k1[1] + 2.0 * k2[1] + 2.0 * k3[1] + k4[1])
            vx += (dt / 6.0) * (k1[2] + 2.0 * k2[2] + 2.0 * k3[2] + k4[2])
            vy += (dt / 6.0) * (k1[3] + 2.0 * k2[3] + 2.0 * k3[3] + k4[3])
        if step % stride == 0:
            times.append(step * dt)
            energies.append(energy(x, y, vx, vy))
    return times, energies


def _simulate_allen_cahn_energy(dt: float, n_steps: int) -> list[float]:
    n, dx, eps2 = 16, 1.0 / 16.0, 0.01
    u = [0.4 * math.sin(2.0 * math.pi * i * dx) + (0.05 if i % 2 == 0 else -0.05) for i in range(n)]
    def fe(arr: list[float]) -> float:
        return sum(dx * (0.5 * eps2 * ((arr[(i + 1) % n] - arr[i]) / dx) ** 2 + 0.25 * (arr[i] * arr[i] - 1.0) ** 2) for i in range(n))
    out = [fe(u)]
    for _ in range(n_steps):
        u = [u[i] + dt * (eps2 * (u[(i + 1) % n] - 2.0 * u[i] + u[(i - 1) % n]) / (dx * dx) - (u[i] ** 3 - u[i])) for i in range(n)]
        out.append(fe(u))
    return out


def _generate_ar1_chain(phi: float, n: int) -> list[float]:
    seed = 123456789
    def rand_u() -> float:
        nonlocal seed
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        return (seed + 1.0) / (0x7FFFFFFF + 2.0)
    sigma, x = math.sqrt(1.0 - phi * phi), 0.0
    out: list[float] = []
    for _ in range(n):
        u1, u2 = rand_u(), rand_u()
        x = phi * x + sigma * math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
        out.append(x)
    return out


def run_self_test() -> tuple[bool, dict[str, Any]]:
    h3, u3, e3 = _solve_1d_heat_cn(40)
    h2, u2, e2 = _solve_1d_heat_cn(80)
    h1, u1, e1 = _solve_1d_heat_cn(160)
    hn3, un3, _ = _solve_1d_heat_cn(32)
    hn2, un2, _ = _solve_1d_heat_cn(48)
    hn1, un1, _ = _solve_1d_heat_cn(80)
    tv, ev = _integrate_kepler_energies("verlet", dt=0.015, n_steps=4000)
    tr, er = _integrate_kepler_energies("rk4", dt=0.08, n_steps=2000)
    ac_ok = _simulate_allen_cahn_energy(dt=0.02, n_steps=30)
    ac_bad = _simulate_allen_cahn_energy(dt=0.25, n_steps=5)
    stoich_e = [[2.0, 0.0, 2.0], [0.0, 2.0, 1.0]]
    chem_ok = [[2.0, 1.0, 0.0], [1.4, 0.7, 0.6], [0.5, 0.25, 1.5], [0.0, 0.0, 2.0]]
    chem_clipped = [[2.0, 1.0, 0.0], [1.4, 0.7, 0.6], [0.0, 0.25, 1.5]]
    rho_valid = [[[0.7, 0.0], [0.2, -0.15]], [[0.2, 0.15], [0.3, 0.0]]]
    rho_bad = [[[0.9, 0.0], [0.4, 0.0]], [[0.4, 0.0], [0.1, 0.0]]]
    ar1 = _generate_ar1_chain(phi=0.8, n=2000)

    cases: list[tuple[str, str, dict[str, Any]]] = [
        ("live_pass_all_6_engines", "PASS", {
            "name": "live_multiphysics_6_engine_pass",
            "convergence": [{"name": "heat_1d_cn_l2", "step_sizes": [h1, h3, h2], "errors": [e1, e3, e2], "expected_order": 2.0, "order_tolerance": 0.1, "min_r2": 0.999}],
            "gci": [{"name": "heat_1d_cn_uniform_gci", "step_sizes": [h3, h2, h1], "values": [u3, u2, u1], "expected_order": 2.0, "order_tolerance": 0.1, "asymptotic_range_tol": 0.05, "max_gci_fine_rel": 1e-3}, {"name": "heat_1d_cn_nonuniform_gci", "step_sizes": [hn3, hn2, hn1], "values": [un3, un2, un1], "expected_order": 2.0, "order_tolerance": 0.1, "asymptotic_range_tol": 0.05, "max_gci_fine_rel": 5e-3}],
            "invariants": [{"name": "kepler_verlet_bounded_energy", "times": tv, "values": ev, "max_rel_drift": 5e-3, "reject_secular_drift": True}],
            "dissipation": [{"name": "allen_cahn_free_energy_decay", "values": ac_ok, "direction": "non_increasing", "step_tolerance": 1e-12, "require_net_progress": True}],
            "matrix_invariants": [{"name": "h2_o2_atom_balance", "matrix": stoich_e, "row_names": ["H", "O"], "states": chem_ok, "max_abs_drift": 1e-12}],
            "quantum_cptp": [{"name": "lindblad_qubit_rho", "rho": rho_valid}],
            "stochastic": [{"name": "ar1_mcmc_sokal_tau", "values": ar1, "expected_mean": 0.0, "max_z_score": 3.0, "min_n_eff": 120.0}],
            "fields": [{"name": "mass_fractions", "values": [0.0, 0.25, 0.75, 1.0], "non_negative": True, "max_bound": 1.0}],
        }),
        ("live_fail_rk4_secular_drift", "FAIL", {"name": "kepler_rk4_secular", "invariants": [{"name": "kepler_rk4_energy", "times": tr, "values": er, "max_rel_drift": 0.5, "reject_secular_drift": True}]}),
        ("live_fail_allen_cahn_uphill", "FAIL", {"name": "allen_cahn_blowup", "dissipation": [{"name": "allen_cahn_unstable", "values": ac_bad, "direction": "non_increasing", "step_tolerance": 1e-12}]}),
        ("live_fail_stoich_silent_clip", "FAIL", {"name": "silent_clip_atom_loss", "matrix_invariants": [{"name": "h2_o2_clipped", "matrix": stoich_e, "row_names": ["H", "O"], "states": chem_clipped, "max_abs_drift": 1e-12}]}),
        ("live_fail_redfield_negative_eig", "FAIL", {"name": "redfield_cptp_breach", "quantum_cptp": [{"name": "redfield_non_psd", "rho": rho_bad}]}),
        ("live_fail_gci_oscillatory_and_nan", "FAIL", {
            "name": "oscillatory_gci_and_nan",
            "gci": [{"name": "oscillatory_mesh", "step_sizes": [0.4, 0.2, 0.1], "values": [1.0, 1.1, 1.05], "reject_oscillatory": True}],
            "fields": [{"name": "density_nan", "values": [1.0, float("nan"), 0.9], "non_negative": True}],
        }),
    ]

    details: list[dict[str, Any]] = []
    all_ok = True
    for label, expected, payload in cases:
        res = evaluate_payload(payload)
        matched = res["status"] == expected
        extra: dict[str, Any] = {}
        if label == "live_pass_all_6_engines":
            p_mms, p_gci = res["convergence"][0]["ols_order"], res["gci"][0]["observed_order"]
            ar_th, tau = res["gci"][0]["asymptotic_range_th"], res["stochastic"][0]["tau_int"]
            extra = {"heat_mms_order": p_mms, "heat_gci_order": p_gci, "heat_gci_ar_th": ar_th, "ar1_sokal_tau_int": tau}
            if not (1.95 <= p_mms <= 2.05 and 1.95 <= p_gci <= 2.05 and 3.0 <= tau <= 6.5):
                matched = False
        elif label == "live_fail_rk4_secular_drift":
            extra = {"rk4_drift_r2": res["invariants"][0]["drift_r2"], "rk4_secular_ratio": res["invariants"][0]["secular_drift_ratio"]}
        elif label == "live_fail_redfield_negative_eig":
            extra = {"redfield_lambda_min": round(res["quantum_cptp"][0]["lambda_min"], 6)}
        elif label == "live_fail_gci_oscillatory_and_nan" and res["finite_all"]:
            matched = False
        all_ok = all_ok and matched
        details.append({"test": label, "expected": expected, "actual": res["status"], "matched": matched, "summary": res["summary"], **extra})

    return all_ok, {"mode": "self-test", "status": "PASS" if all_ok else "FAIL", "passed_tests": sum(1 for d in details if d["matched"]), "total_tests": len(details), "tests": details}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-dependency 6-engine scientific V&V audit tool.")
    parser.add_argument("--input", "-i", type=str, help="JSON input path or '-' for stdin.")
    parser.add_argument("--self-test", action="store_true", help="Run live physics V&V self-test suite.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    args = parser.parse_args(argv)
    indent = 2 if args.pretty else None

    if args.self_test:
        ok, report = run_self_test()
        print(json.dumps(report, indent=indent, allow_nan=False))
        return 0 if ok else 1

    if not args.input:
        parser.error("Provide --input <file.json|-> or --self-test.")

    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8-sig")
        report = evaluate_payload(json.loads(raw))
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, indent=indent, allow_nan=False))
        return 2

    print(json.dumps(report, indent=indent, allow_nan=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
