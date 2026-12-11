"use client";

import { Lightbulb } from "lucide-react";
import { useMemo, useState, useTransition } from "react";
import { toast } from "sonner";
import { optimizeRun } from "@/app/design-actions";
import { Plot } from "@/components/plot";
import { Badge, Button, Card, CardBody, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui";
import { cn } from "@/lib/utils";
import { DataInfoLine, DecisionTrail, P, Summary, Table, Warnings, fmt, type DataInfo, type TrailStep } from "./common";
import { ResidualPlots } from "./residual-plots";
import { TrustVerdict, type Verdict } from "./verdict";

type Fac = { name: string; low: number; high: number; center: number; half_range: number; n_levels: number };
type Term = { term: string; kind: string; coef: number; se: number | null; t: number | null; p: number | null; ci_low: number | null; ci_high: number | null; effect: number | null; vif: number | null; aliased_with: string[]; significant: boolean };
type Row = { source: string; ss: number; df: number; ms: number | null; f: number | null; p: number | null; indent?: boolean };
type OptModel = { terms: number[][][]; coef: number[]; y_range: [number, number] };
type Stationary = { exists: boolean; coded?: number[]; actual?: number[]; predicted?: number; nature: string; inside_region?: boolean; eigenvalues: number[]; note?: string };
type Region = { lower: number[]; upper: number[]; radius: number };

export type DoeModel = {
  response: string; n: number; equation: string; terms: Term[]; anova: Row[]; verdict: Verdict; advice: string[]; notes: string[]; warnings: string[];
  fit: { r2: number | null; adj_r2: number | null; pred_r2: number | null; rmse: number | null; cv_pct: number | null; adequate_precision: number | null; df_resid: number; pure_error_df: number; mean: number };
  lack_of_fit: { testable: boolean; p?: number | null; f?: number | null; df?: number };
  curvature: { p: number | null; difference: number; mean_centre: number; mean_factorial: number; centre_runs: number } | null;
  lenth: { pse: number; me: number; sme: number; effects: { term: string; effect: number; active: boolean }[] } | null;
  half_normal: { labels: string[]; abs_effect: number[]; quantile: number[]; active: boolean[] } | null;
  used_lenth: boolean;
  diagnostics: {
    residuals?: { fitted: number[]; resid: number[]; studentized: number[]; cooks: number[]; rows: number[] };
    qq?: { theoretical: number[]; sample: number[] };
    outliers?: { row: number; studentized: number; cooks: number }[];
    influential?: { row: number; studentized: number; cooks: number }[];
    boxcox?: { lambda: number; ci: [number, number]; suggest: boolean; recommended: number | null; grid: number[]; loglik: number[] } | null;
  };
  observed_vs_predicted: { observed: number[]; predicted: number[]; loo: number[] | null; rows: number[] };
  stationary: Stationary | null;
  model_for_optimisation: OptModel;
  y_range: [number, number];
};

export type DoeResults = {
  responses: string[]; factors: Fac[]; factor_names: string[]; data_info: DataInfo; trail: TrailStep[]; warnings: string[]; summary: string; overall: "green" | "amber" | "red";
  design: { type: string; n_runs: number; n_factors: number; centre_points: number; pure_error_df: number; coded: number[][]; rows: number[] };
  model_used: string; models: Record<string, DoeModel>; region: Region;
};

const LEVEL_TONE = { green: "green", amber: "amber", red: "red" } as const;
const LEVEL_WORD = { green: "Trust: good", amber: "Trust: use with caution", red: "Trust: do not rely on this" } as const;

function predict(terms: number[][][], coef: number[], x: number[]) {
  let y = coef[0];
  terms.forEach((t, i) => {
    let v = 1;
    for (const [j, p] of t) v *= x[j] ** p;
    y += coef[i + 1] * v;
  });
  return y;
}

const sig3 = (v: number) => Number(v.toPrecision(4));

// ---------------------------------------------------------------- stat strip

function Stat({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: "ok" | "warn" | "bad" }) {
  return (
    <div className="rounded-[var(--radius-panel)] border border-rule bg-white px-4 py-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className={cn("text-xl font-medium tabular-nums", tone === "bad" && "text-red-700", tone === "warn" && "text-amber-700")}>{value}</p>
      {hint && <p className="text-[11px] leading-tight text-slate-400">{hint}</p>}
    </div>
  );
}

// ---------------------------------------------------------------- effects

function Effects({ m }: { m: DoeModel }) {
  const real = m.terms.filter((t) => t.kind !== "intercept");
  const haveT = real.every((t) => t.t !== null);
  const sorted = [...real].sort((a, b) => Math.abs(b.t ?? b.effect ?? b.coef) - Math.abs(a.t ?? a.effect ?? a.coef));
  const crit = m.fit.df_resid > 0 ? tCrit(m.fit.df_resid) : null;
  const hn = m.half_normal;
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader><CardTitle>{haveT ? "Pareto chart of effects (|t|)" : "Effects (absolute)"}</CardTitle></CardHeader>
        <CardBody>
          <Plot name={`${m.response}-pareto`} height={Math.max(240, 30 * sorted.length + 80)}
            data={[{ type: "bar", orientation: "h", y: sorted.map((t) => t.term).reverse(), x: sorted.map((t) => Math.abs(haveT ? (t.t as number) : (t.effect ?? t.coef))).reverse(),
                     marker: { color: sorted.map((t) => (t.significant ? "#0f6b68" : "#c3cbc8")).reverse() } }]}
            layout={{ margin: { l: 110 }, xaxis: { title: { text: haveT ? "|t-value|" : "|effect|" } },
                      shapes: crit && haveT ? [{ type: "line", x0: crit, x1: crit, yref: "paper", y0: 0, y1: 1, line: { color: "#c2571a", dash: "dash", width: 1.5 } }] : [] }} />
          <p className="mt-1 text-xs text-slate-400">{haveT && crit ? `Bars beyond the dashed line (t = ${fmt(crit, 2)}) are significant at 5%.` : "No degrees of freedom left for t-tests; use the half-normal plot."}</p>
        </CardBody>
      </Card>
      {hn ? (
        <Card>
          <CardHeader><CardTitle>Half-normal plot of effects</CardTitle></CardHeader>
          <CardBody>
            <Plot name={`${m.response}-half-normal`}
              data={[{ type: "scatter", mode: "text+markers", x: hn.abs_effect, y: hn.quantile, text: hn.labels.map((l, i) => (hn.active[i] ? l : "")), textposition: "top left",
                       marker: { size: 8, color: hn.active.map((a) => (a ? "#c2571a" : "#0f6b68")) } }]}
              layout={{ xaxis: { title: { text: "|effect|" } }, yaxis: { title: { text: "half-normal quantile" } },
                        shapes: m.lenth ? [{ type: "line", x0: m.lenth.me, x1: m.lenth.me, yref: "paper", y0: 0, y1: 1, line: { color: "#c2571a", dash: "dash", width: 1.5 } },
                                           { type: "line", x0: m.lenth.sme, x1: m.lenth.sme, yref: "paper", y0: 0, y1: 1, line: { color: "#8a3f7e", dash: "dot", width: 1.5 } }] : [] }} />
            <p className="mt-1 text-xs text-slate-400">
              Effects on the line through the bottom-left cluster are noise. Orange points stand out (Lenth margin of error {fmt(m.lenth?.me, 3)}, dashed; simultaneous {fmt(m.lenth?.sme, 3)}, dotted).
            </p>
          </CardBody>
        </Card>
      ) : (
        <Card>
          <CardHeader><CardTitle>Observed vs predicted</CardTitle></CardHeader>
          <CardBody><ObservedPredicted m={m} /></CardBody>
        </Card>
      )}
    </div>
  );
}

