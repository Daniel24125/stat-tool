"""Design of experiments: design advisor and design generation.

Coded units: every factor runs from -1 (low) to +1 (high). Designs are built
in coded units and mapped to the user's real levels at the end.

Supported designs
  full        2-level full factorial (+ centre points)
  frac        2-level regular fractional factorial (resolution III-V)
  pb          Plackett-Burman (main effects only, very lean)
  ccc/ccf/cci Central composite: circumscribed, face-centred, inscribed
  bbd         Box-Behnken
  dopt        D-optimal (coordinate exchange) for budgets standard designs do not fit

Deliberately not included: definitive screening designs (they need conference
matrices that pyDOE3 does not provide); a fractional factorial or Plackett-Burman
design with centre points covers the same ground for most users.
"""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np
import pyDOE3 as pd3
from scipy import stats

from .common import AnalysisError, clean

MAX_SCREEN_FACTORS = 23
MAX_RSM_FACTORS = 6
DEFAULT_CENTRES = 3

NAMES = {
    "full": "Full factorial (2-level)",
    "frac": "Fractional factorial (2-level)",
    "pb": "Plackett-Burman",
    "ccc": "Central composite, rotatable (circumscribed)",
    "ccf": "Central composite, face-centred",
    "cci": "Central composite, rotatable (inscribed)",
    "bbd": "Box-Behnken",
    "dopt": "D-optimal (custom)",
}
ROMAN = {3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII"}


# ---------------------------------------------------------------- model terms

def n_terms(k: int, model: str) -> int:
    if model == "main":
        return 1 + k
    if model == "interaction":
        return 1 + k + k * (k - 1) // 2
    return 1 + 2 * k + k * (k - 1) // 2


def model_matrix(D: np.ndarray, model: str) -> np.ndarray:
    n, k = D.shape
    cols = [np.ones(n)] + [D[:, j] for j in range(k)]
    if model in ("interaction", "quadratic"):
        cols += [D[:, i] * D[:, j] for i, j in itertools.combinations(range(k), 2)]
    if model == "quadratic":
        cols += [D[:, j] ** 2 for j in range(k)]
    return np.column_stack(cols)


# ---------------------------------------------------------------- builders

def _centres(k: int, n: int) -> np.ndarray:
    return np.zeros((n, k))


def _fraction(k: int, min_res: int) -> np.ndarray:
    """Smallest regular two-level fraction of at least the requested resolution."""
    try:
        return pd3.fracfact_by_res(k, min_res)
    except Exception:
        # the library's search misses a few small cases that have well-known generators
        if k == 4 and min_res <= 4:
            return pd3.fracfact("a b c abc")
        if k == 5 and min_res <= 5:
            return pd3.fracfact("a b c d abcd")
        raise AnalysisError(f"No regular fraction of resolution {ROMAN.get(min_res, min_res)} exists for {k} factors; try a lower resolution or Plackett-Burman.")


def resolution_of(D: np.ndarray) -> int | None:
    """Resolution of a regular two-level fraction: the shortest word in the defining relation."""
    n, k = D.shape
    if n == 2 ** k:
        return None  # full factorial: nothing is aliased
    for s in range(3, min(k, 6) + 1):
        for cols in itertools.combinations(range(k), s):
            prod = np.prod(D[:, cols], axis=1)
            if np.allclose(np.abs(prod), 1) and abs(prod.sum()) == n:
                return s
    return 7  # no short word: resolution VII or higher


def build(design: str, k: int, centres: int = DEFAULT_CENTRES, **opt: Any) -> dict[str, Any]:
    """Build a design in coded units. Returns {D, point_type, notes}."""
    if k < 2 and design != "pb":
        raise AnalysisError("Choose at least 2 factors.")
    notes: list[str] = []
    if design == "full":
        if k > 7:
            raise AnalysisError("A full factorial with more than 7 factors needs 128+ runs; use a fractional design.")
        core = pd3.ff2n(k)
        ptype = ["factorial"] * len(core)
    elif design == "frac":
        res = int(opt.get("min_resolution", 4))
        if k < 4:
            raise AnalysisError("Fractions need 4+ factors; with 2-3 factors a full factorial is already small.")
        if k > 15:
            raise AnalysisError("Regular fractions are supported up to 15 factors; use Plackett-Burman for more.")
        core = _fraction(k, res)
        ptype = ["factorial"] * len(core)
    elif design == "pb":
        if k > MAX_SCREEN_FACTORS:
            raise AnalysisError(f"Plackett-Burman is supported up to {MAX_SCREEN_FACTORS} factors; screen in groups.")
        core = pd3.pbdesign(max(k, 3))[:, :k]
        ptype = ["factorial"] * len(core)
    elif design in ("ccc", "ccf", "cci"):
        if k > MAX_RSM_FACTORS:
            raise AnalysisError(f"Response-surface designs are supported up to {MAX_RSM_FACTORS} factors. Screen first and keep the important ones.")
        if k <= 4:
            fact = pd3.ff2n(k)
        elif k == 5:
            fact = pd3.fracfact("a b c d abcd")  # resolution V half fraction
            notes.append("Half-fraction (resolution V) factorial core: 2-factor interactions stay estimable.")
        else:
            fact = pd3.fracfact("a b c d e abcde")  # resolution VI
            notes.append("Quarter-size (resolution VI) factorial core.")
        nf = len(fact)
        alpha = {"ccc": nf ** 0.25, "ccf": 1.0, "cci": nf ** 0.25}[design]
        axial = np.zeros((2 * k, k))
        for j in range(k):
            axial[2 * j, j], axial[2 * j + 1, j] = -alpha, alpha
        core = np.vstack([fact, axial])
        if design == "cci":
            core = core / alpha  # axial points sit on the limits, factorial points inside them
        ptype = ["factorial"] * nf + ["axial"] * (2 * k)
        opt["alpha"] = alpha
    elif design == "bbd":
        if not 3 <= k <= MAX_RSM_FACTORS:
            raise AnalysisError("Box-Behnken needs 3 to 6 factors.")
        core = pd3.bbdesign(k, center=0)
        ptype = ["factorial"] * len(core)
        notes.append("No corner points: every run stays inside the cube, which suits factors with hard limits.")
    elif design == "dopt":
        model = opt.get("model", "quadratic")
        n_runs = int(opt["n_runs"])
        if k > 6:
            raise AnalysisError("D-optimal search is limited to 6 factors.")
        core = d_optimal(k, n_runs, model, seed=int(opt.get("seed", 0)))
        ptype = ["design"] * len(core)
        centres = 0
        notes.append("Runs chosen by a coordinate-exchange search to maximise det(X'X) on a 3-level grid.")
    else:
        raise AnalysisError(f"Unknown design '{design}'.")

    D = np.vstack([core, _centres(k, centres)]) if centres else core
    ptype = ptype + ["centre"] * centres
    return {"D": D.astype(float), "point_type": ptype, "notes": notes, "alpha": opt.get("alpha")}


def d_optimal(k: int, n_runs: int, model: str, seed: int = 0, restarts: int = 12) -> np.ndarray:
    """Coordinate-exchange D-optimal design on the {-1, 0, 1}^k grid (Fedorov exchange with rank-2 updates)."""
    p = n_terms(k, model)
    if n_runs < p:
        raise AnalysisError(f"A {model} model has {p} terms, so at least {p} runs are needed (you asked for {n_runs}).")
    grid = np.array(list(itertools.product((-1.0, 0.0, 1.0), repeat=k)))
    Xc = model_matrix(grid, model)
    rng = np.random.default_rng(seed)
    best_idx, best_ld = None, -np.inf
    for _ in range(restarts):
        idx = rng.choice(len(grid), size=n_runs, replace=n_runs > len(grid))
        for _ in range(300):
            Xd = Xc[idx]
            M = Xd.T @ Xd
            try:
                Minv = np.linalg.inv(M)
            except np.linalg.LinAlgError:
                idx = rng.choice(len(grid), size=n_runs, replace=n_runs > len(grid))
                continue
            dc = np.einsum("ij,jk,ik->i", Xc, Minv, Xc)
            dp = np.einsum("ij,jk,ik->i", Xd, Minv, Xd)
            cross = Xd @ Minv @ Xc.T
            ratio = (1 + dc[None, :]) * (1 - dp[:, None]) + cross ** 2
            i, j = np.unravel_index(np.argmax(ratio), ratio.shape)
            if ratio[i, j] <= 1 + 1e-9:
                break
            idx[i] = j
        sign, ld = np.linalg.slogdet(Xc[idx].T @ Xc[idx])
        if sign > 0 and ld > best_ld:
            best_ld, best_idx = ld, idx.copy()
    if best_idx is None:
        raise AnalysisError("Could not find a non-singular design for this budget; allow more runs.")
    D = grid[best_idx]
    return D[np.lexsort(D.T[::-1])]


# ---------------------------------------------------------------- quality

def quality(D: np.ndarray, model: str, point_type: list[str] | None = None) -> dict[str, Any]:
    n, k = D.shape
    X = model_matrix(D, model)
    p = X.shape[1]
    rank = int(np.linalg.matrix_rank(X))
    out: dict[str, Any] = {"runs": n, "model": model, "model_terms": p, "rank": rank, "estimable": rank == p}

    # pure error from identical runs (centre points and replicates)
    keys = [tuple(np.round(r, 6)) for r in D]
    groups: dict[tuple, int] = {}
    for kk in keys:
        groups[kk] = groups.get(kk, 0) + 1
    pure = sum(c - 1 for c in groups.values())
    out["pure_error_df"] = pure
    out["residual_df"] = n - rank
    out["lack_of_fit_df"] = max(n - rank - pure, 0)
    out["centre_points"] = sum(1 for t in (point_type or []) if t == "centre")

    if rank == p:
        M = X.T @ X
        Minv = np.linalg.inv(M)
        out["d_efficiency"] = float(np.linalg.det(M) ** (1 / p) / n)
        # VIFs from the correlation matrix of the non-constant columns
        Z = X[:, 1:]
        if Z.shape[1] > 1:
            std = Z.std(axis=0)
            ok = std > 1e-12
            if ok.sum() > 1:
                C = np.corrcoef(Z[:, ok], rowvar=False)
                try:
                    vif = np.diag(np.linalg.inv(C))
                    out["max_vif"] = float(vif.max())
                except np.linalg.LinAlgError:
                    out["max_vif"] = None
        # smallest effect (in units of sigma) detectable with 80 % power at alpha = 0.05
        dfe = n - p
        if dfe >= 1:
            t_a, t_b = stats.t.ppf(0.975, dfe), stats.t.ppf(0.80, dfe)
            main = np.arange(1, k + 1)
            out["detectable_effect_sigma"] = float(2 * (t_a + t_b) * np.sqrt(np.diag(Minv)[main]).max())
        out["leverage_max"] = float(np.max(np.einsum("ij,jk,ik->i", X, Minv, X)))
    Zm = model_matrix(D, "main")[:, 1:]
    if Zm.shape[1] > 1 and Zm.std(axis=0).min() > 1e-12:
        c = np.corrcoef(Zm, rowvar=False)
        np.fill_diagonal(c, 0)
        out["max_factor_correlation"] = float(np.abs(c).max())
    return out


def alias_table(D: np.ndarray, names: list[str]) -> list[dict[str, Any]]:
    """Alias chains for a regular fraction, up to 3-factor terms, using factor names."""
    letters = "abcdefghijklmnopqrstuvwxyz"[: D.shape[1]]
    try:
        chains, _ = pd3.fracfact_aliasing(D)
    except Exception:
        return []
    out = []
    for ch in chains:
        parts = [t.strip() for t in ch.split("=")]
        parts = [t for t in parts if len(t) <= 3 and t != "I"]
        if len(parts) < 2 or len(parts[0]) > 2:
            continue
        pretty = [" × ".join(names[letters.index(c)] for c in t if c in letters) for t in parts]
        out.append({"terms": pretty, "order": len(parts[0])})
    return out[: 40]


# ---------------------------------------------------------------- advisor

def _option(key: str, k: int, centres: int, model: str, label: str, why: str, *, min_res: int | None = None, n_runs: int | None = None,
            variant: str | None = None, budget: int | None = None) -> dict[str, Any] | None:
    try:
        b = build(key, k, centres, min_resolution=min_res or 4, n_runs=n_runs or 0, model=model)
        if budget is not None and centres and len(b["D"]) > budget:
            # trim the centre points so the design fits, as long as the core does
            core = len(b["D"]) - centres
            if core <= budget:
                centres = budget - core
                b = build(key, k, centres, min_resolution=min_res or 4, n_runs=n_runs or 0, model=model)
    except AnalysisError:
        return None
    ptype = b["point_type"]
    res = None
    if key == "frac":
        res = resolution_of(b["D"][[i for i, t in enumerate(ptype) if t != "centre"]])
        if res is not None and res >= 5:
            model = "interaction"  # 2-factor interactions are estimable and clear
    elif key == "full":
        model = "interaction"
    q = quality(b["D"], model, ptype)
    return {
        "key": key, "variant": variant, "name": label or NAMES[key], "runs": int(len(b["D"])), "centre_points": centres,
        "model": model, "model_terms": q["model_terms"], "residual_df": q["residual_df"], "pure_error_df": q["pure_error_df"],
        "lack_of_fit_df": q["lack_of_fit_df"], "resolution": ROMAN.get(res, "VII+") if key == "frac" else ("full" if key == "full" else None),
        "max_vif": q.get("max_vif"), "d_efficiency": q.get("d_efficiency"), "detectable_effect_sigma": q.get("detectable_effect_sigma"),
        "min_resolution": min_res, "why": why, "alpha": b.get("alpha"),
        "params": {"design": key, "min_resolution": min_res, "centres": centres, "variant": variant, "n_runs": n_runs, "model": model},
    }


def advise(n_factors: int, goal: str = "unsure", budget: int | None = None, n_responses: int = 1,
           expect_curvature: bool | None = None, can_exceed_range: bool = True) -> dict[str, Any]:
    """Recommend designs for the situation and explain why, with degrees of freedom for each."""
    k = int(n_factors)
    if k < 2:
        raise AnalysisError("Designs need at least 2 factors. With one factor, run 5+ levels and fit a polynomial.")
    if k > 40:
        raise AnalysisError("More than 40 factors: split them into groups and screen each group first.")
    if goal not in ("screening", "optimization", "unsure"):
        raise AnalysisError("Goal must be screening, optimization or unsure.")
    why: list[str] = []
    warn: list[str] = []
    seq: list[str] = []
    opts: list[dict[str, Any]] = []
    cen = DEFAULT_CENTRES

    def fits(o: dict[str, Any] | None) -> bool:
        return o is not None and (budget is None or o["runs"] <= budget)

    # --- screening candidates
    def screening_options() -> list[dict[str, Any]]:
        out: list[dict[str, Any] | None] = []
        if k <= 5:
            out.append(_option("full", k, cen, "interaction", "", f"All {k} main effects and every interaction are estimable and unaliased.", budget=budget))
        if 4 <= k <= 15:
            out.append(_option("frac", k, cen, "main", "Fractional factorial, resolution V", "Main effects and 2-factor interactions are clear of each other.", min_res=5, budget=budget))
            out.append(_option("frac", k, cen, "main", "Fractional factorial, resolution IV", "Main effects are clear of 2-factor interactions; interactions are aliased with each other.", min_res=4, budget=budget))
            out.append(_option("frac", k, cen, "main", "Fractional factorial, resolution III", "Smallest regular fraction: main effects are aliased with 2-factor interactions.", min_res=3, budget=budget))
        if k <= MAX_SCREEN_FACTORS:
            out.append(_option("pb", k, cen, "main", "", "Leanest option: main effects only, partial aliasing with interactions.", budget=budget))
        # drop duplicates (same runs and resolution)
        seen, uniq = set(), []
        for o in out:
            if o is None:
                continue
            sig = (o["key"], o["runs"], o["resolution"])
            if sig not in seen:
                seen.add(sig)
                uniq.append(o)
        return uniq

    def rsm_options() -> list[dict[str, Any]]:
        out: list[dict[str, Any] | None] = []
        if k <= MAX_RSM_FACTORS:
            ctr = max(cen, 4 if k <= 3 else 5)
            if can_exceed_range:
                out.append(_option("ccc", k, ctr, "quadratic", "", "Rotatable: equal prediction precision at equal distance from the centre. Axial points go beyond your low/high.", variant="rotatable", budget=budget))
            out.append(_option("cci", k, ctr, "quadratic", "", "Rotatable with every run inside your low/high: the factorial points are pulled in so the axial points land on your limits.", variant="rotatable, inscribed", budget=budget))
            out.append(_option("ccf", k, max(cen, 3), "quadratic", "", "Axial points sit on the faces of the cube, so no factor goes beyond its limits.", variant="face-centred", budget=budget))
            if k >= 3:
                out.append(_option("bbd", k, cen, "quadratic", "", "Fewer runs than a central composite for 3-4 factors and no extreme corner points.", budget=budget))
        return [o for o in out if o is not None]

    base_p = n_terms(k, "quadratic")
    if goal in ("screening", "unsure"):
        opts += screening_options()
    if goal in ("optimization", "unsure") and k <= MAX_RSM_FACTORS:
        opts += rsm_options()

    # --- D-optimal fallback for awkward budgets
    if goal in ("optimization", "unsure") and 2 <= k <= MAX_RSM_FACTORS:
        std_rsm = [o for o in opts if o["key"] in ("ccc", "cci", "ccf", "bbd")]
        if budget is not None and (not std_rsm or not any(o["runs"] <= budget for o in std_rsm)) and budget >= base_p:
            d = _option("dopt", k, 0, "quadratic", "", f"Custom {budget}-run design built to fit your budget; less symmetric than a standard design.", n_runs=budget)
            if d:
                opts.append(d)

    # --- recommendation logic
    rec: dict[str, Any] | None = None
    if goal == "screening" or (goal == "unsure"):
        cand = [o for o in opts if o["key"] in ("full", "frac", "pb")]
        usable = [o for o in cand if fits(o)]
        if k <= 4 and any(o["key"] == "full" and fits(o) for o in cand):
            rec = next(o for o in cand if o["key"] == "full" and fits(o))
            why.append(f"With {k} factors a full factorial is only {rec['runs']} runs and gives you every interaction.")
        elif usable:
            good = [o for o in usable if o["resolution"] in ("IV", "V", "VI", "VII+", "full")]
            rec = min(good or usable, key=lambda o: o["runs"])
            if good:
                why.append(f"{rec['name']} ({rec['runs']} runs) is the smallest design that keeps main effects clear of 2-factor interactions, the usual minimum for trustworthy screening.")
            else:
                why.append(f"Only a main-effects design fits: {rec['name']} ({rec['runs']} runs). Any large interaction will be confused with a main effect.")
        elif cand:
            smallest = min(cand, key=lambda o: o["runs"])
            warn.append(f"No screening design fits {budget} runs; the smallest is {smallest['name']} with {smallest['runs']}. Consider fewer factors or a bigger budget.")
    if goal == "optimization":
        usable = [o for o in opts if o["key"] in ("ccc", "cci", "ccf", "bbd", "dopt") and fits(o)]
        if usable:
            std = [o for o in usable if o["key"] != "dopt"]
            pool = std or usable
            def rank_key(o: dict[str, Any]) -> tuple:
                pref = {"ccc": 0, "cci": 0.5, "ccf": 1, "bbd": 2, "dopt": 3}[o["key"]]
                if k in (3, 4) and o["key"] == "bbd":
                    pref = -1  # fewer runs than a central composite
                if not can_exceed_range and o["key"] == "ccc":
                    pref = 9
                if not can_exceed_range and o["key"] == "cci":
                    pref = 0  # keeps rotatability inside the limits
                return (pref, o["runs"])
            rec = min(pool, key=rank_key)
            why.append(f"{rec['name']} ({rec['runs']} runs) fits a quadratic model of {k} factors with {rec['residual_df']} residual degrees of freedom.")
        else:
            need = base_p + 3
            warn.append(f"A quadratic model of {k} factors has {base_p} terms, so about {need} runs are needed for a trustworthy fit"
                        + (f"; your budget is {budget}." if budget else "."))
    if goal == "unsure":
        why.append("When you don't yet know which factors matter, screen first and optimise the 2-4 important ones afterwards. Results from a response-surface design on every factor are rarely worth its cost.")
        seq += ["1. Screen all factors with the recommended screening design (include the centre points).",
                "2. Keep the factors with significant effects; check the curvature test.",
                "3. If curvature is significant or you need an optimum, run a central composite or Box-Behnken design on the kept factors.",
                "4. Confirm the predicted optimum with 3 extra runs."]
    if goal == "screening":
        seq += ["Check the curvature test from the centre points: if it is significant, follow up with a response-surface design on the important factors.",
                "If a significant interaction is aliased with another term, fold the design over to separate them."]
    if goal == "optimization":
        seq += ["Fit the quadratic model, read the trust verdict, then run 3 confirmation runs at the predicted optimum and compare them with its prediction interval."]
        if k >= 5:
            warn.append(f"{k} factors is a lot for a response surface. If you have not screened yet, screening first usually saves runs overall.")
    if expect_curvature and goal == "screening":
        why.append("You expect curvature: the centre points in these designs will test for it. If it is significant, go straight to a response surface design.")
    if n_responses > 1:
        why.append(f"With {n_responses} responses the same runs serve all of them; each response gets its own model and trust check, and you can optimise them together with desirability functions.")
    if k > MAX_RSM_FACTORS and goal in ("optimization", "unsure"):
        warn.append(f"Response-surface designs are limited to {MAX_RSM_FACTORS} factors here. Screen first and keep the important ones.")
    if goal == "screening" and k > MAX_SCREEN_FACTORS:
        warn.append(f"Screening designs are supported up to {MAX_SCREEN_FACTORS} factors; split the factors into groups.")

    for o in opts:
        o["fits_budget"] = fits(o)
        o["recommended"] = rec is not None and o["key"] == rec["key"] and o["runs"] == rec["runs"] and o["name"] == rec["name"]
        flags = []
        if o["residual_df"] < 3 and o["key"] not in ("pb",):
            flags.append("few residual degrees of freedom")
        if o["pure_error_df"] == 0:
            flags.append("no pure error (no replicate runs)")
        o["flags"] = flags
    opts.sort(key=lambda o: (not o["recommended"], not o["fits_budget"], o["runs"]))
    return clean({"n_factors": k, "goal": goal, "budget": budget, "recommended": rec, "options": opts, "reasoning": why, "warnings": warn, "sequence": seq})


# ---------------------------------------------------------------- generation

def generate(design: str, factors: list[dict[str, Any]], centres: int = DEFAULT_CENTRES, replicates: int = 1, seed: int | None = None,
             randomize: bool = True, **opt: Any) -> dict[str, Any]:
    """Build a design, map it to the user's levels and randomise the run order."""
    k = len(factors)
    names = [str(f["name"]).strip() for f in factors]
    if len(set(names)) != k or any(not n for n in names):
        raise AnalysisError("Give every factor a unique name.")
    for f in factors:
        if not (isinstance(f.get("low"), (int, float)) and isinstance(f.get("high"), (int, float))) or f["low"] == f["high"]:
            raise AnalysisError(f"Factor '{f['name']}' needs different low and high levels.")
    replicates = max(1, min(int(replicates), 6))
    b = build(design, k, centres, **opt)
    D, ptype = b["D"], b["point_type"]
    model = {"full": "interaction", "frac": "main", "pb": "main"}.get(design, "quadratic")
    if replicates > 1:
        core = [i for i, t in enumerate(ptype) if t != "centre"]
        cent = [i for i, t in enumerate(ptype) if t == "centre"]
        D = np.vstack([np.vstack([D[core]] * replicates), D[cent]])
        ptype = [ptype[i] for i in core] * replicates + [ptype[i] for i in cent]
    n = len(D)
    rng = np.random.default_rng(seed)
    order = rng.permutation(n) if randomize else np.arange(n)
    std = np.arange(1, n + 1)

    mid = np.array([(f["low"] + f["high"]) / 2 for f in factors])
    half = np.array([(f["high"] - f["low"]) / 2 for f in factors])
    actual = mid + D * half
    warnings: list[str] = []
    for j, f in enumerate(factors):
        lo_lim, hi_lim = f.get("min"), f.get("max")
        if isinstance(lo_lim, (int, float)) and actual[:, j].min() < lo_lim - 1e-9:
            warnings.append(f"'{f['name']}' goes down to {actual[:, j].min():.4g}, below its limit {lo_lim}. Use the face-centred or inscribed variant.")
        if isinstance(hi_lim, (int, float)) and actual[:, j].max() > hi_lim + 1e-9:
            warnings.append(f"'{f['name']}' goes up to {actual[:, j].max():.4g}, above its limit {hi_lim}. Use the face-centred or inscribed variant.")

    base_core = b["D"][[i for i, t in enumerate(b["point_type"]) if t != "centre"]]
    res = resolution_of(base_core) if design == "frac" else None
    if design == "frac" and res is not None and res >= 5:
        model = "interaction"
    q = quality(D, model if design != "dopt" else opt.get("model", "quadratic"), ptype)
    info: dict[str, Any] = {"resolution": ROMAN.get(res, "VII+") if design == "frac" else ("full" if design == "full" else None)}
    alias = alias_table(base_core, names) if design == "frac" else []
    if design == "frac" and res is not None and res <= 3:
        warnings.append("Resolution III: main effects are aliased with 2-factor interactions. Treat significant effects as provisional.")
    if design == "pb":
        warnings.append("Plackett-Burman designs estimate main effects only; every interaction leaks partially into them.")
    if q.get("residual_df", 1) < 3 and design not in ("pb", "frac", "full"):
        warnings.append(f"Only {q['residual_df']} residual degrees of freedom for the {q['model']} model: add centre points or replicates.")
    if q["centre_points"] == 0 and design in ("full", "frac", "pb"):
        warnings.append("No centre points: you cannot test for curvature or estimate pure error.")
    if design == "full" and replicates == 1 and q["centre_points"] < 2:
        warnings.append("Unreplicated full factorial: significance will rely on a half-normal plot (Lenth's method).")

    return clean({
        "design": design, "name": NAMES[design], "factor_names": names, "n_runs": n, "n_factors": k, "centre_points": ptype.count("centre"),
        "replicates": replicates, "alpha": b.get("alpha"), "model": q["model"], **info,
        "coded": D, "actual": actual, "point_type": ptype, "std_order": std, "run_order": order + 1,
        "run_sequence": np.argsort(order),  # row indices in the order the runs should be done
        "quality": q, "alias": alias, "notes": b["notes"], "warnings": warnings, "seed": seed,
        "factors": [{"name": f["name"], "low": f["low"], "high": f["high"], "units": f.get("units")} for f in factors],
    })
