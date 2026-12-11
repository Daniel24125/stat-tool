"""Power and sample-size calculations.

Give exactly one of `n`, `power` or `effect` as None and it is solved for.
Effect sizes are Cohen's d (t-tests), Cohen's f (ANOVA), f² (regression) and r
(correlation); `conventions` in each result says what small/medium/large mean.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import stats
from scipy.optimize import brentq
from statsmodels.stats.power import FTestAnovaPower, TTestIndPower, TTestPower

from .common import AnalysisError, clean

CONVENTIONS = {
    "ttest": {"d": {"small": 0.2, "medium": 0.5, "large": 0.8}},
    "anova": {"f": {"small": 0.1, "medium": 0.25, "large": 0.4}},
    "regression": {"f2": {"small": 0.02, "medium": 0.15, "large": 0.35}},
    "correlation": {"r": {"small": 0.1, "medium": 0.3, "large": 0.5}},
}


def _check(alpha: float, power: float | None) -> None:
    if not 0 < alpha < 1:
        raise AnalysisError("alpha must be between 0 and 1.")
    if power is not None and not 0 < power < 1:
        raise AnalysisError("power must be between 0 and 1.")


def _missing(**kw: Any) -> str:
    unknown = [k for k, v in kw.items() if v is None]
    if len(unknown) != 1:
        raise AnalysisError(f"Leave exactly one of {', '.join(kw)} empty; it is the quantity to solve for (got {len(unknown)} empty).")
    return unknown[0]


def _curve(fn, ns: list[int]) -> list[dict]:
    return [{"n": n, "power": float(fn(n))} for n in ns]


def ttest(kind: str, n: float | None, power: float | None, effect: float | None, alpha: float, alternative: str) -> dict:
    """kind: 'two-sample' (n per group), 'paired' or 'one-sample' (n pairs/observations)."""
    _check(alpha, power)
    solve = _missing(n=n, power=power, effect=effect)
    alt = {"two-sided": "two-sided", "larger": "larger", "smaller": "smaller"}[alternative]
    model = TTestIndPower() if kind == "two-sample" else TTestPower()
    kw = {"alpha": alpha, "alternative": alt}
    if kind == "two-sample":
        kw["ratio"] = 1.0
    if solve == "n":
        v = model.solve_power(effect_size=effect, power=power, nobs1=None, **kw) if kind == "two-sample" \
            else model.solve_power(effect_size=effect, power=power, nobs=None, **kw)
        n = math.ceil(float(v))
        power = float(model.power(effect_size=effect, **({"nobs1": n} if kind == "two-sample" else {"nobs": n}), **kw))
    elif solve == "power":
        power = float(model.power(effect_size=effect, **({"nobs1": n} if kind == "two-sample" else {"nobs": n}), **kw))
    else:
        effect = float(model.solve_power(effect_size=None, power=power, **({"nobs1": n} if kind == "two-sample" else {"nobs": n}), **kw))
    ref = effect if effect else 0.5
    ns = sorted({max(2, int(x)) for x in np.linspace(max(3, (n or 10) * 0.25), (n or 10) * 2.5, 24)})
    curve = _curve(lambda k: model.power(effect_size=ref, **({"nobs1": k} if kind == "two-sample" else {"nobs": k}), **kw), ns)
    return {"solved": solve, "n": n, "n_total": (2 * n if kind == "two-sample" else n), "n_label": "per group" if kind == "two-sample" else "pairs" if kind == "paired" else "observations",
            "power": power, "effect": effect, "effect_name": "Cohen's d", "alpha": alpha, "alternative": alt, "curve": curve, "curve_effect": ref,
            "conventions": CONVENTIONS["ttest"]}


def anova(k: int, n: float | None, power: float | None, effect: float | None, alpha: float) -> dict:
    """One-way ANOVA with k groups; n is the total sample size."""
    _check(alpha, power)
    if k < 2:
        raise AnalysisError("ANOVA needs at least 2 groups.")
    solve = _missing(n=n, power=power, effect=effect)
    model = FTestAnovaPower()
    if solve == "n":
        total = float(model.solve_power(effect_size=effect, nobs=None, alpha=alpha, power=power, k_groups=k))
        n = math.ceil(total / k) * k  # whole, balanced groups
        power = float(model.power(effect_size=effect, nobs=n, alpha=alpha, k_groups=k))
    elif solve == "power":
        power = float(model.power(effect_size=effect, nobs=n, alpha=alpha, k_groups=k))
    else:
        effect = float(model.solve_power(effect_size=None, nobs=n, alpha=alpha, power=power, k_groups=k))
    ref = effect if effect else 0.25
    ns = sorted({int(round(x / k)) * k for x in np.linspace(max(k + 2, (n or 30) * 0.25), (n or 30) * 2.5, 24)})
    return {"solved": solve, "n": n, "n_per_group": n / k, "n_total": n, "n_label": "in total", "k": k, "power": power, "effect": effect,
            "effect_name": "Cohen's f", "alpha": alpha, "alternative": "two-sided",
            "curve": _curve(lambda t: model.power(effect_size=ref, nobs=t, alpha=alpha, k_groups=k), ns), "curve_effect": ref,
            "conventions": CONVENTIONS["anova"]}


def _f_power(f2: float, n: float, u: int, alpha: float) -> float:
    """Power of the F test for u numerator df (Cohen): lambda = f2 * (u + v + 1), v = n - u - 1."""
    v = n - u - 1
    if v < 1:
        return 0.0
    lam = f2 * (u + v + 1)
    crit = stats.f.ppf(1 - alpha, u, v)
    return float(stats.ncf.sf(crit, u, v, lam))


def regression(n_predictors: int, n: float | None, power: float | None, effect: float | None, alpha: float) -> dict:
    """Overall F test of a linear regression with u predictors; effect is Cohen's f²."""
    _check(alpha, power)
    u = int(n_predictors)
    if u < 1:
        raise AnalysisError("Regression needs at least 1 predictor.")
    solve = _missing(n=n, power=power, effect=effect)
    if solve == "power":
        power = _f_power(effect, n, u, alpha)
    elif solve == "n":
        if effect <= 0:
            raise AnalysisError("The effect size must be positive.")
        lo, hi = u + 3, 200_000
        if _f_power(effect, hi, u, alpha) < power:
            raise AnalysisError("The required sample size exceeds 200,000; the effect is too small to detect.")
        while lo < hi:  # power rises with n, so bisect (about 18 evaluations)
            mid = (lo + hi) // 2
            if _f_power(effect, mid, u, alpha) >= power:
                hi = mid
            else:
                lo = mid + 1
        n = lo
        power = _f_power(effect, n, u, alpha)
    else:
        if _f_power(1e-9, n, u, alpha) >= power:
            raise AnalysisError("Power is already reached with a vanishing effect; check n and power.")
        hi = 1.0
        while _f_power(hi, n, u, alpha) < power and hi < 1e4:
            hi *= 2
        effect = float(brentq(lambda e: _f_power(e, n, u, alpha) - power, 1e-9, hi))
    ref = effect if effect else 0.15
    ns = sorted({max(u + 3, int(x)) for x in np.linspace(max(u + 3, (n or 40) * 0.25), (n or 40) * 2.5, 24)})
    return {"solved": solve, "n": n, "n_total": n, "n_label": "observations", "power": power, "effect": effect, "effect_name": "Cohen's f²",
            "alpha": alpha, "alternative": "two-sided", "predictors": u, "curve": _curve(lambda m: _f_power(ref, m, u, alpha), ns),
            "curve_effect": ref, "conventions": CONVENTIONS["regression"]}


