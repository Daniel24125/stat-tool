import os

os.environ["INTERNAL_API_KEY"] = "test-key"

from fastapi.testclient import TestClient

from app.main import app

H = {"X-Internal-Key": "test-key"}
client = TestClient(app)


def test_citations_have_bibtex_and_versions():
    r = client.get("/v1/meta/citations", headers=H).json()
    scipy = next(x for x in r["libraries"] if x["key"] == "scipy")
    assert scipy["bibtex"].startswith("@article") and scipy["version"]


def test_methods_uses_trail_text():
    runs = [{"type": "compare", "results": {"data_info": {"n_used": 30},
            "trail": [{"check": "Normality", "result": "ok", "consequence": "groups were compared with one-way ANOVA and Tukey HSD", "ok": True}]}}]
    r = client.post("/v1/meta/methods", headers=H, json={"runs": runs}).json()
    assert "one-way ANOVA" in r["paragraph"] and "statsmodels" in r["paragraph"] and "n = 30" in r["paragraph"]


def test_power_endpoint_and_validation():
    ok = client.post("/v1/power", headers=H, json={"test": "two-sample", "effect": 0.5, "power": 0.8})
    assert ok.status_code == 200 and ok.json()["n"] == 64
    bad = client.post("/v1/power", headers=H, json={"test": "two-sample", "effect": 0.5})
    assert bad.status_code == 422


def test_report_docx_and_pdf():
    runs = [{"type": "compare", "name": "Yield by batch", "results": {"summary": "One-way ANOVA: F(2, 27) = 4.10, p = 0.03.", "data_info": {"n_used": 30},
             "trail": [{"check": "Normality", "result": "ok", "consequence": "groups were compared with one-way ANOVA", "ok": True}]}}]
    d = client.post("/v1/report", headers=H, json={"title": "T", "runs": runs, "format": "docx"})
    assert d.status_code == 200 and d.content[:2] == b"PK"
    p = client.post("/v1/report", headers=H, json={"title": "T", "runs": runs, "format": "pdf"})
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    assert client.post("/v1/report", headers=H, json={"title": "T", "runs": []}).status_code == 422
