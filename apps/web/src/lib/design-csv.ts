import type { GeneratedDesign } from "./doe-types";

/**
 * The run sheet: rows in the order the experiments should be done, factor
 * settings in real units, and empty response columns to fill in. Column names
 * are exactly the factor and response names, so the file can be uploaded back
 * as a dataset without renaming anything.
 */
export function designRows(d: GeneratedDesign, responses: string[]) {
  const head = ["Run", "StdOrder", "PointType", ...d.factor_names, ...responses].map((value) => ({ value, fontWeight: "bold" as const }));
  const body = d.run_sequence.map((row, i) => [
    i + 1,
    d.std_order[row],
    d.point_type[row],
    ...d.actual[row].map((v) => Number(v.toPrecision(8))),
    ...responses.map(() => null),
  ]);
  return [head, ...body];
}

/** Download the run sheet as an Excel (.xlsx) workbook. */
export async function downloadRunSheet(filename: string, d: GeneratedDesign, responses: string[]) {
  const { default: writeXlsxFile } = await import("write-excel-file/browser");
  await writeXlsxFile(designRows(d, responses) as never, { sheet: "Run sheet" } as never).toFile(filename);
}

export const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60) || "design";
