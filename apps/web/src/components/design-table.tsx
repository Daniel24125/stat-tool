import { Badge } from "@/components/ui";
import type { GeneratedDesign } from "@/lib/doe-types";
import { fmt } from "@/lib/utils";

const TYPE_LABEL: Record<string, string> = { factorial: "factorial", axial: "axial", centre: "centre", design: "design" };

/** The planned runs in the order they should be carried out. */
export function DesignTable({ d, maxRows = 40 }: { d: GeneratedDesign; maxRows?: number }) {
  const rows = d.run_sequence.slice(0, maxRows);
  return (
    <div>
      <div className="max-h-96 overflow-auto rounded-[var(--radius-panel)] border border-rule bg-white">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-paper text-left text-xs text-slate-500">
            <tr>
              <th className="px-3 py-2 font-medium">Run</th>
              <th className="px-3 py-2 font-medium">Type</th>
              {d.factors.map((f) => <th key={f.name} className="whitespace-nowrap px-3 py-2 text-right font-medium">{f.name}{f.units ? ` (${f.units})` : ""}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-rule/60">
            {rows.map((row, i) => (
              <tr key={row}>
                <td className="px-3 py-1.5 text-slate-500">{i + 1}</td>
                <td className="px-3 py-1.5">{d.point_type[row] === "centre" ? <Badge tone="amber">centre</Badge> : <span className="text-xs text-slate-500">{TYPE_LABEL[d.point_type[row]] ?? d.point_type[row]}</span>}</td>
                {d.actual[row].map((v, j) => <td key={j} className="px-3 py-1.5 text-right tabular-nums">{fmt(v, 4)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {d.n_runs > maxRows && <p className="mt-1 text-xs text-slate-500">Showing the first {maxRows} of {d.n_runs} runs. The downloaded run sheet has all of them.</p>}
    </div>
  );
}

/** What the design can and cannot tell you, in plain terms. */
export function DesignFacts({ d }: { d: GeneratedDesign }) {
  const q = d.quality;
  const items: [string, string, string?][] = [
    ["Runs", String(d.n_runs), d.replicates > 1 ? `${d.replicates} replicates of the core design` : undefined],
    ["Terms to estimate", String(q.model_terms), `${q.model === "main" ? "main effects" : q.model === "interaction" ? "main effects and 2-factor interactions" : "full quadratic model"}`],
    ["Residual degrees of freedom", String(q.residual_df), q.residual_df < 3 ? "Few: p-values will be shaky" : undefined],
    ["Pure error degrees of freedom", String(q.pure_error_df), q.pure_error_df === 0 ? "No repeated runs, so lack of fit cannot be tested" : "From repeated runs; allows a lack-of-fit test"],
  ];
  if (d.resolution) items.push(["Resolution", d.resolution, d.resolution === "full" ? "Nothing is aliased" : undefined]);
  if (q.max_vif != null) items.push(["Largest VIF", fmt(q.max_vif, 2), q.max_vif > 5 ? "Some terms are correlated" : "Terms are well separated"]);
  if (q.detectable_effect_sigma != null) items.push(["Smallest detectable effect", `${fmt(q.detectable_effect_sigma, 2)} σ`, "At 80% power, α = 0.05, in units of run-to-run noise"]);
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.map(([k, v, note]) => (
        <div key={k}>
          <dt className="text-xs text-slate-500">{k}</dt>
          <dd className="text-lg font-medium tabular-nums">{v}</dd>
          {note && <dd className="text-xs text-slate-500">{note}</dd>}
        </div>
      ))}
    </dl>
  );
}
