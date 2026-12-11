"""Design of experiments: advisor, generators, textbook analyses, optimisation and the API."""

import json
import os

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

os.environ["INTERNAL_API_KEY"] = "test-key"
from app.common import AnalysisError  # noqa: E402
from app.doe_analysis import analyze_doe, optimise  # noqa: E402
from app.doe_designs import advise, build, d_optimal, generate, model_matrix, resolution_of  # noqa: E402
from app.main import app  # noqa: E402

FACTORS3 = [dict(name=n, low=0, high=10) for n in "ABC"]


# ---------------------------------------------------------------- textbook references

def filtration() -> pd.DataFrame:
    """Montgomery, Design and Analysis of Experiments, Example 6.2 (unreplicated 2^4)."""
    y = [45, 71, 48, 65, 68, 60, 80, 65, 43, 100, 45, 104, 75, 86, 70, 96]
    i = np.arange(16)
    return pd.DataFrame({"A": np.where(i & 1, 1, -1), "B": np.where(i & 2, 1, -1), "C": np.where(i & 4, 1, -1), "D": np.where(i & 8, 1, -1), "rate": y})


def chemical_ccd() -> pd.DataFrame:
    """Montgomery, Example 11.2: two-factor central composite design with five centre runs."""
    x1 = [-1, 1, -1, 1, -1.414, 1.414, 0, 0, 0, 0, 0, 0, 0]
    x2 = [-1, -1, 1, 1, 0, 0, -1.414, 1.414, 0, 0, 0, 0, 0]
    y = [76.5, 78.0, 77.0, 79.5, 75.6, 78.4, 77.0, 78.5, 79.9, 80.3, 80.0, 79.7, 79.8]
    return pd.DataFrame({"x1": x1, "x2": x2, "yield": y})


def test_filtration_effects_and_lenth_match_the_textbook():
    m = analyze_doe(filtration(), ["rate"], list("ABCD"))["models"]["rate"]
    effects = {e["term"]: e["effect"] for e in m["lenth"]["effects"]}
    assert len(effects) == 15  # all contrasts, including the 3- and 4-factor interactions
    published = {"A": 21.625, "B": 3.125, "C": 9.875, "D": 14.625, "A × C": -18.125, "A × D": 16.625, "C × D": -1.125}
    for term, value in published.items():
        assert effects[term] == pytest.approx(value, abs=1e-9)
    # Lenth: PSE = 2.625 and ME = 6.75 by hand; A, C, D, AC and AD are active (the book's conclusion)
    assert m["lenth"]["pse"] == pytest.approx(2.625)
    assert m["lenth"]["me"] == pytest.approx(6.75, abs=0.01)
    assert {e["term"] for e in m["lenth"]["effects"] if e["active"]} == {"A", "C", "D", "A × C", "A × D"}
    assert [t["term"] for t in m["terms"][1:]] == ["A", "C", "D", "A × C", "A × D"]
    assert m["fit"]["df_resid"] == 10 and m["fit"]["r2"] > 0.96


def test_central_composite_matches_the_textbook_fit_and_stationary_point():
    r = analyze_doe(chemical_ccd(), ["yield"], ["x1", "x2"])
    assert r["design"]["type"] == "central composite" and r["model_used"] == "quadratic"
    m = r["models"]["yield"]
    coef = {t["term"]: t["coef"] for t in m["terms"]}
    # published: 79.94 + 0.995 x1 + 0.515 x2 - 1.376 x1^2 - 1.001 x2^2 + 0.25 x1 x2
    assert coef["Intercept"] == pytest.approx(79.94, abs=0.01)
    assert coef["x1"] == pytest.approx(0.995, abs=1e-3) and coef["x2"] == pytest.approx(0.515, abs=1e-3)
    assert coef["x1²"] == pytest.approx(-1.376, abs=1e-3) and coef["x2²"] == pytest.approx(-1.001, abs=1e-3)
    assert coef["x1 × x2"] == pytest.approx(0.25, abs=1e-3)
    st = m["stationary"]
    assert st["coded"] == pytest.approx([0.389, 0.306], abs=1e-3) and st["predicted"] == pytest.approx(80.21, abs=0.01)
    assert st["nature"].startswith("maximum") and st["inside_region"] is True
    assert m["fit"]["pure_error_df"] == 4 and m["lack_of_fit"]["testable"] is True
    assert m["verdict"]["level"] in ("green", "amber")