def _corr_power(r: float, n: float, alpha: float, alternative: str) -> float:
    if n < 4:
        return 0.0
    z = math.atanh(r) * math.sqrt(n - 3)
    if alternative == "two-sided":
        c = stats.norm.ppf(1 - alpha / 2)
        return float(stats.norm.sf(c - abs(z)) + stats.norm.cdf(-c - abs(z)))
    # one-sided: keep the sign, so an r in the opposite direction to the alternative has low power
    c = stats.norm.ppf(1 - alpha)
    return float(stats.norm.sf(c - z) if alternative == "larger" else stats.norm.cdf(-c - z))


def correlation(n: float | None, power: float | None, effect: float | None, alpha: float, alternative: str) -> dict:
    """Test that Pearson's r differs from 0 (Fisher z approximation)."""
    _check(alpha, power)
    solve = _missing(n=n, power=power, effect=effect)
    if effect is not None and not 0 < abs(effect) < 1:
        raise AnalysisError("r must be between -1 and 1 (exclusive) and non-zero.")
    if solve == "power":
        power = _corr_power(effect, n, alpha, alternative)
    elif solve == "n":
        if (alternative == "larger" and effect < 0) or (alternative == "smaller" and effect > 0):
            raise AnalysisError(f"A one-sided '{alternative}' test cannot detect an r of {effect}; flip the sign of r or the alternative.")
        c = stats.norm.ppf(1 - (alpha / 2 if alternative == "two-sided" else alpha)) + stats.norm.ppf(power)
        n = max(4, math.ceil((c / math.atanh(abs(effect))) ** 2 + 3))
        while _corr_power(effect, n, alpha, alternative) < power:
            n += 1
        power = _corr_power(effect, n, alpha, alternative)
    else:
        lo, hi = (-(1 - 1e-9), -1e-9) if alternative == "smaller" else (1e-9, 1 - 1e-9)
        effect = float(brentq(lambda r: _corr_power(r, n, alpha, alternative) - power, lo, hi))
    ref = effect if effect else 0.3
    ns = sorted({max(5, int(x)) for x in np.linspace(max(5, (n or 40) * 0.25), (n or 40) * 2.5, 24)})
    return {"solved": solve, "n": n, "n_total": n, "n_label": "pairs", "power": power, "effect": effect, "effect_name": "Pearson r", "alpha": alpha,
            "alternative": alternative, "curve": _curve(lambda m: _corr_power(ref, m, alpha, alternative), ns), "curve_effect": ref,
            "conventions": CONVENTIONS["correlation"]}


