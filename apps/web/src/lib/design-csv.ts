import type { GeneratedDesign } from "./doe-types";

const esc = (v: string | number) => {
  const s = String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

/**
 * The run sheet: rows in the order the experiments should be done, factor
 * settings in real units, and empty response columns to fill in. Column names
 * are exactly the factor and response names, so the file can be uploaded back
 * as a dataset without renaming anything.
 */
export function designCsv(d: GeneratedDesign, responses: string[]) {
  const head = ["Run", "StdOrder", "PointType", ...d.factor_names, ...responses];
  const lines = [head.map(esc).join(",")];
  d.run_sequence.forEach((row, i) => {
    const vals = d.actual[row].map((v) => Number(v.toPrecision(8)));
    lines.push([i + 1, d.std_order[row], d.point_type[row], ...vals, ...responses.map(() => "")].map(esc).join(","));
  });
  return lines.join("\n") + "\n";
}

export function downloadText(filename: string, text: string, type = "text/csv;charset=utf-8") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60) || "design";