# ---------------------------------------------------------------- generators

def test_central_composite_geometry():
    b = build("ccc", 3, 6)
    assert len(b["D"]) == 8 + 6 + 6 and b["alpha"] == pytest.approx(8 ** 0.25)  # rotatable: 1.682
    assert np.abs(b["D"]).max() == pytest.approx(1.682, abs=1e-3)
    assert np.abs(build("ccf", 3, 3)["D"]).max() == 1.0
    cci = build("cci", 3, 3)["D"]
    assert np.abs(cci).max() == pytest.approx(1.0) and np.abs(cci[:8]).max() < 1.0  # factorial points sit inside the limits


def test_box_behnken_has_no_corner_points():
    D = build("bbd", 3, 3)["D"]
    assert len(D) == 12 + 3
    assert not np.any(np.all(np.abs(D) == 1, axis=1))


def test_resolution_detection():
    assert resolution_of(build("frac", 7, 0, min_resolution=4)["D"]) == 4
    assert resolution_of(build("frac", 7, 0, min_resolution=3)["D"]) == 3
    assert resolution_of(build("frac", 5, 0, min_resolution=5)["D"]) == 5
    assert resolution_of(build("full", 4, 0)["D"]) is None


def test_d_optimal_beats_a_random_design_and_honours_the_budget():
    D = d_optimal(3, 14, "quadratic", seed=1)
    assert len(D) == 14
    X = model_matrix(D, "quadratic")
    rand = np.random.default_rng(0).choice([-1.0, 0.0, 1.0], size=(14, 3))
    assert np.linalg.slogdet(X.T @ X)[1] > np.linalg.slogdet(model_matrix(rand, "quadratic").T @ model_matrix(rand, "quadratic"))[1]
    with pytest.raises(AnalysisError):
        d_optimal(3, 8, "quadratic")  # 10 terms need at least 10 runs


def test_generate_maps_levels_randomises_and_reports_quality():
    g = generate("full", [dict(name="Temp", low=20, high=40), dict(name="pH", low=5, high=7)], centres=3, seed=7)
    assert g["n_runs"] == 7 and g["centre_points"] == 3
    assert set(np.round(np.array(g["actual"])[:, 0], 6)) == {20.0, 30.0, 40.0}
    assert sorted(g["run_order"]) == list(range(1, 8)) and sorted(g["run_sequence"]) == list(range(7))
    assert g["quality"]["max_vif"] == pytest.approx(1.0) and g["quality"]["pure_error_df"] == 2
    again = generate("full", [dict(name="Temp", low=20, high=40), dict(name="pH", low=5, high=7)], centres=3, seed=7)
    assert again["run_order"] == g["run_order"]  # reproducible from the seed


def test_generate_warns_when_axial_points_leave_the_allowed_range():
    f = [dict(name=n, low=0, high=10, min=0, max=10) for n in "AB"]
    assert any("below its limit" in w for w in generate("ccc", f, centres=5, seed=1)["warnings"])
    assert not any("limit" in w for w in generate("ccf", f, centres=5, seed=1)["warnings"])


def test_fractional_design_reports_aliases_in_factor_names():
    g = generate("frac", [dict(name=n, low=0, high=1) for n in ["Temp", "pH", "Time", "Conc", "Stir", "Mix", "Dose"]], centres=3, seed=1, min_resolution=4)
    assert g["resolution"] == "IV" and g["n_runs"] == 16 + 3
    assert any(any("Temp" in t for t in a["terms"]) for a in g["alias"])


def test_bad_factor_specs_are_rejected():
    with pytest.raises(AnalysisError):
        generate("full", [dict(name="A", low=1, high=1), dict(name="B", low=0, high=1)])
    with pytest.raises(AnalysisError):
        generate("full", [dict(name="A", low=0, high=1), dict(name="A", low=0, high=1)])


# ---------------------------------------------------------------- advisor

def rec(**kw):
    return advise(**kw)["recommended"]


def test_advisor_screening_choices():
    assert rec(n_factors=3, goal="screening")["key"] == "full"
    r = rec(n_factors=7, goal="screening", budget=20)
    assert r["key"] == "frac" and r["resolution"] == "IV" and r["runs"] <= 20
    tight = rec(n_factors=7, goal="screening", budget=12)
    assert tight["key"] in ("pb", "frac") and tight["runs"] <= 12


