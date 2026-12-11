import "server-only";
import { createHash } from "node:crypto";
import { db } from "./db";
import { ingestFile } from "./stats";

export const ALLOWED_FILE = /\.(csv|tsv|txt|xlsx|xls)$/i;
// Uploads pass through a server action, and Vercel caps request bodies at 4.5 MB.
export const MAX_FILE_BYTES = 4 * 1024 * 1024;

export function checkFile(file: unknown): string | null {
  if (!(file instanceof File) || file.size === 0) return "Choose a file.";
  if (!ALLOWED_FILE.test(file.name)) return "Use a CSV, TSV or XLSX file.";
  if (file.size > MAX_FILE_BYTES) return "The file is larger than 4 MB.";
  return null;
}

/** Parse the file once, keep the parsed table with the dataset and profile it. Throws nothing: failures are recorded on the dataset. */
export async function createDatasetFromFile(projectId: string, userId: string, file: File, name?: string) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  const dsName = name?.trim() || file.name.replace(/\.[^.]+$/, "");

  const dataset = await db.dataset.create({
    data: { projectId, name: dsName, fileName: file.name, sizeBytes: file.size, sha256, createdById: userId },
  });
  try {
    const { profile, table } = await ingestFile(bytes, file.name);
    const ready = await db.dataset.update({
      where: { id: dataset.id },
      data: { status: "READY", profile: profile as object, nRows: profile.n_rows, nCols: profile.n_cols, data: table },
    });
    return { ok: true as const, dataset: ready, profile };
  } catch (e) {
    const error = e instanceof Error ? e.message : "Profiling failed.";
    const failed = await db.dataset.update({ where: { id: dataset.id }, data: { status: "FAILED", error } });
    return { ok: false as const, dataset: failed, error };
  }
}
