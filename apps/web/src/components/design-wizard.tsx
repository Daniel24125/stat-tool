"use client";

import { AlertTriangle, Check, Download, Loader2, RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { toast } from "sonner";
import { adviseDesign, previewDesign, saveDesign } from "@/app/design-actions";
import { DesignFacts, DesignTable } from "@/components/design-table";
import { Badge, Button, Card, CardBody, CardHeader, CardTitle, Input, Label } from "@/components/ui";
import { designCsv, downloadText, slug } from "@/lib/design-csv";
import type { Advice, DesignOption, GeneratedDesign } from "@/lib/doe-types";
import { cn } from "@/lib/utils";

type Goal = "screening" | "optimization" | "unsure";
type FactorRow = { name: string; low: string; high: string; units: string; min: string; max: string };

const GOALS: { key: Goal; title: string; text: string }[] = [
  { key: "screening", title: "Find which factors matter", text: "You have several candidate factors and want to know which ones change the result." },
  { key: "optimization", title: "Find the best settings", text: "You already know the important factors and want the combination that gives the best result." },
  { key: "unsure", title: "I'm not sure yet", text: "We'll plan a screening experiment first, then an optimisation on what it finds." },
];

const num = (s: string) => (s.trim() === "" || Number.isNaN(Number(s)) ? null : Number(s));
const newSeed = () => Math.floor(100000 + Math.random() * 900000);
const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

function Radio<T extends string | boolean>({ value, current, onPick, children }: { value: T; current: T | null | undefined; onPick: (v: T) => void; children: React.ReactNode }) {
  const on = current === value;
  return (
    <button type="button" role="radio" aria-checked={on} onClick={() => onPick(value)}
      className={cn("rounded-[var(--radius-control)] border px-3 py-1.5 text-sm", on ? "border-brand-600 bg-brand-50 text-brand-700" : "border-rule bg-white text-slate-600 hover:border-slate-400")}>
      {children}
    </button>
  );
}

export function DesignWizard({ projectId }: { projectId: string }) {
  // step 1: the situation
  const [nFactors, setNFactors] = useState("4");
  const [goal, setGoal] = useState<Goal>("unsure");
  const [budget, setBudget] = useState("");
  const [nResponses, setNResponses] = useState("1");
  const [canExceed, setCanExceed] = useState(true);
  const [curvature, setCurvature] = useState<boolean | null>(null);
  const [advice, setAdvice] = useState<Advice | null>(null);
  const [advising, setAdvising] = useState(false);

  // step 2: configure the chosen design
  const [chosen, setChosen] = useState<DesignOption | null>(null);
  const [factors, setFactors] = useState<FactorRow[]>([]);
  const [centres, setCentres] = useState("3");
  const [replicates, setReplicates] = useState("1");
  const [seed, setSeed] = useState(newSeed());
  const [responses, setResponses] = useState("Response");
  const [name, setName] = useState("");
  const [limits, setLimits] = useState(false);
  const [preview, setPreview] = useState<GeneratedDesign | null>(null);
  const [building, setBuilding] = useState(false);
  const [saving, startSave] = useTransition();
  const router = useRouter();

  async function recommend() {
    setAdvising(true);
    setChosen(null);
    setPreview(null);
    const r = await adviseDesign({
      nFactors: Number(nFactors), goal, budget: num(budget), nResponses: Number(nResponses) || 1,
      expectCurvature: goal === "screening" ? curvature : null, canExceedRange: canExceed,
    });
    setAdvising(false);
    if (!r.ok) return void toast.error(r.error);
    const a = r.advice as unknown as Advice;
    setAdvice(a);
    if (a.recommended) pick(a.recommended, Number(nFactors));
  }

  function pick(o: DesignOption, k: number) {
    setChosen(o);
    setPreview(null);
    setCentres(String(o.centre_points));
    setFactors((f) => Array.from({ length: k }, (_, i) => f[i] ?? { name: `Factor ${letters[i] ?? i + 1}`, low: "", high: "", units: "", min: "", max: "" }));
  }

  const edit = <K extends keyof FactorRow>(i: number, key: K, v: string) => {
    setFactors((f) => f.map((r, j) => (j === i ? { ...r, [key]: v } : r)));
    setPreview(null);
  };

  function spec() {
    if (!chosen) return null;
    const rows = factors.map((f) => ({ name: f.name.trim(), low: num(f.low), high: num(f.high), units: f.units.trim() || null, min: num(f.min), max: num(f.max) }));
    const bad = rows.find((r) => !r.name || r.low === null || r.high === null);
    if (bad) { toast.error(`Fill in a name, low and high level for ${bad.name || "every factor"}.`); return null; }
    return {
      design: chosen.key, factors: rows, centres: Number(centres) || 0, replicates: Number(replicates) || 1, seed,
      minResolution: chosen.min_resolution, nRuns: chosen.key === "dopt" ? chosen.runs : null, model: chosen.key === "dopt" ? chosen.model : null,
    };
  }

  async function build() {
    const s = spec();
    if (!s) return;
    setBuilding(true);
    const r = await previewDesign(s);
    setBuilding(false);
    if (!r.ok) return void toast.error(r.error);
    setPreview(r.design as unknown as GeneratedDesign);
  }

  function save() {
    const s = spec();
    if (!s) return;
    const resp = responses.split(",").map((x) => x.trim()).filter(Boolean);
    startSave(async () => {
      const r = await saveDesign({ projectId, name: name.trim() || `${chosen?.name} (${nFactors} factors)`, goal, responses: resp, spec: s });
      if (r.ok) { toast.success("Experiment saved."); router.push(`/projects/${projectId}/designs/${r.designId}`); }
      else toast.error(r.error);
    });
  }

  const respList = responses.split(",").map((x) => x.trim()).filter(Boolean);

  return (
    <div className="space-y-10">
      {/* ------------------------------------------------ 1. situation */}
      <section aria-labelledby="s1">
        <h2 id="s1" className="font-serif text-2xl">Tell us about the experiment</h2>
        <div className="mt-4 grid gap-6 lg:grid-cols-[1fr_320px]">
          <div className="space-y-5">
            <div>
              <Label>What do you want to learn?</Label>
              <div role="radiogroup" className="grid gap-2 sm:grid-cols-3">
                {GOALS.map((g) => (
                  <button key={g.key} type="button" role="radio" aria-checked={goal === g.key} onClick={() => setGoal(g.key)}
                    className={cn("rounded-[var(--radius-panel)] border px-4 py-3 text-left", goal === g.key ? "border-brand-600 bg-brand-50/60" : "border-rule bg-white hover:border-slate-400")}>
                    <span className="block text-sm font-medium">{g.title}</span>
                    <span className="mt-1 block text-xs text-slate-500">{g.text}</span>
                  </button>
                ))}
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <Label htmlFor="nf">Number of factors</Label>
                <Input id="nf" type="number" min={2} max={40} value={nFactors} onChange={(e) => setNFactors(e.target.value)} />
                <p className="mt-1 text-xs text-slate-400">Things you will vary on purpose.</p>
              </div>
              <div>
                <Label htmlFor="bud">Most runs you can afford</Label>
                <Input id="bud" type="number" min={4} placeholder="No limit" value={budget} onChange={(e) => setBudget(e.target.value)} />
                <p className="mt-1 text-xs text-slate-400">Including centre points.</p>
              </div>
              <div>
                <Label htmlFor="nr">Responses you will measure</Label>
                <Input id="nr" type="number" min={1} max={20} value={nResponses} onChange={(e) => setNResponses(e.target.value)} />
              </div>
            </div>
            {goal !== "screening" && (
              <div>
                <Label>Can you run a factor beyond the low and high levels you choose?</Label>
                <div role="radiogroup" className="flex gap-2">
                  <Radio value={true} current={canExceed} onPick={setCanExceed}>Yes</Radio>
                  <Radio value={false} current={canExceed} onPick={setCanExceed}>No, those are hard limits</Radio>
                </div>
                <p className="mt-1 text-xs text-slate-400">Some designs push factors past their range to learn about curvature.</p>
              </div>
            )}
            {goal === "screening" && (
              <div>
                <Label>Do you expect the response to curve (rise then fall) within the range?</Label>
                <div role="radiogroup" className="flex gap-2">
                  <Radio value={true} current={curvature} onPick={setCurvature}>Probably</Radio>
                  <Radio value={false} current={curvature} onPick={setCurvature}>Probably not</Radio>
                </div>
              </div>
            )}
            <Button onClick={recommend} disabled={advising || !Number(nFactors)}>
              {advising ? <><Loader2 className="h-4 w-4 animate-spin" /> Working it out…</> : advice ? <><RefreshCw className="h-4 w-4" /> Update recommendation</> : "Recommend a design"}
            </Button>
          </div>
          <aside className="rounded-[var(--radius-panel)] border border-rule bg-white p-4 text-sm text-slate-600">
            <p className="font-medium text-ink">How this works</p>
            <p className="mt-1">The recommendation weighs your goal, the number of factors and your run budget. Each option lists the runs it needs and the degrees of freedom it leaves for judging the results, so you can see what you are paying for.</p>
          </aside>
        </div>
      </section>

      {/* ------------------------------------------------ recommendation */}
      {advice && (
        <section aria-labelledby="s2">
          <h2 id="s2" className="font-serif text-2xl">Recommended designs</h2>
          {advice.reasoning.length > 0 && <ul className="mt-3 max-w-[75ch] space-y-1 text-sm text-slate-700">{advice.reasoning.map((r) => <li key={r}>{r}</li>)}</ul>}
          {advice.warnings.length > 0 && (
            <Card className="mt-3 border-amber-200 bg-amber-50/50">
              <CardBody className="space-y-1 text-sm text-amber-900">
                {advice.warnings.map((w) => <p key={w} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {w}</p>)}
              </CardBody>
            </Card>
          )}
          {advice.options.length === 0 && <p className="mt-4 text-sm text-slate-600">No design matches these settings. Try fewer factors or a larger budget.</p>}
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {advice.options.map((o) => {
              const on = chosen === o;
              return (
                <button key={`${o.key}-${o.name}-${o.runs}`} type="button" onClick={() => pick(o, advice.n_factors)} aria-pressed={on}
                  className={cn("rounded-[var(--radius-panel)] border bg-white p-4 text-left transition", on ? "border-brand-600 ring-1 ring-brand-600" : "border-rule hover:border-slate-400", !o.fits_budget && "opacity-70")}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{o.name}</span>
                    {o.variant && <Badge>{o.variant}</Badge>}
                    {o.recommended && <Badge tone="green">recommended</Badge>}
                    {!o.fits_budget && <Badge tone="amber">over budget</Badge>}
                    {on && <Check className="ml-auto h-4 w-4 text-brand-600" />}
                  </div>
                  <p className="mt-1 text-sm text-slate-600">{o.why}</p>
                  <dl className="mt-3 grid grid-cols-4 gap-2 text-xs">
                    <div><dt className="text-slate-500">Runs</dt><dd className="text-base font-medium tabular-nums">{o.runs}</dd></div>
                    <div><dt className="text-slate-500">Terms</dt><dd className="text-base font-medium tabular-nums">{o.model_terms}</dd></div>
                    <div><dt className="text-slate-500">Residual df</dt><dd className="text-base font-medium tabular-nums">{o.residual_df}</dd></div>
                    <div><dt className="text-slate-500">Pure error df</dt><dd className="text-base font-medium tabular-nums">{o.pure_error_df}</dd></div>
                  </dl>
                  {(o.resolution || o.flags.length > 0) && (
                    <p className="mt-2 text-xs text-slate-500">{o.resolution && o.resolution !== "full" ? `Resolution ${o.resolution}. ` : ""}{o.flags.length > 0 && <span className="text-amber-700">Note: {o.flags.join("; ")}.</span>}</p>
                  )}
                </button>
              );
            })}
          </div>
          {advice.sequence.length > 0 && (
            <div className="mt-6 max-w-[75ch]">
              <h3 className="text-sm font-semibold">Suggested plan</h3>
              <ul className="mt-1 space-y-1 text-sm text-slate-600">{advice.sequence.map((s) => <li key={s}>{s}</li>)}</ul>
            </div>
          )}
        </section>
      )}

      {/* ------------------------------------------------ 3. configure */}
      {chosen && (
        <section aria-labelledby="s3">
          <h2 id="s3" className="font-serif text-2xl">Set the levels for {chosen.name}</h2>
          <p className="mt-1 max-w-[70ch] text-sm text-slate-500">Choose a low and a high level for each factor, in the units you will actually set. Names are used as column names later, so keep them short.</p>
          <Card className="mt-4">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-slate-500">
                  <tr><th className="px-4 py-2 font-medium">Factor</th><th className="px-2 py-2 font-medium">Low</th><th className="px-2 py-2 font-medium">High</th><th className="px-2 py-2 font-medium">Units</th>
                    {limits && <><th className="px-2 py-2 font-medium">Hard minimum</th><th className="px-2 py-2 font-medium">Hard maximum</th></>}</tr>
                </thead>
                <tbody className="divide-y divide-rule/60">
                  {factors.map((f, i) => (
                    <tr key={i}>
                      <td className="px-4 py-2"><Input aria-label={`Name of factor ${i + 1}`} value={f.name} onChange={(e) => edit(i, "name", e.target.value)} maxLength={60} /></td>
                      <td className="px-2 py-2"><Input aria-label={`Low level of ${f.name}`} type="number" value={f.low} onChange={(e) => edit(i, "low", e.target.value)} className="w-24" /></td>
                      <td className="px-2 py-2"><Input aria-label={`High level of ${f.name}`} type="number" value={f.high} onChange={(e) => edit(i, "high", e.target.value)} className="w-24" /></td>
                      <td className="px-2 py-2"><Input aria-label={`Units of ${f.name}`} value={f.units} onChange={(e) => edit(i, "units", e.target.value)} className="w-20" maxLength={20} /></td>
                      {limits && <>
                        <td className="px-2 py-2"><Input aria-label={`Hard minimum of ${f.name}`} type="number" value={f.min} onChange={(e) => edit(i, "min", e.target.value)} className="w-24" /></td>
                        <td className="px-2 py-2"><Input aria-label={`Hard maximum of ${f.name}`} type="number" value={f.max} onChange={(e) => edit(i, "max", e.target.value)} className="w-24" /></td>
                      </>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <CardBody className="border-t border-rule/70">
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-brand-600" checked={limits} onChange={(e) => { setLimits(e.target.checked); setPreview(null); }} /> My factors have hard limits (warn me if the design goes past them)</label>
            </CardBody>
          </Card>

          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            {chosen.key !== "dopt" && (
              <div>
                <Label htmlFor="cp">Centre points</Label>
                <Input id="cp" type="number" min={0} max={12} value={centres} onChange={(e) => { setCentres(e.target.value); setPreview(null); }} />
                <p className="mt-1 text-xs text-slate-400">Repeated runs at the middle give pure error and test for curvature.</p>
              </div>
            )}
            {["full", "frac", "pb"].includes(chosen.key) && (
              <div>
                <Label htmlFor="rep">Replicates of the whole design</Label>
                <Input id="rep" type="number" min={1} max={6} value={replicates} onChange={(e) => { setReplicates(e.target.value); setPreview(null); }} />
              </div>
            )}
            <div>
              <Label htmlFor="seed">Randomisation seed</Label>
              <div className="flex gap-2">
                <Input id="seed" type="number" value={seed} onChange={(e) => { setSeed(Number(e.target.value) || 0); setPreview(null); }} />
                <Button variant="secondary" size="icon" aria-label="New random order" onClick={() => { setSeed(newSeed()); setPreview(null); }}><RefreshCw className="h-4 w-4" /></Button>
              </div>
              <p className="mt-1 text-xs text-slate-400">The same seed always gives the same run order.</p>
            </div>
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div><Label htmlFor="rn">Experiment name</Label><Input id="rn" value={name} onChange={(e) => setName(e.target.value)} placeholder={`${chosen.name} (${nFactors} factors)`} maxLength={120} /></div>
            <div><Label htmlFor="resp">Response(s) you will measure, separated by commas</Label><Input id="resp" value={responses} onChange={(e) => setResponses(e.target.value)} placeholder="Yield, Purity" /></div>
          </div>
          <div className="mt-5"><Button onClick={build} disabled={building}>{building ? <><Loader2 className="h-4 w-4 animate-spin" /> Building…</> : "Preview the runs"}</Button></div>
        </section>
      )}

      {/* ------------------------------------------------ preview */}
      {preview && (
        <section aria-labelledby="s4">
          <h2 id="s4" className="font-serif text-2xl">Your {preview.n_runs} runs</h2>
          {preview.warnings.length > 0 && (
            <Card className="mt-3 border-amber-200 bg-amber-50/50">
              <CardBody className="space-y-1 text-sm text-amber-900">{preview.warnings.map((w) => <p key={w} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {w}</p>)}</CardBody>
            </Card>
          )}
          <div className="mt-4 grid gap-6 lg:grid-cols-[1fr_340px]">
            <DesignTable d={preview} />
            <Card className="self-start">
              <CardHeader><CardTitle>What this design gives you</CardTitle></CardHeader>
              <CardBody><DesignFacts d={preview} /></CardBody>
            </Card>
          </div>
          {preview.alias.length > 0 && (
            <div className="mt-4">
              <h3 className="text-sm font-semibold">Confounded terms</h3>
              <p className="text-xs text-slate-500">Terms in the same row cannot be told apart in this design; their effects add together.</p>
              <ul className="mt-2 grid gap-1 text-xs text-slate-700 sm:grid-cols-2">{preview.alias.slice(0, 12).map((a, i) => <li key={i} className="rounded bg-white px-2 py-1 ring-1 ring-rule">{a.terms.join("  =  ")}</li>)}</ul>
            </div>
          )}
          {preview.notes.map((n) => <p key={n} className="mt-3 text-sm text-slate-600">{n}</p>)}
          <div className="mt-6 flex flex-wrap gap-2">
            <Button onClick={save} disabled={saving || respList.length === 0}>{saving ? "Saving…" : "Save experiment"}</Button>
            <Button variant="secondary" onClick={() => downloadText(`${slug(name || chosen?.name || "design")}.csv`, designCsv(preview, respList.length ? respList : ["Response"]))}><Download className="h-4 w-4" /> Download run sheet</Button>
          </div>
        </section>
      )}
    </div>
  );
}