def test_advisor_trims_centre_points_to_fit_the_budget():
    r = rec(n_factors=7, goal="screening", budget=16)
    assert r["runs"] == 16 and r["centre_points"] == 0 and r["pure_error_df"] == 0


def test_advisor_optimisation_choices():
    assert rec(n_factors=3, goal="optimization")["key"] == "bbd"
    assert rec(n_factors=2, goal="optimization")["key"] in ("ccc", "ccf")
    no_extremes = rec(n_factors=2, goal="optimization", can_exceed_range=False)
    assert no_extremes["key"] != "ccc"


def test_advisor_falls_back_to_d_optimal_for_awkward_budgets():
    r = advise(n_factors=5, goal="optimization", budget=25)
    assert r["recommended"]["key"] == "dopt" and r["recommended"]["runs"] == 25
    assert any("screening first" in w for w in r["warnings"])


def test_advisor_warns_when_the_budget_cannot_support_the_model():
    r = advise(n_factors=4, goal="optimization", budget=10)
    assert r["recommended"] is None and any("15 terms" in w for w in r["warnings"])


def test_advisor_unsure_recommends_screening_first_with_a_plan():
    r = advise(n_factors=6, goal="unsure")
    assert r["recommended"]["key"] in ("full", "frac", "pb") and len(r["sequence"]) >= 3
    assert any(o["key"] in ("ccc", "ccf", "bbd") for o in r["options"])


def test_advisor_lists_degrees_of_freedom_for_every_option():
    for o in advise(n_factors=4, goal="unsure")["options"]:
        assert o["runs"] > 0 and o["residual_df"] is not None and o["model_terms"] > 0
        assert o["residual_df"] == o["runs"] - o["model_terms"] or o["model"] != "quadratic"


# ---------------------------------------------------------------- analysis behaviour

def simulate(design: str, centres: int, truth, sigma: float, seed: int, n_factors: int = 3, **opt) -> pd.DataFrame:
    g = generate(design, [dict(name=n, low=0, high=10) for n in "ABCDEF"[:n_factors]], centres=centres, seed=seed, **opt)
    D, A = np.array(g["coded"]), np.array(g["actual"])
    df = pd.DataFrame(A, columns=list("ABCDEF"[:n_factors]))
    df["y"] = truth(D) + np.random.default_rng(seed).normal(0, sigma, len(D))
    return df


def test_round_trip_recovers_a_known_surface_and_its_optimum():
    truth = lambda D: 50 + 3 * D[:, 0] - 2 * D[:, 1] + D[:, 2] - 4 * D[:, 0] ** 2 - 3 * D[:, 1] ** 2 - 2 * D[:, 2] ** 2 + 1.5 * D[:, 0] * D[:, 1]
    df = simulate("ccc", 6, truth, 0.3, seed=11)
    m = analyze_doe(df, ["y"], list("ABC"))["models"]["y"]
    coef = {t["term"]: t["coef"] for t in m["terms"]}
    assert coef["A"] == pytest.approx(3, abs=0.4) and coef["B"] == pytest.approx(-2, abs=0.4)
    assert coef["A²"] == pytest.approx(-4, abs=0.4) and coef["A × B"] == pytest.approx(1.5, abs=0.5)
    assert m["verdict"]["level"] != "red" and m["fit"]["pred_r2"] > 0.9
    # true stationary point from the generating coefficients
    B = np.array([[-4, 0.75, 0], [0.75, -3, 0], [0, 0, -2]])
    xs = -0.5 * np.linalg.solve(B, np.array([3, -2, 1]))
    assert m["stationary"]["coded"] == pytest.approx(xs, abs=0.15)


def test_pure_noise_gets_a_red_verdict_with_advice():
    rng = np.random.default_rng(3)
    df = simulate("ccc", 5, lambda D: np.zeros(len(D)), 1.0, seed=3)
    df["y"] = rng.normal(10, 1, len(df))
    m = analyze_doe(df, ["y"], list("ABC"))["models"]["y"]
    assert m["verdict"]["level"] == "red"
    assert any("noise" in a.lower() or "factors may not matter" in a for a in m["advice"])


