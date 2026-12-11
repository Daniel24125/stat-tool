"use client";

import { useState, useTransition } from "react";
import { calculatePower } from "@/app/power-actions";
import { Plot } from "@/components/plot";
import { Badge, Button, Card, CardBody, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui";
import type { PowerResult } from "@/lib/stats";

type Test = "two-sample" | "paired" | "one-sample" | "anova" | "regression" | "correlation" | "doe";
type Solve = "n" | "power" | "effect";

const TESTS: { value: Test; label: string; effect: string; hint: string }[] = [
  { value: "two-sample", label: "Two groups (independent t-test)", effect: "Cohen's d", hint: "Difference in means divided by the pooled SD" },
  { value: "paired", label: "Paired t-test", effect: "Cohen's d", hint: "Mean difference divided by the SD of the differences" },
  { value: "one-sample", label: "One-sample t-test", effect: "Cohen's d", hint: "Mean minus the reference value, divided by the SD" },
  { value: "anova", label: "One-way ANOVA", effect: "Cohen's f", hint: "SD of the group means divided by the within-group SD" },
  { value: "regression", label: "Multiple regression (overall F)", effect: "Cohen's f²", hint: "R² / (1 − R²)" },
  { value: "correlation", label: "Correlation", effect: "Pearson r", hint: "Expected correlation coefficient" },
  { value: "doe", label: "Factorial experiment (replication)", effect: "Effect in SDs", hint: "Smallest effect worth detecting, as a multiple of the run-to-run SD" },
];

const toNum = (s: string) => (s.trim() === "" || Number.isNaN(Number(s)) ? null : Number(s));

export function PowerCalculator() {
  const [test, setTest] = useState<Test>("two-sample");
  const [solve, setSolve] = useState<Solve>("n");
  const [v, setV] = useState({ n: "20", power: "0.8", effect: "0.5", alpha: "0.05", k: "3", predictors: "3", factors: "3", centres: "0", sigma: "" });
  const [alt, setAlt] = useState<"two-sided" | "larger" | "smaller">("two-sided");
  const [res, setRes] = useState<PowerResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV((s) => ({ ...s, [k]: e.target.value }));
  const meta = TESTS.find((t) => t.value === test)!;
  const isDoe = test === "doe";
  const solveFor: Solve = isDoe ? "n" : solve;

  function run() {
    setErr(null);
    start(async () => {
      const out = await calculatePower({
        test, alpha: toNum(v.alpha) ?? 0.05, alternative: alt,
        n: solveFor === "n" ? null : toNum(v.n), power: solveFor === "power" ? null : toNum(v.power), effect: solveFor === "effect" ? null : toNum(v.effect),
        k: toNum(v.k), predictors: toNum(v.predictors), factors: toNum(v.factors), centres: toNum(v.centres) ?? 0, sigma: toNum(v.sigma),
      });
      if (out.ok) setRes(out.result);
      else { setRes(null); setErr(out.error); }
    });
  }

  const twoSided = test === "two-sample" || test === "paired" || test === "one-sample" || test === "correlation";

  return (
    <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
      <Card>
        <CardHeader><CardTitle>Inputs</CardTitle></CardHeader>
        <CardBody className="space-y-4">
          <div>
            <Label htmlFor="pw-test">Analysis</Label>
            <Select id="pw-test" className="w-full" value={test} onChange={(e) => { setTest(e.target.value as Test); setRes(null); setErr(null); }}>
              {TESTS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
            </Select>
          </div>
          {!isDoe && (
            <div>
              <Label htmlFor="pw-solve">Solve for</Label>
              <Select id="pw-solve" className="w-full" value={solve} onChange={(e) => setSolve(e.target.value as Solve)}>
                <option value="n">Sample size</option>
                <option value="power">Power</option>
                <option value="effect">Detectable effect size</option>
              </Select>
            </div>
          )}
          {test === "anova" && <Field label="Number of groups" value={v.k} onChange={set("k")} />}
          {test === "regression" && <Field label="Number of predictors" value={v.predictors} onChange={set("predictors")} />}
          {isDoe && <Field label="Number of factors (2-level)" value={v.factors} onChange={set("factors")} />}
          {solveFor !== "effect" && <Field label={`Effect size (${meta.effect})`} hint={meta.hint} value={v.effect} onChange={set("effect")} />}
          {solveFor !== "n" && <Field label={test === "anova" || test === "regression" ? "Total sample size" : test === "two-sample" ? "Sample size per group" : "Sample size"} value={v.n} onChange={set("n")} />}
          {solveFor !== "power" && <Field label="Target power" hint="0.8 is the usual minimum" value={v.power} onChange={set("power")} />}
          <Field label="Significance level (α)" value={v.alpha} onChange={set("alpha")} />
          {isDoe && <Field label="Centre points" value={v.centres} onChange={set("centres")} />}
          {isDoe && <Field label="Run-to-run SD (optional)" hint="Gives the detectable effect in your units" value={v.sigma} onChange={set("sigma")} />}
          {twoSided && (
            <div>
              <Label htmlFor="pw-alt">Alternative</Label>
              <Select id="pw-alt" className="w-full" value={alt} onChange={(e) => setAlt(e.target.value as typeof alt)}>
                <option value="two-sided">Two-sided</option>
                <option value="larger">One-sided (larger)</option>
                <option value="smaller">One-sided (smaller)</option>
              </Select>
            </div>
          )}
          <Button className="w-full" onClick={run} disabled={pending}>{pending ? "Calculating…" : "Calculate"}</Button>
        </CardBody>
      </Card>

      <div className="space-y-4">
        {err && <Card className="border-red-200"><CardBody className="text-sm text-red-700" role="alert">{err}</CardBody></Card>}
        {!res && !err && <Card><CardBody className="text-sm text-slate-500">Choose an analysis, fill in what you know and press Calculate.</CardBody></Card>}
        {res && <Result r={res} />}
      </div>
    </div>
  );
}

function Field({ label, hint, value, onChange }: { label: string; hint?: string; value: string; onChange: (e: React.ChangeEvent<HTMLInputElement>) => void }) {
  return (
    <div>
      <Label>{label}</Label>
      <Input inputMode="decimal" value={value} onChange={onChange} />
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

function Result({ r }: { r: PowerResult }) {
  if (r.test === "doe") {
    return (
      <Card>
        <CardHeader><CardTitle>{r.design}</CardTitle></CardHeader>
        <CardBody className="space-y-3 text-sm">
          <p className="text-2xl font-semibold">{r.replicates} replicate{r.replicates === 1 ? "" : "s"} · {r.runs} runs</p>
          <p>Reaches {pct(r.power)} power to detect an effect of {r.effect_sd} SD with {r.error_df} pure-error degrees of freedom.</p>
          {r.detectable_effect != null && <p>That is an effect of {r.detectable_effect.toPrecision(3)} in your response units.</p>}
          {r.note && <p className="text-slate-500">{r.note}</p>}
        </CardBody>
      </Card>
    );
  }
  const headline = r.solved === "n" ? `${r.n} ${r.n_label}` : r.solved === "power" ? `Power ${pct(r.power)}` : `${r.effect_name} ${r.effect.toFixed(3)}`;
  const conv = Object.values(r.conventions)[0] ?? {};
  const label = (x: number) => {
    const a = Math.abs(x);
    const [s, m, l] = [conv.small, conv.medium, conv.large];
    return a < s ? "below small" : a < m ? "small" : a < l ? "medium" : "large";
  };
  return (
    <>
      <Card>
        <CardHeader><CardTitle>Result</CardTitle></CardHeader>
        <CardBody className="space-y-2 text-sm">
          <p className="text-3xl font-semibold">{headline}</p>
          {r.solved === "n" && r.n_total !== r.n && <p>{r.n_total} in total.</p>}
          <p className="flex flex-wrap items-center gap-2">
            Power {pct(r.power)} · {r.effect_name} {r.effect.toFixed(3)} <Badge tone="slate">{label(r.effect)} effect</Badge> · α = {r.alpha}
          </p>
          {r.power < 0.8 && <p className="text-amber-700">Power below 80% means a real effect of this size is more likely than not to be missed.</p>}
        </CardBody>
      </Card>
      <Card>
        <CardHeader><CardTitle>Power by sample size ({r.effect_name} = {r.curve_effect.toFixed(2)})</CardTitle></CardHeader>
        <CardBody>
          <Plot name="power-curve" height={300}
            data={[
              { x: r.curve.map((p) => p.n), y: r.curve.map((p) => p.power), type: "scatter", mode: "lines", line: { width: 2.5 }, hovertemplate: "n = %{x}<br>power = %{y:.1%}<extra></extra>" },
              { x: [r.n], y: [r.power], type: "scatter", mode: "markers", marker: { size: 11, color: "#c2571a" }, hoverinfo: "skip" },
            ]}
            layout={{ xaxis: { title: { text: `Sample size (${r.n_label})` } }, yaxis: { title: { text: "Power" }, range: [0, 1], tickformat: ".0%" },
              shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 0.8, y1: 0.8, line: { dash: "dot", color: "#5b7083", width: 1 } }] }} />
        </CardBody>
      </Card>
    </>
  );
}