// two-sided 5% t critical value (Cornish-Fisher style approximation is enough for a chart guide line)
function tCrit(df: number) {
  const z = 1.959964;
  return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df ** 2);
}

function ObservedPredicted({ m }: { m: DoeModel }) {
  const o = m.observed_vs_predicted;
  const lo = Math.min(...o.observed, ...o.predicted), hi = Math.max(...o.observed, ...o.predicted);
  return (
    <>
      <Plot name={`${m.response}-observed-vs-predicted`}
        data={[{ type: "scatter", mode: "markers", name: "fitted", x: o.observed, y: o.predicted, text: o.rows.map((r) => `run row ${r + 1}`), marker: { size: 7, color: "#0f6b68" } },
               ...(o.loo ? [{ type: "scatter", mode: "markers", name: "predicted without that run", x: o.observed, y: o.loo, text: o.rows.map((r) => `run row ${r + 1}`), marker: { size: 6, symbol: "x", color: "#c2571a" } }] : []),
               { type: "scatter", mode: "lines", x: [lo, hi], y: [lo, hi], line: { color: "#94a3b8", dash: "dash" }, showlegend: false }]}
        layout={{ showlegend: true, legend: { orientation: "h", y: -0.25 }, xaxis: { title: { text: "observed" } }, yaxis: { title: { text: "predicted" } } }} />
      <p className="mt-1 text-xs text-slate-400">Crosses show each run predicted by a model that did not see it. If they drift far from the circles, the model will predict new runs poorly.</p>
    </>
  );
}

