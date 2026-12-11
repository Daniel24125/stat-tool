"""StatTool statistics service.

Only the Next.js server calls this service. Requests carry a shared secret in
the X-Internal-Key header; end users never talk to it directly.
"""

from __future__ import annotations

import base64
import hmac
import io
import logging
import os
import platform

import numpy as np
from importlib.metadata import PackageNotFoundError, version

from typing import Any, Literal

from fastapi import Depends, Response, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError

log = logging.getLogger("stats")

from .common import AnalysisError
from .compare import compare
from .correlation import correlation
from .doe_analysis import analyze_doe, optimise
from .doe_designs import advise, generate
from .io import DataReadError, read_table
from .methods import citations, methods_paragraph
from .multivariate import cluster, pca, pls
from .outliers import detect
from .power import run_power
from .profiling import profile
from .regression import regression
from .report import build_model, to_docx, to_pdf

MAX_UPLOAD_BYTES = 50 * 1024 * 1024

app = FastAPI(title="StatTool stats service", version="0.1.0")


def require_internal_key(x_internal_key: str = Header(default="")) -> None:
    expected = os.environ.get("INTERNAL_API_KEY", "")
    if not expected:
        raise HTTPException(500, "INTERNAL_API_KEY is not configured on the stats service.")
    if not hmac.compare_digest(x_internal_key, expected):
        raise HTTPException(401, "Invalid internal key.")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/v1/meta/versions", dependencies=[Depends(require_internal_key)])
def versions() -> dict:
    libs = {}
    for pkg in ["numpy", "pandas", "scipy", "statsmodels", "scikit-learn", "pingouin", "scikit-posthocs", "pyDOE3", "pyod"]:
        try:
            libs[pkg] = version(pkg)
        except PackageNotFoundError:
            pass
    return {"python": platform.python_version(), "libraries": libs}


class MethodsIn(BaseModel):
    runs: list[dict[str, Any]] = Field(max_length=200)
    alpha: float = Field(default=0.05, gt=0, lt=1)


@app.get("/v1/meta/citations", dependencies=[Depends(require_internal_key)])
def meta_citations() -> dict:
    return citations()


@app.post("/v1/meta/methods", dependencies=[Depends(require_internal_key)])
def meta_methods(body: MethodsIn) -> dict:
    return methods_paragraph(body.runs, body.alpha)


class ReportIn(BaseModel):
    title: str = Field(max_length=200)
    project: str = Field(default="", max_length=200)
    format: Literal["docx", "pdf"] = "docx"
    runs: list[dict[str, Any]] = Field(min_length=1, max_length=50)
    alpha: float = Field(default=0.05, gt=0, lt=1)


