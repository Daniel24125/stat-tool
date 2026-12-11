"""Analysis of designed experiments.

For each response the engine
  1. codes the factors to -1..+1 and recognises the design type,
  2. picks a model (main effects, + interactions, + quadratic) that the design can estimate,
  3. if there are no residual degrees of freedom (unreplicated factorials) selects active effects
     with Lenth's method, otherwise optionally reduces the model by hierarchical backward elimination,
  4. reports ANOVA, lack of fit, R², adjusted and predicted R², adequate precision, diagnostics,
     and the stationary point of quadratic models,
  5. gives a green / amber / red trust verdict with the reasons and what to do about them.
"""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import optimize, stats
from statsmodels.stats.diagnostic import het_breuschpagan

from .common import AnalysisError, Trail, clean, normal_test, prepare

ALPHA = 0.05
ALPHA_OUT = 0.10
Term = tuple[tuple[int, int], ...]  # ((factor, power), ...)


# ---------------------------------------------------------------- terms

def label(term: Term, names: list[str]) -> str:
    return " × ".join(names[j] + ("²" if p == 2 else "") for j, p in term)


def kind(term: Term) -> str:
    if len(term) == 1:
        return "quadratic" if term[0][1] == 2 else "main"
    return "interaction"


def column(Xc: np.ndarray, term: Term) -> np.ndarray:
    return np.prod([Xc[:, j] ** p for j, p in term], axis=0)


def design_matrix(Xc: np.ndarray, terms: list[Term]) -> np.ndarray:
    return np.column_stack([np.ones(len(Xc))] + [column(Xc, t) for t in terms])


def candidates(k: int, quad_ok: list[bool]) -> tuple[list[Term], list[Term], list[Term]]:
    mains = [((j, 1),) for j in range(k)]
    inter = [((i, 1), (j, 1)) for i, j in itertools.combinations(range(k), 2)]
    quad = [((j, 2),) for j in range(k) if quad_ok[j]]
    return mains, inter, quad


def parents(term: Term) -> list[Term]:
    """Terms that must stay in the model when this one is (strong hierarchy)."""
    if len(term) >= 2:
        return [t for t in itertools.combinations(term, len(term) - 1)]
    if term[0][1] == 2:
        return [((term[0][0], 1),)]
    return []


def closure(keep: set[Term]) -> set[Term]:
    out = set(keep)
    stack = list(keep)
    while stack:
        for par in parents(stack.pop()):
            if par not in out:
                out.add(par)
                stack.append(par)
    return out


def contrast_terms(Xc: np.ndarray) -> list[Term]:
    """A saturated set of two-level contrasts (mains, then 2FI, 3FI, ... as far as the design can separate them).

    Lenth's method needs all of them: the high-order interactions are the ones that stand in for noise.
    """
    n, k = Xc.shape
    core = ~np.all(np.abs(Xc) < 1e-9, axis=1)
    distinct = len(np.unique(np.round(Xc[core], 6), axis=0))
    max_order = k if distinct <= 64 else 2  # big designs have plenty of error df without them
    X = np.ones((n, 1))
    out: list[Term] = []
    for size in range(1, max_order + 1):
        for combo in itertools.combinations(range(k), size):
            if X.shape[1] >= distinct:
                return out
            t = tuple((j, 1) for j in combo)
            trial = np.column_stack([X, column(Xc, t)])
            if np.linalg.matrix_rank(trial) > X.shape[1]:
                out.append(t)
                X = trial
    return out


# ---------------------------------------------------------------- coding

def code_factors(data: pd.DataFrame, factors: list[str], override: dict[str, list[float]] | None) -> tuple[np.ndarray, list[dict[str, Any]]]:
    cols, info = [], []
    arr = data[factors].to_numpy(float)
    for j, f in enumerate(factors):
        v = data[f].to_numpy(float)
        lv = np.unique(np.round(v, 8))
        if len(lv) < 2:
            raise AnalysisError(f"Factor '{f}' has only one level in the data; it cannot be analysed.")
        if override and f in override:
            lo, hi = float(override[f][0]), float(override[f][1])
        elif len(lv) >= 5:
            lo, hi = lv[1], lv[-2]  # the inner levels are the factorial points of a central composite design
        else:
            lo, hi = lv[0], lv[-1]
        c, h = (lo + hi) / 2, (hi - lo) / 2
        if h == 0:
            raise AnalysisError(f"Factor '{f}': low and high levels are equal.")
        cols.append((v - c) / h)
        info.append({"name": f, "low": lo, "high": hi, "center": c, "half_range": h, "levels": lv.tolist(), "n_levels": int(len(lv))})
    Xc = np.column_stack(cols)
    # levels among the non-centre runs decide whether curvature is estimable (centre points alone cannot give it)
    core = ~np.all(np.abs(Xc) < 1e-9, axis=1)
    for j, i in enumerate(info):
        i["n_levels_core"] = int(len(np.unique(np.round(Xc[core, j], 6)))) if core.any() else i["n_levels"]
    return Xc, info


