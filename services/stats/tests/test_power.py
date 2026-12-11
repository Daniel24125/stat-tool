from app.power import run_power


def test_two_sample_d05_needs_64_per_group():
    # Cohen (1988): d = 0.5, alpha = .05, power = .80 -> 64 per group
    r = run_power({"test": "two-sample", "effect": 0.5, "power": 0.8})
    assert r["n"] == 64 and r["solved"] == "n"


def test_one_way_anova_f025_k3_total_159():
    # G*Power: f = 0.25, k = 3, power .80 -> total 159 (53 per group)
    r = run_power({"test": "anova", "k": 3, "effect": 0.25, "power": 0.8})
    assert r["n_total"] == 159


def test_correlation_r03_needs_84():
    # Cohen (1988): r = .30, power .80 -> n = 85 (Fisher-z gives 84)
    r = run_power({"test": "correlation", "effect": 0.3, "power": 0.8})
    assert r["n"] in (84, 85)


def test_regression_medium_effect_five_predictors():
    # Cohen (1988): f2 = .15, u = 5, power .80 -> n about 92
    r = run_power({"test": "regression", "predictors": 5, "effect": 0.15, "power": 0.8})
    assert 90 <= r["n"] <= 94


def test_power_roundtrip():
    r = run_power({"test": "two-sample", "n": 64, "effect": 0.5})
    assert abs(r["power"] - 0.8) < 0.01


def test_doe_replication():
    r = run_power({"test": "doe", "factors": 3, "effect": 2.0, "power": 0.9})
    assert r["replicates"] >= 2 and r["power"] >= 0.9


def test_correlation_one_sided_keeps_sign():
    larger = run_power({"test": "correlation", "n": 50, "effect": 0.3, "alternative": "larger"})["power"]
    smaller = run_power({"test": "correlation", "n": 50, "effect": 0.3, "alternative": "smaller"})["power"]
    assert larger > 0.6 and smaller < 0.01
    mirrored = run_power({"test": "correlation", "n": 50, "effect": -0.3, "alternative": "smaller"})["power"]
    assert abs(mirrored - larger) < 1e-9


def test_correlation_one_sided_wrong_direction_rejected():
    import pytest
    from app.common import AnalysisError
    with pytest.raises(AnalysisError):
        run_power({"test": "correlation", "effect": 0.3, "power": 0.8, "alternative": "smaller"})


def test_correlation_smaller_solves_negative_effect():
    r = run_power({"test": "correlation", "n": 84, "power": 0.8, "alternative": "smaller"})
    assert -0.3 < r["effect"] < 0


def test_doe_centre_points_add_no_effect_precision():
    base = run_power({"test": "doe", "factors": 3, "effect": 1.0, "power": 0.9})
    # centre points add pure-error df but sit at coded 0, so they must not stand in for factorial replicates
    # (counting them in the effect SE once cut this to 1 replicate)
    with_centres = run_power({"test": "doe", "factors": 3, "effect": 1.0, "power": 0.9, "centres": 40})
    assert with_centres["replicates"] == base["replicates"] == 6
    assert with_centres["runs"] == 6 * 8 + 40