_MIME = {"docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "pdf": "application/pdf"}


@app.post("/v1/report", dependencies=[Depends(require_internal_key)])
def report(body: ReportIn) -> Response:
    model = build_model(body.title, body.project, body.runs, body.alpha)
    data = to_docx(model) if body.format == "docx" else to_pdf(model)
    return Response(content=data, media_type=_MIME[body.format])


class PowerIn(BaseModel):
    test: Literal["two-sample", "paired", "one-sample", "anova", "regression", "correlation", "doe"]
    n: float | None = Field(default=None, gt=1, le=1_000_000)
    power: float | None = None
    effect: float | None = None
    alpha: float = 0.05
    alternative: Literal["two-sided", "larger", "smaller"] = "two-sided"
    k: int | None = Field(default=None, ge=2, le=50)
    predictors: int | None = Field(default=None, ge=1, le=100)
    factors: int | None = Field(default=None, ge=2, le=10)
    centres: int = Field(default=0, ge=0, le=12)
    sigma: float | None = Field(default=None, gt=0)


@app.post("/v1/power", dependencies=[Depends(require_internal_key)])
async def power_endpoint(body: PowerIn) -> dict:
    spec = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        return await run_in_threadpool(run_power, spec)
    except AnalysisError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(422, f"Power could not be computed for these inputs ({exc}).") from exc


async def _load(file: UploadFile):
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 50 MB.")
    try:
        return read_table(content, file.filename or "data.csv")
    except DataReadError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/v1/profile", dependencies=[Depends(require_internal_key)])
async def profile_endpoint(file: UploadFile = File(...)) -> dict:
    return profile(await _load(file))


@app.post("/v1/ingest", dependencies=[Depends(require_internal_key)])
async def ingest_endpoint(file: UploadFile = File(...)) -> dict:
    """Parse an uploaded file once: return its profile and the parsed table as base64 Parquet.

    The web app stores the table and sends it back to /v1/analyze as data.parquet,
    so the original file never has to be kept.
    """
    df = await _load(file)
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    return {"profile": profile(df), "table": base64.b64encode(buf.getvalue()).decode("ascii")}


class Spec(BaseModel):
    type: Literal["outliers", "compare", "regression", "correlation", "pca", "pls", "cluster", "doe"]
    params: dict[str, Any] = {}
    exclude_rows: list[int] = []


ANALYSES = {
    "outliers": lambda df, p, ex: detect(df, p.get("columns", []), p.get("group_by"), p.get("method", "auto"), ex),
    "compare": lambda df, p, ex: compare(df, p.get("response", ""), p.get("factors", []), p.get("subject"), ex),
    "regression": lambda df, p, ex: regression(df, p.get("response", ""), p.get("predictors", []), p.get("categorical", []),
                                               p.get("family", "auto"), p.get("random_effect"), ex),
    "correlation": lambda df, p, ex: correlation(df, p.get("columns", []), p.get("method", "auto"), ex),
    "pca": lambda df, p, ex: pca(df, p.get("columns", []), p.get("scaling", "auto"), p.get("n_components"), p.get("color_by"), ex),
    "pls": lambda df, p, ex: pls(df, p.get("predictors", []), p.get("responses"), p.get("class_column"), p.get("n_components"), 100, ex),
    "doe": lambda df, p, ex: analyze_doe(df, p.get("responses", []), p.get("factors", []), p.get("model", "auto"), p.get("reduce"), p.get("levels"), ex),
    "cluster": lambda df, p, ex: cluster(df, p.get("columns", []), p.get("method", "auto"), p.get("k"), p.get("compare_with"), ex),
}


@app.post("/v1/analyze", dependencies=[Depends(require_internal_key)])
async def analyze(file: UploadFile = File(...), spec: str = Form(...)) -> dict:
    try:
        s = Spec.model_validate_json(spec)
    except ValidationError as exc:
        raise HTTPException(422, f"Invalid analysis spec: {exc.errors()[0]['msg']}") from exc
    df = await _load(file)
    try:
        # CPU-bound work off the event loop so /health stays responsive.
        return await run_in_threadpool(ANALYSES[s.type], df, s.params, s.exclude_rows)
    except AnalysisError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (ValueError, ArithmeticError, np.linalg.LinAlgError, KeyError, IndexError) as exc:
        # numerical failure inside a fitting routine: report it as a data problem, not a crash
        log.exception("analysis %s failed", s.type)
        raise HTTPException(422, f"The {s.type.upper()} analysis could not be computed on this data ({type(exc).__name__}: {exc}). "
                                 "This usually means too few rows, a constant or perfectly collinear column, or a design too small for the model. "
                                 "Check the selected columns and the number of complete rows.") from exc


# ---------------------------------------------------------------- design of experiments

class AdviseIn(BaseModel):
    n_factors: int = Field(ge=2, le=40)
    goal: Literal["screening", "optimization", "unsure"] = "unsure"
    budget: int | None = Field(default=None, ge=4, le=2000)
    n_responses: int = Field(default=1, ge=1, le=20)
    expect_curvature: bool | None = None
    can_exceed_range: bool = True


class FactorIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    low: float
    high: float
    units: str | None = Field(default=None, max_length=20)
    min: float | None = None
    max: float | None = None


class GenerateIn(BaseModel):
    design: Literal["full", "frac", "pb", "ccc", "ccf", "cci", "bbd", "dopt"]
    factors: list[FactorIn] = Field(min_length=2, max_length=40)
    centres: int = Field(default=3, ge=0, le=12)
    replicates: int = Field(default=1, ge=1, le=6)
    seed: int | None = None
    randomize: bool = True
    min_resolution: int | None = Field(default=None, ge=3, le=5)
    n_runs: int | None = Field(default=None, ge=4, le=500)
    model: Literal["main", "interaction", "quadratic"] | None = None


class OptimizeIn(BaseModel):
    models: dict[str, dict[str, Any]]
    goals: list[dict[str, Any]]
    factors: list[dict[str, Any]]
    region: dict[str, Any]


@app.post("/v1/doe/advise", dependencies=[Depends(require_internal_key)])
async def doe_advise(body: AdviseIn) -> dict:
    try:
        return await run_in_threadpool(lambda: advise(**body.model_dump()))
    except AnalysisError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/v1/doe/generate", dependencies=[Depends(require_internal_key)])
async def doe_generate(body: GenerateIn) -> dict:
    b = body.model_dump()
    design = b.pop("design")
    factors = [{k: v for k, v in f.items() if v is not None} for f in b.pop("factors")]
    opts = {k: b.pop(k) for k in ("min_resolution", "n_runs", "model") if b.get(k) is not None}
    b.pop("min_resolution", None), b.pop("n_runs", None), b.pop("model", None)
    try:
        return await run_in_threadpool(lambda: generate(design, factors, **b, **opts))
    except AnalysisError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/v1/doe/optimize", dependencies=[Depends(require_internal_key)])
async def doe_optimize(body: OptimizeIn) -> dict:
    try:
        return await run_in_threadpool(lambda: optimise(body.models, body.goals, body.factors, body.region))
    except AnalysisError as exc:
        raise HTTPException(422, str(exc)) from exc