def recognise(Xc: np.ndarray, info: list[dict[str, Any]]) -> dict[str, Any]:
    n, k = Xc.shape
    centre = np.all(np.abs(Xc) < 1e-9, axis=1)
    n_c = int(centre.sum())
    core_levels = [i["n_levels_core"] for i in info]
    _, counts = np.unique(np.round(Xc, 6), axis=0, return_counts=True)
    out: dict[str, Any] = {"n_runs": n, "n_factors": k, "levels": core_levels, "centre_points": n_c, "pure_error_df": int((counts - 1).sum())}
    if max(core_levels) <= 2:
        distinct = len(np.unique(np.round(Xc[~centre], 6), axis=0))
        if distinct == 2 ** k:
            out["type"] = "full factorial" + (" (replicated)" if (n - n_c) > distinct else "")
        elif distinct & (distinct - 1) == 0:
            out["type"] = "fractional factorial"
        elif distinct % 4 == 0:
            out["type"] = "Plackett-Burman or similar"
        else:
            out["type"] = "two-level (irregular)"
    elif (np.abs(Xc) > 1 + 1e-6).any():
        out["type"] = "central composite"
    elif np.all(np.abs(np.abs(Xc) - 1) < 1e-6, axis=1).any():
        out["type"] = "face-centred central composite or 3-level factorial"
    else:
        out["type"] = "Box-Behnken or similar"
    return out


# ---------------------------------------------------------------- fitting

