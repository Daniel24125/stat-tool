import os

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

os.environ["INTERNAL_API_KEY"] = "test-key"

from app.main import app  # noqa: E402

client = TestClient(app)
HEADERS = {"X-Internal-Key": "test-key"}


def make_csv() -> bytes:
    rng = np.random.default_rng(0)
    n = 60
    df = pd.DataFrame(
        {
            "id": range(1, n + 1),
            "treatment": np.repeat(["A", "B", "C"], n // 3),
            "temp": np.tile([20, 30], n // 2),
            "yield": rng.normal(50, 5, n),
            "skewed": rng.exponential(2, n),
            "counts": np.arange(n) ** 2,  # unique integers, but a measurement, not an ID
        }
    )
    df.loc[3, "yield"] = None
    return df.to_csv(index=False).encode()


def test_requires_key():
    r = client.post("/v1/profile", files={"file": ("d.csv", make_csv(), "text/csv")})
    assert r.status_code == 401


def test_profile_kinds_and_normality():
    r = client.post("/v1/profile", files={"file": ("d.csv", make_csv(), "text/csv")}, headers=HEADERS)
    assert r.status_code == 200, r.text
    body = r.json()
    kinds = {c["name"]: c["kind"] for c in body["columns"]}
    assert kinds == {"id": "identifier", "treatment": "categorical", "temp": "binary", "yield": "numeric", "skewed": "numeric", "counts": "numeric"}
    cols = {c["name"]: c for c in body["columns"]}
    assert cols["yield"]["missing"] == 1
    assert cols["yield"]["numeric"]["normality"]["test"] == "Shapiro-Wilk"
    assert cols["skewed"]["numeric"]["normality"]["normal"] is False
    assert body["correlation"]["method"] == "spearman"
    assert body["complete_rows"] == 59


def test_bad_file():
    r = client.post("/v1/profile", files={"file": ("d.pdf", b"x", "application/pdf")}, headers=HEADERS)
    assert r.status_code == 422


def test_ingest_roundtrip_csv_and_xlsx():
    import base64
    import io

    csv = make_csv()
    original = pd.read_csv(io.BytesIO(csv))
    xbuf = io.BytesIO()
    original.to_excel(xbuf, index=False)
    for name, content in (("d.csv", csv), ("d.xlsx", xbuf.getvalue())):
        r = client.post("/v1/ingest", files={"file": (name, content, "application/octet-stream")}, headers=HEADERS)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["profile"]["n_rows"] == len(original)
        table = base64.b64decode(body["table"])
        back = pd.read_parquet(io.BytesIO(table))
        assert list(back.columns) == list(original.columns)
        assert len(back) == len(original)
        assert back["yield"].isna().sum() == 1
        # the stored table works as analysis input
        spec = '{"type": "correlation", "params": {"columns": ["yield", "skewed"]}, "exclude_rows": []}'
        a = client.post("/v1/analyze", files={"file": ("data.parquet", table, "application/octet-stream")}, data={"spec": spec}, headers=HEADERS)
        assert a.status_code == 200, a.text


def test_ingest_bad_file():
    r = client.post("/v1/ingest", files={"file": ("d.pdf", b"x", "application/pdf")}, headers=HEADERS)
    assert r.status_code == 422
