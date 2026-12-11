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