def doe_runs(n_factors: int, effect_sd: float, sigma: float | None, alpha: float, power: float, n_centre: int = 0) -> dict:
    """Replication needed to detect a factor effect in a two-level factorial.

    `effect_sd` is the effect to detect in units of the run-to-run SD (delta/sigma). An effect is
    the difference between the mean at the high and low level, so each half of the design holds
    N/2 runs and the contrast behaves like a two-sample t-test with N/2 per side.
    """
    _check(alpha, power)
    if n_factors < 2:
        raise AnalysisError("A factorial design needs at least 2 factors.")
    if effect_sd <= 0:
        raise AnalysisError("The effect to detect, in standard deviations, must be positive.")
    base = 2 ** n_factors
    for reps in range(1, 201):
        runs = base * reps + n_centre
        # pure error: replicate runs of the factorial points plus repeated centre points
        df_err = base * (reps - 1) + max(n_centre - 1, 0)
        if df_err < 1:
            continue
        # SE of an effect in sigma units; centre points sit at coded 0, so only factorial runs count
        se = 2 / math.sqrt(base * reps)
        ncp = effect_sd / se
        crit = stats.t.ppf(1 - alpha / 2, df_err)
        pw = float(stats.nct.sf(crit, df_err, ncp) + stats.nct.cdf(-crit, df_err, ncp))
        if pw >= power:
            return {"design": f"2^{n_factors} full factorial", "replicates": reps, "runs": runs, "error_df": df_err, "power": pw,
                    "effect_sd": effect_sd, "alpha": alpha, "detectable_effect": (sigma * effect_sd if sigma else None),
                    "note": "Pure-error df come from replicating the whole design; centre points add runs without adding effect precision."}
    raise AnalysisError("Even 200 replicates cannot reach the requested power for this effect size.")


def run_power(spec: dict) -> dict:
    t = spec.get("test")
    alpha = float(spec.get("alpha", 0.05))
    alt = spec.get("alternative", "two-sided")
    if alt not in ("two-sided", "larger", "smaller"):
        raise AnalysisError("alternative must be 'two-sided', 'larger' or 'smaller'.")
    n, pw, eff = spec.get("n"), spec.get("power"), spec.get("effect")
    if t in ("two-sample", "paired", "one-sample"):
        out = ttest(t, n, pw, eff, alpha, alt)
    elif t == "anova":
        out = anova(int(spec.get("k", 3)), n, pw, eff, alpha)
    elif t == "regression":
        out = regression(int(spec.get("predictors", 1)), n, pw, eff, alpha)
    elif t == "correlation":
        out = correlation(n, pw, eff, alpha, alt)
    elif t == "doe":
        out = doe_runs(int(spec.get("factors", 3)), float(spec.get("effect", 2.0)), spec.get("sigma"), alpha, float(spec.get("power", 0.8)),
                       int(spec.get("centres", 0)))
    else:
        raise AnalysisError("Unknown test. Use two-sample, paired, one-sample, anova, regression, correlation or doe.")
    out["test"] = t
    return clean(out)