// ---------------------------------------------------------------- tables

function Coefficients({ m }: { m: DoeModel }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Model terms (coded units)</CardTitle>
        <p className="mt-0.5 break-words font-mono text-[11px] text-slate-500">{m.equation}</p>
      </CardHeader>
      <Table
        head={["Term", "Coefficient", "Effect (2×)", "SE", "t", "p", "95% CI", "VIF", "Confounded with"]}
        rows={m.terms.map((t) => [
          <span key="t" className="font-medium">{t.term}</span>, fmt(t.coef, 4), t.effect !== null ? fmt(t.effect, 4) : "—", fmt(t.se, 3), fmt(t.t, 2),
          t.kind === "intercept" ? "—" : <P key="p" p={t.p} sig={t.significant} />,
          t.ci_low !== null && t.ci_high !== null ? `[${fmt(t.ci_low, 3)}, ${fmt(t.ci_high, 3)}]` : "—",
          t.vif !== null ? <span key="v" className={t.vif > 10 ? "font-semibold text-red-700" : t.vif > 5 ? "text-amber-700" : ""}>{fmt(t.vif, 2)}</span> : "—",
          t.aliased_with.length ? <span key="a" className="text-xs text-amber-800">{t.aliased_with.join(", ")}</span> : "",
        ])}
      />
      <p className="px-5 pb-3 text-xs text-slate-400">Factors are coded −1 (low) to +1 (high), so coefficients are comparable. The effect of a factor is the change in response from low to high.</p>
    </Card>
  );
}