def test_curvature_is_detected_and_blocks_trust_in_a_linear_model():
    truth = lambda D: 20 + 3 * D[:, 0] + 2 * D[:, 1] + 6 * (D[:, 0] ** 2 + D[:, 1] ** 2)
    df = simulate("full", 5, truth, 0.2, seed=5, n_factors=2)
    m = analyze_doe(df, ["y"], ["A", "B"])["models"]["y"]
    assert m["curvature"]["p"] < 0.001
    assert m["verdict"]["level"] == "red"
    assert any("axial points" in a for a in m["advice"])


def test_lack_of_fit_is_flagged_when_the_model_shape_is_wrong():
    # strong A*B*C three-factor interaction cannot be captured by main effects + 2FI; replicated centre points give pure error
    truth = lambda D: 10 + 5 * D[:, 0] * D[:, 1] * D[:, 2]
    df = simulate("full", 4, truth, 0.1, seed=2)
    m = analyze_doe(df, ["y"], list("ABC"), model="interaction", reduce=False)["models"]["y"]
    assert m["lack_of_fit"]["testable"] and m["lack_of_fit"]["p"] < 0.05
    assert any(c["check"].startswith("Lack of fit") and not c["ok"] and not c["warn"] for c in m["verdict"]["checks"])


def test_aliased_terms_are_reported_in_a_fractional_design():
    truth = lambda D: 5 + 4 * D[:, 0] + 3 * D[:, 1] + 3 * D[:, 0] * D[:, 1]
    df = simulate("frac", 3, truth, 0.1, seed=4, n_factors=6, min_resolution=4)  # 2^(6-2): 2-factor interactions are aliased in pairs
    m = analyze_doe(df, ["y"], list("ABCDEF"))["models"]["y"]
    ab = next(t for t in m["terms"] if t["term"] == "A × B")
    assert ab["aliased_with"], "the A × B contrast is confounded with another 2-factor interaction in a resolution IV design"
    assert any(c["check"] == "Aliased terms" for c in m["verdict"]["checks"])


def test_plackett_burman_screening_finds_the_active_factors():
    truth = lambda D: 100 + 6 * D[:, 2] - 5 * D[:, 5]
    df = simulate("pb", 3, truth, 0.3, seed=6, n_factors=6)
    m = analyze_doe(df, ["y"], list("ABCDEF"))["models"]["y"]
    active = {t["term"] for t in m["terms"] if t["significant"]}
    assert {"C", "F"} <= active and not (active & {"A", "B", "D", "E"})


def test_multiple_responses_are_modelled_separately():
    df = chemical_ccd()
    df["cost"] = 10 - 2 * df["x1"] + 0.5 * df["x2"] + np.random.default_rng(1).normal(0, 0.1, len(df))
    r = analyze_doe(df, ["yield", "cost"], ["x1", "x2"])
    assert set(r["models"]) == {"yield", "cost"} and r["overall"] in ("green", "amber", "red")


def test_input_errors():
    df = chemical_ccd()
    with pytest.raises(AnalysisError):
        analyze_doe(df, [], ["x1", "x2"])
    with pytest.raises(AnalysisError):
        analyze_doe(df, ["yield"], ["x1"])
    with pytest.raises(AnalysisError):
        analyze_doe(df, ["yield"], ["x1", "yield"])


# ---------------------------------------------------------------- optimisation

def models_of(r: dict) -> dict:
    return {k: v["model_for_optimisation"] for k, v in r["models"].items()}


def test_desirability_optimum_matches_the_stationary_point():
    r = analyze_doe(chemical_ccd(), ["yield"], ["x1", "x2"])
    out = optimise(models_of(r), [{"response": "yield", "goal": "maximize"}], r["factors"], r["region"])
    assert out["feasible"]
    best = out["solutions"][0]
    assert best["coded"] == pytest.approx([0.389, 0.306], abs=0.08)
    p = best["predictions"]["yield"]
    assert p["predicted"] == pytest.approx(80.21, abs=0.1) and p["pi"][0] < p["ci"][0] < p["predicted"] < p["ci"][1] < p["pi"][1]


