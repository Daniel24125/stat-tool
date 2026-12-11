import "server-only";
import type { Profile } from "./types";

// Strip trailing slashes so "https://x.onrender.com/" doesn't produce "//v1/..." (a 404).
const base = () => (process.env.STATS_API_URL ?? "http://localhost:8000").trim().replace(/\/+$/, "");

async function call<T>(path: string, init: RequestInit): Promise<T> {
  const res = await fetch(`${base()}${path}`, {
    ...init,
    headers: { ...(init.headers ?? {}), "X-Internal-Key": process.env.INTERNAL_API_KEY ?? "" },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

export type AnalysisKind = "outliers" | "compare" | "regression" | "correlation" | "pca" | "pls" | "cluster" | "doe";

export function analyzeFile(bytes: Uint8Array, fileName: string, spec: { type: AnalysisKind; params: unknown; exclude_rows: number[] }) {
  const form = new FormData();
  form.append("file", new Blob([bytes as BlobPart]), fileName);
  form.append("spec", JSON.stringify(spec));
  return call<Record<string, unknown>>("/v1/analyze", { method: "POST", body: form });
}

/** Parse an upload once: returns its profile and the parsed table (Parquet bytes) to store. */
export async function ingestFile(bytes: Uint8Array, fileName: string) {
  const form = new FormData();
  form.append("file", new Blob([bytes as BlobPart]), fileName);
  const r = await call<{ profile: Profile; table: string }>("/v1/ingest", { method: "POST", body: form });
  return { profile: r.profile, table: new Uint8Array(Buffer.from(r.table, "base64")) };
}

export function profileFile(bytes: Uint8Array, fileName: string) {
  const form = new FormData();
  form.append("file", new Blob([bytes as BlobPart]), fileName);
  return call<Profile>("/v1/profile", { method: "POST", body: form });
}

function postJson<T>(path: string, body: unknown) {
  return call<T>(path, { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });
}

export const doeAdvise = (body: unknown) => postJson<Record<string, unknown>>("/v1/doe/advise", body);
export const doeGenerate = (body: unknown) => postJson<Record<string, unknown>>("/v1/doe/generate", body);
export const doeOptimize = (body: unknown) => postJson<Record<string, unknown>>("/v1/doe/optimize", body);

export const powerCalc = (body: unknown) => postJson<PowerResult>("/v1/power", body);
export const getCitations = () => call<CitationsResult>("/v1/meta/citations", { method: "GET" });
export const getMethods = (runs: { type: string; results: unknown }[]) => postJson<{ paragraph: string; libraries: string[] }>("/v1/meta/methods", { runs });

export type PowerResult = {
  test: string; solved: "n" | "power" | "effect"; n: number; n_total: number; n_label: string; power: number; effect: number; effect_name: string;
  alpha: number; alternative: string; curve: { n: number; power: number }[]; curve_effect: number;
  conventions: Record<string, Record<string, number>>;
  replicates?: number; effect_sd?: number; runs?: number; error_df?: number; note?: string; design?: string; detectable_effect?: number | null;
};
export type CitationsResult = { app_version: string; libraries: { key: string; name: string; cite: string; apa: string; bibtex: string; version: string | null }[] };

export async function buildReport(body: unknown): Promise<ArrayBuffer> {
  const res = await fetch(`${base()}/v1/report`, {
    method: "POST", body: JSON.stringify(body), cache: "no-store",
    headers: { "Content-Type": "application/json", "X-Internal-Key": process.env.INTERNAL_API_KEY ?? "" },
  });
  if (!res.ok) throw new Error(`Report failed (${res.status})`);
  return res.arrayBuffer();
}