def fit(X: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    n, p = X.shape
    XtXi = np.linalg.pinv(X.T @ X)
    beta = XtXi @ X.T @ y
    fitted = X @ beta
    resid = y - fitted
    sse = float(resid @ resid)
    dfe = n - int(np.linalg.matrix_rank(X))
    h = np.einsum("ij,jk,ik->i", X, XtXi, X)
    return {"beta": beta, "XtXi": XtXi, "fitted": fitted, "resid": resid, "sse": sse, "dfe": dfe, "h": h, "p": p, "n": n}


def vifs(X: np.ndarray) -> list[float | None]:
    Z = X[:, 1:]
    if Z.shape[1] < 2:
        return [1.0] * Z.shape[1]
    sd = Z.std(axis=0)
    if (sd < 1e-12).any():
        return [None] * Z.shape[1]
    try:
        return [float(v) for v in np.diag(np.linalg.inv(np.corrcoef(Z, rowvar=False)))]
    except np.linalg.LinAlgError:
        return [None] * Z.shape[1]


def lenth(effects: np.ndarray) -> dict[str, Any]:
    """Lenth's pseudo standard error for unreplicated two-level designs."""
    a = np.abs(effects)
    m = len(a)
    s0 = 1.5 * np.median(a)
    trimmed = a[a < 2.5 * s0] if s0 > 0 else a
    pse = 1.5 * np.median(trimmed) if len(trimmed) else s0
    df = m / 3
    me = float(stats.t.ppf(0.975, df) * pse)
    gamma = (1 + 0.95 ** (1 / m)) / 2
    sme = float(stats.t.ppf(gamma, df) * pse)
    return {"pse": float(pse), "df": float(df), "me": me, "sme": sme}


def boxcox_profile(X: np.ndarray, y: np.ndarray) -> dict[str, Any] | None:
    if (y <= 0).any() or len(y) - X.shape[1] < 3:
        return None
    n = len(y)
    g = np.exp(np.log(y).mean())
    grid = np.round(np.arange(-3, 3.001, 0.05), 2)
    ll = []
    for lam in grid:
        z = g * np.log(y) if abs(lam) < 1e-9 else (y ** lam - 1) / (lam * g ** (lam - 1))
        f = fit(X, z)
        ll.append(-(n / 2) * math.log(max(f["sse"], 1e-300) / n))
    ll = np.array(ll)
    best = int(ll.argmax())
    inside = grid[ll >= ll[best] - 0.5 * stats.chi2.ppf(0.95, 1)]
    lo, hi = float(inside.min()), float(inside.max())
    ratio = float(y.max() / y.min())
    common = [-2, -1, -0.5, 0, 0.5, 1, 2]
    rec = next((c for c in common if lo <= c <= hi and c != 1), None)
    return {"lambda": float(grid[best]), "ci": [lo, hi], "ratio": ratio, "suggest": bool(not (lo <= 1 <= hi) and ratio >= 3), "recommended": rec if not (lo <= 1 <= hi) else 1,
            "grid": grid.tolist(), "loglik": ll.tolist()}


# ---------------------------------------------------------------- one response

def analyse_response(name: str, y: np.ndarray, Xc: np.ndarray, factor_names: list[str], info: list[dict[str, Any]], rows: list[int],
                     model: str, reduce: bool | None, design: dict[str, Any]) -> dict[str, Any]:
    n, k = Xc.shape
    quad_ok = [i["n_levels_core"] >= 3 for i in info]
    mains, inter, quad = candidates(k, quad_ok)
    order = {"linear": mains, "interaction": mains + inter, "quadratic": mains + inter + quad, "auto": mains + inter + quad}[model]
    warnings: list[str] = []
    if model == "quadratic" and not all(quad_ok):
        warnings.append("Some factors have only two levels, so their squared terms cannot be estimated and were left out.")

    # greedy, rank-aware term selection: aliased terms (equal columns) are not added twice
    terms: list[Term] = []
    X = np.ones((n, 1))
    for t in order:
        trial = np.column_stack([X, column(Xc, t)])
        if trial.shape[1] <= n and np.linalg.matrix_rank(trial) > X.shape[1]:
            terms.append(t)
            X = trial
    full_terms = list(terms)
    all_cands = mains + inter + quad

    f_full = fit(X, y)
    two_level = max(i["n_levels_core"] for i in info) <= 2
    notes: list[str] = []
    lenth_info = None
    half_normal = None

    # contrasts for Lenth's method and the half-normal plot (two-level designs only)
    sat: list[Term] = []
    if two_level:
        sat = contrast_terms(Xc)
    if two_level and len(sat) >= 4:
        fs = fit(design_matrix(Xc, sat), y)
        eff = 2 * fs["beta"][1:]
        lenth_info = lenth(eff)
        labels = [label(t, factor_names) for t in sat]
        lenth_info["effects"] = [{"term": l, "effect": float(e), "t_pse": float(e / lenth_info["pse"]) if lenth_info["pse"] > 0 else None,
                                  "active": bool(abs(e) > lenth_info["me"]), "strongly_active": bool(abs(e) > lenth_info["sme"])} for l, e in zip(labels, eff)]
        srt = np.argsort(np.abs(eff))
        m = len(eff)
        q = stats.norm.ppf(0.5 + 0.5 * (np.arange(1, m + 1) - 0.5) / m)
        half_normal = {"labels": [labels[i] for i in srt], "abs_effect": [float(abs(eff[i])) for i in srt], "quantile": q.tolist(),
                       "active": [bool(abs(eff[i]) > lenth_info["me"]) for i in srt]}

    use_lenth = lenth_info is not None and f_full["dfe"] < 5
    if use_lenth:
        active = {t for t, e in zip(sat, lenth_info["effects"]) if e["active"]}
        keep = closure(active)
        sel: list[Term] = []
        Xs = np.ones((n, 1))
        for t in sorted(keep, key=lambda t: (len(t), sat.index(t) if t in sat else 999)):
            trial = np.column_stack([Xs, column(Xc, t)])
            if trial.shape[1] <= n - 1 and np.linalg.matrix_rank(trial) > Xs.shape[1]:
                sel.append(t)
                Xs = trial
        if not sel:
            sel = [t for t in terms if kind(t) == "main"]
            notes.append("No effect stands out from noise (Lenth's method), so a main-effects model is reported for reference.")
        else:
            notes.append(f"Only {f_full['dfe']} residual degrees of freedom for the full model, so active effects were chosen with Lenth's method "
                         f"(pseudo standard error {lenth_info['pse']:.4g}, margin of error {lenth_info['me']:.4g}) and the model refitted on them.")
        terms = sel
        # Lenth's margin of error is liberal (about one false positive per 20 noise contrasts), so confirm
        # the candidates with a regression on the reduced model, where the error estimate has more degrees of freedom
        Xr = design_matrix(Xc, terms)
        if n - np.linalg.matrix_rank(Xr) >= 3:
            confirmed = backward(Xc, y, terms)
            if len(confirmed) < len(terms):
                notes.append(f"{len(terms) - len(confirmed)} candidate term(s) were dropped because they were not significant in the refitted model (p > {ALPHA_OUT}).")
            terms = confirmed
    elif reduce if reduce is not None else two_level:
        terms = backward(Xc, y, terms)
        if len(terms) < len(full_terms):
            notes.append(f"Backward elimination (p > {ALPHA_OUT}, keeping parent terms) removed {len(full_terms) - len(terms)} term(s).")

    X = design_matrix(Xc, terms)
    f = fit(X, y)
    p = X.shape[1]
    dfe, sse = f["dfe"], f["sse"]
    sst = float(((y - y.mean()) ** 2).sum())
    ssr = sst - sse
    mse = sse / dfe if dfe > 0 else None
    sigma = math.sqrt(mse) if mse else None
    r2 = 1 - sse / sst if sst > 0 else None
    adj = 1 - (sse / dfe) / (sst / (n - 1)) if dfe > 0 and sst > 0 else None
    h = f["h"]
    press = None
    pred_r2 = None
    loo = None
    if dfe > 0 and (1 - h > 1e-8).all():
        loo_res = f["resid"] / (1 - h)
        press = float((loo_res ** 2).sum())
        pred_r2 = 1 - press / sst if sst > 0 else None
        loo = (y - loo_res).tolist()

    # coefficient table
    se = np.sqrt(np.diag(f["XtXi"]) * mse) if mse else np.full(p, np.nan)
    tval = f["beta"] / se if mse else np.full(p, np.nan)
    pval = 2 * stats.t.sf(np.abs(tval), dfe) if dfe > 0 else np.full(p, np.nan)
    tcrit = stats.t.ppf(0.975, dfe) if dfe > 0 else np.nan
    vif = vifs(X)
    rows_out = []
    for idx, t in enumerate([None] + terms):
        is_int = t is None
        lab = "Intercept" if is_int else label(t, factor_names)
        b, s_ = float(f["beta"][idx]), float(se[idx])
        first_order = (not is_int) and kind(t) != "quadratic"
        alias = []
        if not is_int:
            col = column(Xc, t)
            for c in all_cands:
                if c != t and c not in terms:
                    cc = column(Xc, c)
                    d = np.linalg.norm(col) * np.linalg.norm(cc)
                    if d > 0 and abs(col @ cc) / d > 0.9999:
                        alias.append(label(c, factor_names))
        rows_out.append({"term": lab, "kind": "intercept" if is_int else kind(t), "factors": [] if is_int else [list(x) for x in t],
                         "coef": b, "se": s_, "t": float(tval[idx]), "p": float(pval[idx]),
                         "ci_low": float(b - tcrit * s_) if dfe > 0 else None, "ci_high": float(b + tcrit * s_) if dfe > 0 else None,
                         "effect": 2 * b if first_order else None, "effect_se": 2 * s_ if first_order else None,
                         "vif": None if is_int else vif[idx - 1], "aliased_with": alias,
                         "significant": bool((not is_int) and dfe > 0 and pval[idx] < ALPHA)})

    # ANOVA
    cinv = np.diag(f["XtXi"])
    anova = []
    if dfe > 0:
        fm = (ssr / (p - 1)) / mse if p > 1 else None
        anova.append({"source": "Model", "ss": ssr, "df": p - 1, "ms": ssr / (p - 1) if p > 1 else None, "f": fm, "p": float(stats.f.sf(fm, p - 1, dfe)) if fm is not None else None})
        for idx, t in enumerate(terms, start=1):
            ss = f["beta"][idx] ** 2 / cinv[idx]
            fv = ss / mse
            anova.append({"source": label(t, factor_names), "ss": float(ss), "df": 1, "ms": float(ss), "f": float(fv), "p": float(stats.f.sf(fv, 1, dfe)), "indent": True})
    anova.append({"source": "Residual", "ss": sse, "df": dfe, "ms": mse, "f": None, "p": None})

    # lack of fit and pure error from identical runs
    keys = [tuple(np.round(r, 6)) for r in Xc]
    groups: dict[tuple, list[int]] = {}
    for i, kk in enumerate(keys):
        groups.setdefault(kk, []).append(i)
    sspe = float(sum(((y[ix] - y[ix].mean()) ** 2).sum() for ix in groups.values() if len(ix) > 1))
    dfpe = int(sum(len(ix) - 1 for ix in groups.values()))
    lof: dict[str, Any] = {"testable": False}
    if dfpe >= 1 and dfe > dfpe:
        sslof, dflof = max(sse - sspe, 0.0), dfe - dfpe
        mspe = sspe / dfpe
        fl = (sslof / dflof) / mspe if mspe > 0 else None
        lof = {"testable": fl is not None, "ss": sslof, "df": dflof, "f": fl, "p": float(stats.f.sf(fl, dflof, dfpe)) if fl is not None else None}
        anova.append({"source": "Lack of fit", "ss": sslof, "df": dflof, "ms": sslof / dflof, "f": fl, "p": lof["p"], "indent": True})
    if dfpe >= 1:
        anova.append({"source": "Pure error", "ss": sspe, "df": dfpe, "ms": sspe / dfpe, "f": None, "p": None, "indent": True})
    anova.append({"source": "Corrected total", "ss": sst, "df": n - 1, "ms": None, "f": None, "p": None})

    # curvature (two-level design with centre points)
    curvature = None
    centre = np.all(np.abs(Xc) < 1e-9, axis=1)
    if two_level and centre.any() and (~centre).any():
        nf, nc = int((~centre).sum()), int(centre.sum())
        diff = y[~centre].mean() - y[centre].mean()
        ss_c = nf * nc / (nf + nc) * diff ** 2
        pc = None
        fv = None
        if nc >= 2:
            mspe_c = y[centre].var(ddof=1)
            if mspe_c > 0:
                fv = ss_c / mspe_c
                pc = float(stats.f.sf(fv, 1, nc - 1))
        curvature = {"difference": float(diff), "ss": float(ss_c), "f": fv, "p": pc, "centre_runs": nc, "mean_centre": float(y[centre].mean()), "mean_factorial": float(y[~centre].mean())}

    # diagnostics
    diag: dict[str, Any] = {}
    resid = f["resid"]
    if dfe > 1 and mse:
        stud = resid / (sigma * np.sqrt(np.clip(1 - h, 1e-12, None)))
        ext = stud * np.sqrt(np.clip((dfe - 1) / (dfe - stud ** 2), 0, None)) if dfe > 1 else stud
        cooks = stud ** 2 * h / (p * np.clip(1 - h, 1e-12, None))
        cut = float(stats.t.ppf(1 - ALPHA / (2 * n), dfe - 1)) if dfe > 1 else None
        diag["residuals"] = {"fitted": f["fitted"].tolist(), "resid": resid.tolist(), "studentized": ext.tolist(), "leverage": h.tolist(), "cooks": cooks.tolist(), "rows": rows}
        s_sorted = np.sort(stud)
        diag["qq"] = {"theoretical": stats.norm.ppf((np.arange(1, n + 1) - 0.5) / n).tolist(), "sample": s_sorted.tolist()}
        diag["normality"] = normal_test(stud) if n >= 3 else None
        diag["outliers"] = [{"row": rows[i], "studentized": float(ext[i]), "cooks": float(cooks[i])} for i in range(n) if cut and abs(ext[i]) > cut]
        diag["max_cooks"] = float(cooks.max())
        # leverage is high by construction at axial and corner points, so influence only counts when the run is also unusual
        diag["influential"] = [{"row": rows[i], "cooks": float(cooks[i]), "studentized": float(ext[i])} for i in range(n) if cooks[i] > 0.5 and abs(ext[i]) > 2.5]
        diag["high_leverage"] = [rows[i] for i in range(n) if h[i] > max(2 * p / n, 0.9) and h[i] < 1 - 1e-8][:10]
        diag["bp_p"] = None
        if dfe >= 5 and n >= 8 and p >= 2:
            try:
                diag["bp_p"] = float(het_breuschpagan(resid, X)[1])
            except Exception:
                pass
    diag["boxcox"] = boxcox_profile(X, y) if dfe >= 3 else None

    # precision
    ap = None
    if mse:
        signal = float(f["fitted"].max() - f["fitted"].min())
        noise = math.sqrt(p * mse / n)
        ap = signal / noise if noise > 0 else None

    stationary = stationary_point(terms, f["beta"], k, info, Xc) if sum(1 for t in terms if kind(t) == "quadratic") == k else None
    region = region_of(Xc)

    result = {
        "response": name, "n": n, "n_terms": p, "equation": equation(terms, f["beta"], factor_names), "terms": rows_out, "anova": anova,
        "fit": {"r2": r2, "adj_r2": adj, "pred_r2": pred_r2, "press": press, "rmse": sigma, "mean": float(y.mean()), "cv_pct": 100 * sigma / abs(y.mean()) if sigma and y.mean() else None,
                "adequate_precision": ap, "df_resid": dfe, "pure_error_df": dfpe, "model_p": anova[0]["p"] if dfe > 0 and anova[0]["source"] == "Model" else None},
        "lack_of_fit": lof, "curvature": curvature, "lenth": lenth_info, "half_normal": half_normal, "used_lenth": use_lenth,
        "diagnostics": diag, "observed_vs_predicted": {"observed": y.tolist(), "predicted": f["fitted"].tolist(), "loo": loo, "rows": rows},
        "stationary": stationary, "notes": notes, "warnings": warnings, "y_range": [float(y.min()), float(y.max())],
        "model_for_optimisation": {"terms": [[list(x) for x in t] for t in terms], "coef": f["beta"].tolist(),
                                   "xtx_inv": f["XtXi"].tolist(), "sigma": sigma, "df_resid": dfe, "y_range": [float(y.min()), float(y.max())]},
        "region": region,
    }
    result["verdict"], result["advice"] = verdict(result, design)
    return result


def backward(Xc: np.ndarray, y: np.ndarray, terms: list[Term]) -> list[Term]:
    terms = list(terms)
    while len(terms) > 1:
        X = design_matrix(Xc, terms)
        f = fit(X, y)
        if f["dfe"] < 1:
            break
        mse = f["sse"] / f["dfe"]
        se = np.sqrt(np.diag(f["XtXi"]) * mse)
        pv = 2 * stats.t.sf(np.abs(f["beta"] / se), f["dfe"])[1:]
        protected = {par for t in terms for par in parents(t)}
        removable = [(pv[i], t) for i, t in enumerate(terms) if t not in protected]
        if not removable:
            break
        worst_p, worst = max(removable, key=lambda x: x[0])
        if worst_p <= ALPHA_OUT:
            break
        terms.remove(worst)
    return terms


def equation(terms: list[Term], beta: np.ndarray, names: list[str]) -> str:
    out = f"{beta[0]:.4g}"
    for b, t in zip(beta[1:], terms):
        out += f" {'+' if b >= 0 else '−'} {abs(b):.4g}·{label(t, names).replace(' × ', '·')}"
    return out


def region_of(Xc: np.ndarray) -> dict[str, Any]:
    return {"lower": Xc.min(axis=0).tolist(), "upper": Xc.max(axis=0).tolist(), "radius": float(np.linalg.norm(Xc, axis=1).max())}


def stationary_point(terms: list[Term], beta: np.ndarray, k: int, info: list[dict[str, Any]], Xc: np.ndarray) -> dict[str, Any] | None:
    b = np.zeros(k)
    B = np.zeros((k, k))
    for c, t in zip(beta[1:], terms):
        if kind(t) == "main":
            b[t[0][0]] = c
        elif kind(t) == "quadratic":
            B[t[0][0], t[0][0]] = c
        else:
            i, j = t[0][0], t[1][0]
            B[i, j] = B[j, i] = c / 2
    eig = np.linalg.eigvalsh(B)
    scale = max(np.abs(eig).max(), 1e-12)
    if np.linalg.cond(B) > 1e10:
        return {"exists": False, "nature": "ridge", "eigenvalues": eig.tolist(), "note": "The surface has a flat ridge: no single stationary point."}
    xs = -0.5 * np.linalg.solve(B, b)
    ys = float(beta[0] + 0.5 * b @ xs)
    if (eig < -1e-9 * scale).all():
        nature = "maximum"
    elif (eig > 1e-9 * scale).all():
        nature = "minimum"
    else:
        nature = "saddle"
    if np.abs(eig).min() < 0.05 * scale and nature != "saddle":
        nature += " (near a ridge)"
    reg = region_of(Xc)
    inside = bool(np.all(xs >= np.array(reg["lower"]) - 1e-9) and np.all(xs <= np.array(reg["upper"]) + 1e-9) and np.linalg.norm(xs) <= reg["radius"] + 1e-9)
    return {"exists": True, "coded": xs.tolist(), "actual": [i["center"] + i["half_range"] * x for i, x in zip(info, xs)], "predicted": ys, "eigenvalues": eig.tolist(),
            "nature": nature, "inside_region": inside, "distance": float(np.linalg.norm(xs))}


# ---------------------------------------------------------------- verdict

def _c(check: str, value: Any, level: str, note: str) -> dict[str, Any]:
    return {"check": check, "value": value, "ok": level == "ok", "warn": level == "warn", "note": note}


def verdict(r: dict[str, Any], design: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    fit_ = r["fit"]
    checks: list[dict[str, Any]] = []
    advice: list[str] = []
    dfe = fit_["df_resid"]

    # enough data to judge the model at all
    if dfe < 1:
        checks.append(_c("Residual degrees of freedom", dfe, "fail", "None left: the model has as many terms as runs, so it cannot be tested."))
        advice.append("Add runs (centre points or replicates) or use fewer model terms.")
    else:
        lvl = "ok" if dfe >= 5 else "warn" if dfe >= 3 else "fail"
        checks.append(_c("Residual degrees of freedom", dfe, lvl, "5 or more give reliable p-values; fewer than 3 make them unreliable."))
        if lvl != "ok":
            advice.append("Add replicate or centre-point runs to gain error degrees of freedom.")

    if dfe >= 1:
        mp = fit_["model_p"]
        if mp is not None:
            lvl = "ok" if mp < 0.05 else "warn" if mp < 0.10 else "fail"
            checks.append(_c("Model significance (F-test p)", mp, lvl, "p < 0.05: the factors explain more than noise."))
            if lvl == "fail":
                advice.append("The model does not explain the response better than noise: the factors may not matter, or the noise is too large to see them.")
        lof = r["lack_of_fit"]
        if lof.get("testable"):
            lp = lof["p"]
            lvl = "ok" if lp >= 0.10 else "warn" if lp >= 0.05 else "fail"
            checks.append(_c("Lack of fit (p)", lp, lvl, "Significant lack of fit means the model shape is wrong, not just noisy."))
            if lvl == "fail":
                advice.append("Significant lack of fit: add terms (interactions or curvature), augment the design, or try a transformation.")
        else:
            checks.append(_c("Lack of fit (p)", None, "warn", "Cannot be tested: there are no replicate runs (add centre points or replicates)."))
            advice.append("Add 3-5 centre points or replicates so lack of fit can be tested.")

        if fit_["r2"] is not None and fit_["adj_r2"] is not None:
            lvl = "ok" if fit_["adj_r2"] >= 0.7 else "warn" if fit_["adj_r2"] >= 0.5 else "fail"
            checks.append(_c("Adjusted R²", fit_["adj_r2"], lvl, "Share of variation explained, corrected for the number of terms."))
        if fit_["pred_r2"] is not None:
            gap = fit_["adj_r2"] - fit_["pred_r2"]
            lvl = "fail" if fit_["pred_r2"] < 0 or gap > 0.3 else "warn" if gap > 0.2 else "ok"
            checks.append(_c("Predicted R² (gap to adjusted R²)", fit_["pred_r2"], lvl, f"Gap {gap:.2f}. A gap above 0.2 means the model fits these runs better than it would predict new ones (overfitting, or an outlier)."))
            if lvl != "ok":
                advice.append("Predicted R² is far below adjusted R²: simplify the model or check for an influential run.")
        if fit_["adequate_precision"] is not None:
            ap = fit_["adequate_precision"]
            lvl = "ok" if ap >= 4 else "warn" if ap >= 3 else "fail"
            checks.append(_c("Adequate precision (signal-to-noise)", ap, lvl, "Above 4 means the model signal is large enough to navigate the design space."))
            if lvl == "fail":
                advice.append("Signal is weak compared with noise: widen the factor ranges or reduce experimental variation.")

        d = r["diagnostics"]
        nm = d.get("normality")
        if nm and nm.get("p") is not None:
            lvl = "ok" if nm["p"] >= 0.05 else "warn" if nm["p"] >= 0.01 else "fail"
            checks.append(_c("Residual normality (Shapiro-Wilk p)", nm["p"], lvl, "Non-normal residuals make p-values and intervals approximate."))
        if d.get("bp_p") is not None:
            lvl = "ok" if d["bp_p"] >= 0.05 else "warn"
            checks.append(_c("Constant variance (Breusch-Pagan p)", d["bp_p"], lvl, "Residual spread should not change with the fitted value."))
        if "max_cooks" in d:
            nout = len(d.get("outliers", []))
            infl = d.get("influential", [])
            outlier_rows = {o["row"] for o in d.get("outliers", [])}
            lvl = "fail" if any(i["cooks"] > 1 and i["row"] in outlier_rows for i in infl) else "warn" if nout or infl else "ok"
            if nout:
                note = f"{nout} run(s) have extreme studentized residuals (outliers at the 5% familywise level). Check them for recording or set-up errors."
            elif infl:
                note = "A run with an unusually large residual also has high leverage, so it pulls the fit towards itself."
            else:
                note = "No run has both a large residual and high leverage."
            checks.append(_c("Outliers and influential runs", d["max_cooks"], lvl, note))
            if lvl != "ok":
                advice.append("Check the flagged runs (data entry, set-up errors) before trusting the model; repeat them if possible.")
        bc = d.get("boxcox")
        if bc and bc["suggest"]:
            checks.append(_c("Transformation (Box-Cox)", bc["lambda"], "warn", f"The 95% interval for λ ({bc['ci'][0]:.2f} to {bc['ci'][1]:.2f}) excludes 1, so a {'log' if bc['recommended'] == 0 else 'power'} transformation may stabilise the variance."))
            advice.append(f"Try a Box-Cox transformation (λ ≈ {bc['recommended'] if bc['recommended'] is not None else round(bc['lambda'], 1)}) and compare the diagnostics.")
        vv = [t["vif"] for t in r["terms"] if t["vif"] is not None]
        if vv:
            mv = max(vv)
            lvl = "ok" if mv <= 5 else "warn" if mv <= 10 else "fail"
            checks.append(_c("Term correlation (largest VIF)", mv, lvl, "Above 10 the estimates of correlated terms cannot be separated."))
            if lvl != "ok":
                advice.append("Some terms are strongly correlated in this design: their individual coefficients are unreliable. Augment the design or drop one of the terms.")
        cv = r["curvature"]
        if cv and cv["p"] is not None:
            lvl = "ok" if cv["p"] >= 0.05 else "fail"
            checks.append(_c("Curvature (centre points vs factorial runs, p)", cv["p"], lvl, "Significant curvature means a straight-line (linear) model misses the true shape."))
            if lvl == "fail":
                advice.append("Curvature is significant: add axial points (central composite) to fit a quadratic model before looking for an optimum.")
        elif cv:
            checks.append(_c("Curvature (centre points vs factorial runs, p)", None, "warn", "Only one centre run, so curvature cannot be tested."))
        al = [t for t in r["terms"] if t["aliased_with"] and t["kind"] != "intercept"]
        if al:
            checks.append(_c("Aliased terms", len(al), "warn", "Some terms are confounded with others (listed in the coefficient table); the reported effect is the sum of the aliased effects."))
            advice.append("Aliased effects can be separated by running a fold-over (the mirror image of the design).")
        st = r["stationary"]
        if st and st.get("exists"):
            if not st["inside_region"]:
                checks.append(_c("Optimum inside the tested region", st["distance"], "warn", "The stationary point lies outside the region you tested, so it is an extrapolation."))
                advice.append("The predicted optimum is outside the tested region: run a follow-up design centred on the direction of improvement before trusting it.")
            if "saddle" in st["nature"]:
                checks.append(_c("Shape of the surface", None, "warn", "Saddle point: there is no single best setting, only a direction of improvement or a trade-off."))

    fails = [c for c in checks if not c["ok"] and not c["warn"]]
    warns = [c for c in checks if c["warn"]]
    level = "red" if fails else "amber" if warns else "green"
    text = {"green": "The model passes its diagnostic checks: use it, then confirm the optimum with 3 extra runs.",
            "amber": "Usable with caution. See the checks marked amber and the advice below, and confirm any prediction with extra runs.",
            "red": "Do not rely on this model for decisions. At least one critical check failed; see the advice below."}[level]
    advice.append("Whatever the verdict, confirm the predicted best setting with 3 extra runs and compare them with the prediction interval.") if level != "red" else None
    return {"level": level, "text": text, "checks": checks}, advice


# ---------------------------------------------------------------- main entry

def analyze_doe(df: pd.DataFrame, responses: list[str], factors: list[str], model: str = "auto", reduce: bool | None = None,
                levels: dict[str, list[float]] | None = None, exclude_rows: list[int] | None = None) -> dict[str, Any]:
    if not responses:
        raise AnalysisError("Choose at least one response.")
    if len(factors) < 2:
        raise AnalysisError("Choose at least two factors.")
    if len(factors) > 30:
        raise AnalysisError("At most 30 factors can be analysed together.")
    if set(responses) & set(factors):
        raise AnalysisError("A column cannot be both a response and a factor.")
    if model not in ("auto", "linear", "interaction", "quadratic"):
        raise AnalysisError("Model must be auto, linear, interaction or quadratic.")
    data, info = prepare(df, responses + factors, [], exclude_rows)
    n = len(data)
    if n < len(factors) + 2:
        raise AnalysisError(f"Only {n} complete rows for {len(factors)} factors; a designed experiment needs more runs than factors.")
    Xc, finfo = code_factors(data, factors, levels)
    rec = recognise(Xc, finfo)
    rows = [int(i) for i in data.index]
    trail = Trail()
    warnings: list[str] = []

    trail.add("Design recognised", f"{rec['type']}: {n} runs, {len(factors)} factors, {rec['centre_points']} centre point(s)", "Factors are coded to −1 / +1 so effects are comparable.")
    two_level = max(i["n_levels_core"] for i in finfo) <= 2
    used = model
    if model == "auto":
        used = "interaction" if two_level else "quadratic"
        trail.add("Model", f"{used} (chosen automatically)", "Two-level designs can estimate main effects and interactions; designs with 3+ levels per factor can also estimate curvature." if two_level else
                  "Three or more levels per factor allow curvature, so a full quadratic model is fitted.")
    else:
        trail.add("Model", used, "Chosen by the user.")
    if used == "quadratic" and two_level:
        warnings.append("Quadratic model requested but every factor has only two levels: curvature cannot be estimated. Add axial points or use a three-level design.")
        used = "interaction"

    results: dict[str, Any] = {}
    for resp in responses:
        y = data[resp].to_numpy(float)
        if np.ptp(y) == 0:
            warnings.append(f"Response '{resp}' is constant; it was skipped.")
            continue
        results[resp] = analyse_response(resp, y, Xc, factors, finfo, rows, used, reduce, rec)
    if not results:
        raise AnalysisError("All responses are constant.")

    order = {"green": 0, "amber": 1, "red": 2}
    worst = max((m["verdict"]["level"] for m in results.values()), key=lambda l: order[l])
    first = next(iter(results.values()))
    summ = []
    for resp, m in results.items():
        sig = [t["term"] for t in m["terms"] if t["significant"] and t["kind"] != "intercept"]
        if m["used_lenth"] and m["lenth"]:
            sig = [e["term"] for e in m["lenth"]["effects"] if e["active"]]
        summ.append(f"{resp}: {'significant ' + ', '.join(sig[:6]) if sig else 'no significant terms'} (R² {m['fit']['r2']:.2f}"
                    f"{', predicted R² ' + format(m['fit']['pred_r2'], '.2f') if m['fit']['pred_r2'] is not None else ''}; trust: {m['verdict']['level']})")
    return clean({
        "type": "doe", "responses": list(results.keys()), "factors": finfo, "factor_names": factors, "data_info": info, "design": {**rec, "coded": Xc, "rows": rows},
        "model_requested": model, "model_used": used, "models": results, "overall": worst, "trail": trail.steps, "warnings": warnings + [w for m in results.values() for w in m["warnings"]],
        "summary": "; ".join(summ) + ".", "region": first["region"],
    })


# ---------------------------------------------------------------- optimisation (desirability)

def _predict(m: dict[str, Any], x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean and standard error of the mean for coded points x (rows)."""
    terms = [tuple(tuple(f) for f in t) for t in m["terms"]]
    X = design_matrix(x, terms)
    beta = np.array(m["coef"])
    mean = X @ beta
    if m.get("sigma"):
        se = m["sigma"] * np.sqrt(np.einsum("ij,jk,ik->i", X, np.array(m["xtx_inv"]), X))
    else:
        se = np.full(len(x), np.nan)
    return mean, se


def _desirability(y: np.ndarray, goal: dict[str, Any], y_range: list[float]) -> np.ndarray:
    lo = goal.get("low", y_range[0])
    hi = goal.get("high", y_range[1])
    w = float(goal.get("weight", 1.0))
    g = goal["goal"]
    if hi <= lo:
        raise AnalysisError(f"Goal for '{goal['response']}': the upper limit must be above the lower limit.")
    if g == "maximize":
        d = np.clip((y - lo) / (hi - lo), 0, 1)
    elif g == "minimize":
        d = np.clip((hi - y) / (hi - lo), 0, 1)
    elif g == "target":
        t = goal.get("target", (lo + hi) / 2)
        if not lo < t < hi:
            raise AnalysisError(f"Goal for '{goal['response']}': the target must lie between the limits.")
        d = np.where(y <= t, np.clip((y - lo) / (t - lo), 0, 1), np.clip((hi - y) / (hi - t), 0, 1))
    else:
        return np.ones_like(y)
    return d ** w


def optimise(models: dict[str, dict[str, Any]], goals: list[dict[str, Any]], factors: list[dict[str, Any]], region: dict[str, Any], n_solutions: int = 3) -> dict[str, Any]:
    active = [g for g in goals if g.get("goal") in ("maximize", "minimize", "target")]
    if not active:
        raise AnalysisError("Set a goal (maximize, minimize or target) for at least one response.")
    for g in active:
        if g["response"] not in models:
            raise AnalysisError(f"Unknown response '{g['response']}'.")
    k = len(factors)
    lower, upper, radius = np.array(region["lower"]), np.array(region["upper"]), float(region["radius"])
    imp = np.array([float(g.get("importance", 1.0)) for g in active])

    def project(x: np.ndarray) -> np.ndarray:
        x = np.clip(x, lower, upper)
        nrm = np.linalg.norm(x, axis=-1, keepdims=True)
        x = np.where(nrm > radius, x * radius / np.maximum(nrm, 1e-12), x)
        return np.clip(x, lower, upper)

    def overall(x: np.ndarray) -> np.ndarray:
        ds = []
        for g in active:
            m = models[g["response"]]
            mean, _ = _predict(m, x)
            ds.append(np.clip(_desirability(mean, g, m["y_range"]), 1e-12, 1))
        ds = np.array(ds)
        D = np.exp((imp[:, None] * np.log(ds)).sum(axis=0) / imp.sum())
        # a response that scores zero makes the whole point unacceptable
        zero = (ds <= 1e-11).any(axis=0)
        return np.where(zero, 0.0, D)

    rng = np.random.default_rng(0)
    pts = project(rng.uniform(lower, upper, size=(40000, k)))
    # include the corners/centre so tight optima on the boundary are found
    pts = np.vstack([pts, np.zeros((1, k))])
    # Unless the user gives limits, scale desirability by what the model predicts is reachable in the region.
    # Using the best *observed* value would score every setting above it as perfect and hide the real optimum.
    goals_eff = []
    for g in active:
        m = models[g["response"]]
        pred, _ = _predict(m, pts)
        g = dict(g)
        if g["goal"] == "maximize":
            g.setdefault("high", float(pred.max()))
            g.setdefault("low", min(m["y_range"][0], float(pred.min())))
        elif g["goal"] == "minimize":
            g.setdefault("low", float(pred.min()))
            g.setdefault("high", max(m["y_range"][1], float(pred.max())))
        goals_eff.append(g)
    active = goals_eff
    D = overall(pts)
    if D.max() <= 0:
        return {"feasible": False, "solutions": [], "message": "No setting inside the tested region meets all goals at once. Widen the acceptable limits or drop a goal."}
    top = np.argsort(-D)[:200]
    starts: list[np.ndarray] = []
    for i in top:
        if all(np.linalg.norm(pts[i] - s) > 0.3 for s in starts):
            starts.append(pts[i])
        if len(starts) >= 8:
            break
    sols: list[tuple[float, np.ndarray]] = []
    for s in starts:
        r = optimize.minimize(lambda z: -overall(project(z[None, :]))[0], s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-8, "maxiter": 600})
        x = project(r.x[None, :])[0]
        sols.append((float(overall(x[None, :])[0]), x))
    sols.sort(key=lambda t: -t[0])
    uniq: list[tuple[float, np.ndarray]] = []
    for d, x in sols:
        if d > 0 and all(np.linalg.norm(x - u) > 0.15 for _, u in uniq):
            uniq.append((d, x))
    out = []
    for d, x in uniq[:n_solutions]:
        preds = {}
        for rname, m in models.items():
            mean, se = _predict(m, x[None, :])
            df_ = m.get("df_resid") or 0
            t = stats.t.ppf(0.975, df_) if df_ > 0 else float("nan")
            sig = m.get("sigma") or float("nan")
            sp = math.sqrt(sig ** 2 + se[0] ** 2) if m.get("sigma") else float("nan")
            goal = next((g for g in active if g["response"] == rname), None)
            preds[rname] = {"predicted": float(mean[0]), "ci": [float(mean[0] - t * se[0]), float(mean[0] + t * se[0])], "pi": [float(mean[0] - t * sp), float(mean[0] + t * sp)],
                            "desirability": float(_desirability(mean, goal, m["y_range"])[0]) if goal else None, "goal": goal["goal"] if goal else None}
        on_edge = bool(np.any(np.isclose(x, lower, atol=1e-3)) or np.any(np.isclose(x, upper, atol=1e-3)) or np.linalg.norm(x) > radius - 1e-3)
        out.append({"desirability": d, "coded": x.tolist(), "actual": [f["center"] + f["half_range"] * v for f, v in zip(factors, x)], "predictions": preds, "on_boundary": on_edge})
    return clean({"feasible": True, "solutions": out, "goals": active,
                  "note": "Run 3 confirmation runs at the best setting. If their results fall outside the prediction interval, the model is not reliable there."})