function Anova({ m }: { m: DoeModel }) {
  return (
    <Card>
      <CardHeader><CardTitle>Analysis of variance</CardTitle></CardHeader>
      <Table
        head={["Source", "Sum of squares", "df", "Mean square", "F", "p"]}
        rows={m.anova.map((r) => [
          <span key="s" className={cn(r.indent && "pl-4 text-slate-600", !r.indent && "font-medium")}>{r.source}</span>, fmt(r.ss, 4), r.df, fmt(r.ms, 4), fmt(r.f, 3), r.p !== null ? <P key="p" p={r.p} /> : "",
        ])}
      />
      {m.curvature && (
        <p className="border-t border-rule/70 px-5 py-3 text-sm text-slate-700">
          <b>Curvature test:</b> the centre points average {fmt(m.curvature.mean_centre, 4)} against {fmt(m.curvature.mean_factorial, 4)} for the factorial runs
          {m.curvature.p !== null ? <> (p = <P p={m.curvature.p} sig={m.curvature.p < 0.05} />)</> : " (too few centre runs to test)"}.
        </p>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- diagnostics

function Diagnostics({ m }: { m: DoeModel }) {
  const d = m.diagnostics;
  const res = d.residuals;
  const bc = d.boxcox;
  return (
    <div className="space-y-6">
      {res && d.qq && <ResidualPlots res={{ fitted: res.fitted, resid: res.studentized, qq_theoretical: d.qq.theoretical, qq_sample: d.qq.sample }} />}
      <div className="grid gap-6 lg:grid-cols-2">
        {res && (
          <Card>
            <CardHeader><CardTitle>Residuals in run order</CardTitle></CardHeader>
            <CardBody>
              <Plot name={`${m.response}-residuals-by-run`} height={260}
                data={[{ type: "scatter", mode: "lines+markers", x: res.rows.map((r) => r + 1), y: res.studentized, marker: { size: 6 }, line: { width: 1, color: "#c3cbc8" } }]}
                layout={{ xaxis: { title: { text: "row in the data file" } }, yaxis: { title: { text: "studentized residual" } } }} />
              <p className="mt-1 text-xs text-slate-400">A trend or drift here means something changed over the course of the experiment (equipment warming up, reagent ageing). Randomisation is meant to prevent this.</p>
            </CardBody>
          </Card>
        )}
        <Card>
          <CardHeader><CardTitle>Observed vs predicted</CardTitle></CardHeader>
          <CardBody><ObservedPredicted m={m} /></CardBody>
        </Card>
      </div>
      {bc && (
        <Card>
          <CardHeader><CardTitle>Do you need a transformation? (Box-Cox)</CardTitle></CardHeader>
          <CardBody className="grid gap-4 md:grid-cols-[1fr_320px]">
            <Plot name={`${m.response}-box-cox`} height={240}
              data={[{ type: "scatter", mode: "lines", x: bc.grid, y: bc.loglik, line: { color: "#0f6b68" } }]}
              layout={{ xaxis: { title: { text: "λ" } }, yaxis: { title: { text: "log-likelihood" } },
                        shapes: [{ type: "rect", x0: bc.ci[0], x1: bc.ci[1], yref: "paper", y0: 0, y1: 1, fillcolor: "#0f6b68", opacity: 0.1, line: { width: 0 } },
                                 { type: "line", x0: 1, x1: 1, yref: "paper", y0: 0, y1: 1, line: { color: "#c2571a", dash: "dash" } }] }} />
            <p className="text-sm text-slate-600">
              Best λ = {fmt(bc.lambda, 2)}; the shaded 95% interval runs from {fmt(bc.ci[0], 2)} to {fmt(bc.ci[1], 2)}.{" "}
              {bc.suggest ? <>It does not include 1 (no transformation, dashed line), so {bc.recommended === 0 ? "a log transformation" : `a power transformation (λ ≈ ${bc.recommended ?? fmt(bc.lambda, 1)})`} may improve the fit.</> : "It includes 1, so the response can be modelled as it is."}
            </p>
          </CardBody>
        </Card>
      )}
      {((d.outliers?.length ?? 0) > 0 || (d.influential?.length ?? 0) > 0) && (
        <Card>
          <CardHeader><CardTitle>Runs to check</CardTitle></CardHeader>
          <Table head={["Row in file", "Studentized residual", "Cook's distance"]}
            rows={[...(d.outliers ?? []), ...(d.influential ?? []).filter((i) => !d.outliers?.some((o) => o.row === i.row))].map((o) => [o.row + 1, fmt(o.studentized, 2), fmt(o.cooks, 2)])} />
        </Card>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- response surface

function SurfaceExplorer({ m, factors, region, points }: { m: DoeModel; factors: Fac[]; region: Region; points: number[][] }) {
  const k = factors.length;
  const [ix, setIx] = useState(0);
  const [iy, setIy] = useState(1);
  const [view, setView] = useState<"contour" | "surface">("contour");
  const [hold, setHold] = useState<number[]>(() => factors.map(() => 0));
  const opt = m.model_for_optimisation;

  const grid = useMemo(() => {
    const n = 36;
    const xs = Array.from({ length: n }, (_, i) => region.lower[ix] + ((region.upper[ix] - region.lower[ix]) * i) / (n - 1));
    const ys = Array.from({ length: n }, (_, i) => region.lower[iy] + ((region.upper[iy] - region.lower[iy]) * i) / (n - 1));
    const z = ys.map((y) => xs.map((x) => {
      const p = [...hold];
      p[ix] = x;
      p[iy] = y;
      return predict(opt.terms, opt.coef, p);
    }));
    const toA = (j: number, v: number) => factors[j].center + factors[j].half_range * v;
    return { x: xs.map((v) => toA(ix, v)), y: ys.map((v) => toA(iy, v)), z };
  }, [ix, iy, hold, opt, region, factors]);

  if (k < 2) return null;
  const fx = factors[ix], fy = factors[iy];
  const others = factors.map((f, j) => ({ f, j })).filter(({ j }) => j !== ix && j !== iy);
  const toA = (j: number, v: number) => factors[j].center + factors[j].half_range * v;
  const scale = [[0, "#eef6f5"], [0.5, "#5fa8a3"], [1, "#0b5452"]];
  const near = points.filter((p) => others.every(({ j }) => Math.abs(p[j] - hold[j]) < 0.35));
  const pairName = `${m.response}-${view}-${fx.name}-vs-${fy.name}`;

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle>Response surface for {m.response}</CardTitle>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Select aria-label="X axis factor" value={ix} onChange={(e) => { const v = Number(e.target.value); setIx(v); if (v === iy) setIy((iy + 1) % k); }} className="h-8">
            {factors.map((f, j) => <option key={f.name} value={j}>{f.name}</option>)}
          </Select>
          <span className="text-slate-400">against</span>
          <Select aria-label="Y axis factor" value={iy} onChange={(e) => { const v = Number(e.target.value); setIy(v); if (v === ix) setIx((ix + 1) % k); }} className="h-8">
            {factors.map((f, j) => <option key={f.name} value={j}>{f.name}</option>)}
          </Select>
          <div role="group" aria-label="Plot type" className="ml-2 flex overflow-hidden rounded-[var(--radius-control)] border border-rule">
            {(["contour", "surface"] as const).map((v) => (
              <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={cn("px-3 py-1 text-xs", view === v ? "bg-brand-600 text-white" : "bg-white text-slate-600 hover:bg-paper")}>{v === "contour" ? "Contour" : "3D surface"}</button>
            ))}
          </div>
        </div>
      </CardHeader>
      <CardBody className="grid gap-5 lg:grid-cols-[1fr_240px]">
        <div>
          {view === "contour" ? (
            <Plot name={pairName} height={420}
              data={[{ type: "contour", x: grid.x, y: grid.y, z: grid.z, colorscale: scale, contours: { showlabels: true, labelfont: { size: 10 } }, line: { width: 0.8, color: "#13232a" }, colorbar: { title: { text: m.response } } },
                     { type: "scatter", mode: "markers", x: near.map((p) => toA(ix, p[ix])), y: near.map((p) => toA(iy, p[iy])), marker: { size: 6, color: "#ffffff", line: { color: "#13232a", width: 1 } }, name: "runs near this slice", hoverinfo: "skip" }]}
              layout={{ xaxis: { title: { text: fx.name } }, yaxis: { title: { text: fy.name } }, showlegend: false }} />
          ) : (
            <Plot name={pairName} height={420}
              data={[{ type: "surface", x: grid.x, y: grid.y, z: grid.z, colorscale: scale, showscale: false }]}
              layout={{ scene: { xaxis: { title: { text: fx.name } }, yaxis: { title: { text: fy.name } }, zaxis: { title: { text: m.response } } }, margin: { l: 0, r: 0, t: 10, b: 0 } }} />
          )}
          <p className="mt-1 text-xs text-slate-400">Predictions from the fitted model across the region you tested. White dots are experimental runs close to this slice.</p>
        </div>
        <div className="space-y-4">
          {others.length > 0 ? (
            <>
              <p className="text-xs font-medium text-slate-600">Hold the other factors at</p>
              {others.map(({ f, j }) => (
                <div key={f.name}>
                  <div className="flex justify-between text-xs"><label htmlFor={`h-${j}`}>{f.name}</label><span className="tabular-nums">{fmt(toA(j, hold[j]), 4)}</span></div>
                  <input id={`h-${j}`} type="range" min={region.lower[j]} max={region.upper[j]} step={0.05} value={hold[j]} className="w-full accent-brand-600"
                    onChange={(e) => setHold((h) => h.map((v, i) => (i === j ? Number(e.target.value) : v)))} />
                </div>
              ))}
              <Button variant="ghost" size="sm" onClick={() => setHold(m.stationary?.coded?.map((v, j) => Math.max(region.lower[j], Math.min(region.upper[j], v))) ?? factors.map(() => 0))}>
                {m.stationary?.exists ? "Set to the stationary point" : "Reset to the centre"}
              </Button>
            </>
          ) : <p className="text-xs text-slate-500">With two factors the plot shows everything.</p>}
        </div>
      </CardBody>
    </Card>
  );
}

function StationaryCard({ m, factors }: { m: DoeModel; factors: Fac[] }) {
  const s = m.stationary;
  if (!s) return null;
  if (!s.exists) return <Card><CardBody className="text-sm text-slate-700">{s.note}</CardBody></Card>;
  return (
    <Card>
      <CardHeader className="flex items-center gap-2"><CardTitle>Stationary point</CardTitle><Badge tone={s.nature.startsWith("saddle") ? "amber" : "blue"}>{s.nature}</Badge>{s.inside_region === false && <Badge tone="red">outside tested region</Badge>}</CardHeader>
      <Table head={["Factor", "Setting", "Coded"]} rows={factors.map((f, j) => [f.name, fmt(s.actual?.[j], 4), fmt(s.coded?.[j], 3)])} />
      <p className="px-5 py-3 text-sm text-slate-700">
        Predicted {m.response} at this point: <b>{fmt(s.predicted, 4)}</b>.{" "}
        {s.nature.startsWith("saddle") ? "A saddle has no single best setting: it rises in some directions and falls in others. Use the optimiser below to find the best trade-off within the region."
          : s.inside_region === false ? "This point is outside the region you tested, so the prediction is an extrapolation. Treat it as a direction to explore, not a result."
          : "This point lies inside the region you tested."}
      </p>
    </Card>
  );
}

// ---------------------------------------------------------------- optimisation

type Goal = { goal: "none" | "maximize" | "minimize" | "target"; low: string; high: string; target: string; weight: string };
type Solution = {
  desirability: number; coded: number[]; actual: number[]; on_boundary: boolean;
  predictions: Record<string, { predicted: number; ci: [number, number]; pi: [number, number]; desirability: number | null; goal: string | null }>;
};

function Optimiser({ r, projectId, runId }: { r: DoeResults; projectId: string; runId: string }) {
  const [goals, setGoals] = useState<Record<string, Goal>>(() => Object.fromEntries(r.responses.map((x) => [x, { goal: "none", low: "", high: "", target: "", weight: "1" }])));
  const [out, setOut] = useState<{ feasible: boolean; message?: string; solutions: Solution[] } | null>(null);
  const [pending, start] = useTransition();
  const set = (resp: string, patch: Partial<Goal>) => setGoals((g) => ({ ...g, [resp]: { ...g[resp], ...patch } }));
  const n = (s: string) => (s.trim() === "" ? undefined : Number(s));

  function run() {
    const payload = r.responses.map((resp) => ({
      response: resp, goal: goals[resp].goal, low: n(goals[resp].low), high: n(goals[resp].high), target: n(goals[resp].target), weight: n(goals[resp].weight) ?? 1,
    }));
    start(async () => {
      const res = await optimizeRun(projectId, runId, payload);
      if (res.ok) setOut(res.result as unknown as typeof out);
      else toast.error(res.error);
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Find the best settings</CardTitle>
        <p className="mt-0.5 text-xs text-slate-500">Set a goal for each response. Several goals are combined with desirability functions (Derringer and Suich). The search stays inside the region you tested.</p>
      </CardHeader>
      <CardBody className="space-y-4">
        {r.responses.map((resp) => {
          const g = goals[resp];
          const yr = r.models[resp].y_range;
          return (
            <div key={resp} className="grid items-end gap-3 sm:grid-cols-[140px_170px_repeat(3,90px)_70px]">
              <p className="pb-2 text-sm font-medium">{resp}</p>
              <div><Label>Goal</Label>
                <Select value={g.goal} onChange={(e) => set(resp, { goal: e.target.value as Goal["goal"] })} className="w-full">
                  <option value="none">No goal</option><option value="maximize">Maximise</option><option value="minimize">Minimise</option><option value="target">Hit a target</option>
                </Select>
              </div>
              {g.goal !== "none" && (<>
                <div><Label>{g.goal === "maximize" ? "Worst acceptable" : g.goal === "minimize" ? "Best (lowest)" : "Lowest ok"}</Label><Input type="number" placeholder={fmt(yr[0], 3)} value={g.low} onChange={(e) => set(resp, { low: e.target.value })} /></div>
                <div><Label>{g.goal === "maximize" ? "Good enough" : g.goal === "minimize" ? "Worst acceptable" : "Highest ok"}</Label><Input type="number" placeholder={fmt(yr[1], 3)} value={g.high} onChange={(e) => set(resp, { high: e.target.value })} /></div>
                {g.goal === "target" ? <div><Label>Target</Label><Input type="number" value={g.target} onChange={(e) => set(resp, { target: e.target.value })} /></div> : <span />}
                <div><Label>Weight</Label><Input type="number" min={0.1} max={10} step={0.1} value={g.weight} onChange={(e) => set(resp, { weight: e.target.value })} /></div>
              </>)}
            </div>
          );
        })}
        <Button onClick={run} disabled={pending || r.responses.every((x) => goals[x].goal === "none")}>{pending ? "Searching…" : "Find best settings"}</Button>

        {out && !out.feasible && <p className="rounded-[var(--radius-control)] bg-amber-50 px-3 py-2 text-sm text-amber-900">{out.message}</p>}
        {out?.feasible && (
          <div className="space-y-4">
            {out.solutions.map((s, i) => (
              <div key={i} className="rounded-[var(--radius-panel)] border border-rule">
                <div className="flex flex-wrap items-center gap-2 border-b border-rule/70 px-4 py-2.5">
                  <span className="font-serif text-lg">Option {i + 1}</span>
                  <Badge tone={s.desirability > 0.8 ? "green" : s.desirability > 0.5 ? "amber" : "red"}>overall desirability {fmt(s.desirability, 3)}</Badge>
                  {s.on_boundary && <Badge tone="amber">at the edge of the tested region</Badge>}
                </div>
                <div className="grid gap-0 md:grid-cols-2">
                  <Table head={["Factor", "Setting"]} rows={r.factors.map((f, j) => [f.name, <b key="v">{sig3(s.actual[j])}</b>])} />
                  <Table head={["Response", "Predicted", "95% interval for the mean", "95% interval for a new run"]}
                    rows={Object.entries(s.predictions).map(([name, p]) => [name, <b key="p">{fmt(p.predicted, 4)}</b>, `${fmt(p.ci[0], 4)} to ${fmt(p.ci[1], 4)}`, `${fmt(p.pi[0], 4)} to ${fmt(p.pi[1], 4)}`])} />
                </div>
              </div>
            ))}
            <p className="flex items-start gap-2 text-sm text-slate-600"><Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />Run 3 confirmation experiments at Option 1. If their results fall outside the &ldquo;new run&rdquo; interval, the model is not reliable there and you should not use it to decide.</p>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

// ---------------------------------------------------------------- page

export function DoeResult({ r, projectId, runId, canOptimize }: { r: DoeResults; projectId: string; runId: string; canOptimize: boolean }) {
  const [active, setActive] = useState(r.responses[0]);
  const m = r.models[active];
  const quad = m.terms.some((t) => t.kind === "quadratic");
  const f = m.fit;
  return (
    <div className="space-y-8">
      <Summary text={r.summary} />
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="blue">{r.design.type}</Badge>
        <Badge>{r.design.n_runs} runs</Badge><Badge>{r.design.n_factors} factors</Badge>
        {r.design.centre_points > 0 && <Badge>{r.design.centre_points} centre points</Badge>}
        <Badge>{r.model_used} model</Badge>
        <Badge tone={LEVEL_TONE[r.overall]}>{LEVEL_WORD[r.overall]}</Badge>
        <DataInfoLine info={r.data_info} />
      </div>
      <Warnings items={r.warnings} />
      <DecisionTrail steps={r.trail} title="How the analysis was set up" />

      {r.responses.length > 1 && (
        <div role="tablist" aria-label="Responses" className="flex flex-wrap gap-1 border-b border-rule">
          {r.responses.map((x) => (
            <button key={x} role="tab" aria-selected={active === x} onClick={() => setActive(x)}
              className={cn("-mb-px flex items-center gap-2 border-b-2 px-3 py-2 text-sm", active === x ? "border-brand-600 font-medium text-brand-700" : "border-transparent text-slate-500 hover:text-ink")}>
              {x}<span className={cn("h-2 w-2 rounded-full", r.models[x].verdict.level === "green" ? "bg-emerald-500" : r.models[x].verdict.level === "amber" ? "bg-amber-500" : "bg-red-500")} />
            </button>
          ))}
        </div>
      )}

      <section className="space-y-6" aria-label={`Results for ${m.response}`}>
        <TrustVerdict v={m.verdict} />
        {m.advice.length > 0 && (
          <Card>
            <CardHeader><CardTitle>What to do next</CardTitle></CardHeader>
            <CardBody><ul className="space-y-1.5 text-sm text-slate-700">{m.advice.map((a) => <li key={a} className="flex gap-2"><Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />{a}</li>)}</ul></CardBody>
          </Card>
        )}
        {m.notes.map((n) => <p key={n} className="max-w-[80ch] text-sm text-slate-600">{n}</p>)}

        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
          <Stat label="R²" value={fmt(f.r2, 3)} />
          <Stat label="Adjusted R²" value={fmt(f.adj_r2, 3)} tone={f.adj_r2 !== null && f.adj_r2 < 0.5 ? "bad" : undefined} />
          <Stat label="Predicted R²" value={fmt(f.pred_r2, 3)} hint="Within 0.2 of adjusted" tone={f.pred_r2 !== null && f.adj_r2 !== null && f.adj_r2 - f.pred_r2 > 0.2 ? "bad" : undefined} />
          <Stat label="Adequate precision" value={fmt(f.adequate_precision, 2)} hint="Above 4 is good" tone={f.adequate_precision !== null && f.adequate_precision < 4 ? "warn" : undefined} />
          <Stat label="RMSE" value={fmt(f.rmse, 4)} hint="Run-to-run noise" />
          <Stat label="CV" value={f.cv_pct !== null ? `${fmt(f.cv_pct, 2)}%` : "—"} hint="RMSE ÷ mean" />
          <Stat label="Residual df" value={String(f.df_resid)} tone={f.df_resid < 3 ? "bad" : undefined} />
          <Stat label="Pure error df" value={String(f.pure_error_df)} hint={f.pure_error_df ? "Enables lack of fit" : "No repeated runs"} />
        </div>

        <Effects m={m} />
        <Coefficients m={m} />
        <Anova m={m} />
        {quad && <StationaryCard m={m} factors={r.factors} />}
        <SurfaceExplorer key={m.response} m={m} factors={r.factors} region={r.region} points={r.design.coded} />
        <Diagnostics m={m} />
      </section>

      {canOptimize && r.responses.length > 0 && <Optimiser r={r} projectId={projectId} runId={runId} />}
    </div>
  );
}