def test_multi_response_optimum_respects_every_goal_and_the_region():
    df = chemical_ccd()
    df["cost"] = 10 - 2 * df["x1"] + 0.5 * df["x2"] + np.random.default_rng(1).normal(0, 0.1, len(df))
    r = analyze_doe(df, ["yield", "cost"], ["x1", "x2"])
    goals = [{"response": "yield", "goal": "maximize"}, {"response": "cost", "goal": "minimize"}]
    out = optimise(models_of(r), goals, r["factors"], r["region"])
    s = out["solutions"][0]
    assert 0 < s["desirability"] <= 1
    assert np.linalg.norm(s["coded"]) <= r["region"]["radius"] + 1e-6
    assert s["coded"][0] > 0.5  # pushing x1 up lowers cost, so the compromise leans that way


def test_infeasible_goals_are_reported_not_hidden():
    r = analyze_doe(chemical_ccd(), ["yield"], ["x1", "x2"])
    out = optimise(models_of(r), [{"response": "yield", "goal": "target", "low": 90, "high": 99, "target": 95}], r["factors"], r["region"])
    assert out["feasible"] is False and "No setting" in out["message"]
    with pytest.raises(AnalysisError):
        optimise(models_of(r), [{"response": "yield", "goal": "none"}], r["factors"], r["region"])


# ---------------------------------------------------------------- API

client = TestClient(app)
H = {"X-Internal-Key": "test-key"}


def test_api_advise_generate_analyze_optimize_round_trip():
    a = client.post("/v1/doe/advise", json={"n_factors": 3, "goal": "optimization"}, headers=H)
    assert a.status_code == 200 and a.json()["recommended"]["key"] == "bbd"
    g = client.post("/v1/doe/generate", json={"design": "ccc", "factors": [{"name": n, "low": 0, "high": 10} for n in "AB"], "centres": 5, "seed": 3}, headers=H)
    assert g.status_code == 200, g.text
    body = g.json()
    json.dumps(body, allow_nan=False)
    df = pd.DataFrame(body["actual"], columns=["A", "B"])
    coded = np.array(body["coded"])
    df["y"] = 40 + 5 * coded[:, 0] - 3 * coded[:, 1] - 2 * coded[:, 0] ** 2 + np.random.default_rng(0).normal(0, 0.2, len(df))
    spec = json.dumps({"type": "doe", "params": {"responses": ["y"], "factors": ["A", "B"]}})
    r = client.post("/v1/analyze", files={"file": ("d.csv", df.to_csv(index=False).encode(), "text/csv")}, data={"spec": spec}, headers=H)
    assert r.status_code == 200, r.text
    res = r.json()
    json.dumps(res, allow_nan=False)
    o = client.post("/v1/doe/optimize", json={"models": {"y": res["models"]["y"]["model_for_optimisation"]}, "goals": [{"response": "y", "goal": "maximize"}],
                                                  "factors": res["factors"], "region": res["region"]}, headers=H)
    assert o.status_code == 200 and o.json()["feasible"]


def test_api_validation_errors_are_422_and_auth_is_required():
    assert client.post("/v1/doe/advise", json={"n_factors": 1}, headers=H).status_code == 422
    bad = client.post("/v1/doe/generate", json={"design": "bbd", "factors": [{"name": "A", "low": 0, "high": 1}, {"name": "B", "low": 0, "high": 1}]}, headers=H)
    assert bad.status_code == 422 and "Box-Behnken" in bad.text
    assert client.post("/v1/doe/advise", json={"n_factors": 3}).status_code == 401


def test_default_desirability_limits_do_not_saturate_below_the_true_optimum():
    # the optimum lies between design points, so the model predicts more than any observed value
    truth = lambda D: 50 + 3 * D[:, 0] - 2 * D[:, 1] + D[:, 2] - 4 * D[:, 0] ** 2 - 3 * D[:, 1] ** 2 - 2 * D[:, 2] ** 2
    df = simulate("ccc", 6, truth, 0.05, seed=21)
    r = analyze_doe(df, ["y"], list("ABC"))
    out = optimise(models_of(r), [{"response": "y", "goal": "maximize"}], r["factors"], r["region"])
    best = out["solutions"][0]
    xs = -0.5 * np.linalg.solve(np.diag([-4.0, -3.0, -2.0]), np.array([3, -2, 1]))
    assert best["coded"] == pytest.approx(xs, abs=0.12)
    assert best["predictions"]["y"]["predicted"] > df["y"].max()  # better than anything actually run
    # options are ordered best first
    preds = [s["predictions"]["y"]["predicted"] for s in out["solutions"]]
    assert preds == sorted(preds, reverse=True)
