"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { db } from "@/lib/db";
import { requireProjectRole } from "@/lib/permissions";
import { currentUser } from "@/lib/session";
import { doeAdvise, doeGenerate, doeOptimize } from "@/lib/stats";

type Fail = { ok: false; error: string };

const adviseSchema = z.object({
  nFactors: z.number().int().min(2, "A designed experiment needs at least 2 factors.").max(40),
  goal: z.enum(["screening", "optimization", "unsure"]),
  budget: z.number().int().min(4).max(2000).nullish(),
  nResponses: z.number().int().min(1).max(20).default(1),
  expectCurvature: z.boolean().nullish(),
  canExceedRange: z.boolean().default(true),
});

/** Ask the stats service which designs suit the situation. Needs no project: it stores nothing. */
export async function adviseDesign(input: unknown): Promise<{ ok: true; advice: Record<string, unknown> } | Fail> {
  await currentUser();
  const p = adviseSchema.safeParse(input);
  if (!p.success) return { ok: false, error: p.error.issues[0]?.message ?? "Invalid input." };
  try {
    const advice = await doeAdvise({
      n_factors: p.data.nFactors, goal: p.data.goal, budget: p.data.budget ?? null, n_responses: p.data.nResponses,
      expect_curvature: p.data.expectCurvature ?? null, can_exceed_range: p.data.canExceedRange,
    });
    return { ok: true, advice };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "Could not get a recommendation." };
  }
}

const factorSchema = z.object({
  name: z.string().trim().min(1, "Every factor needs a name.").max(60),
  low: z.number(),
  high: z.number(),
  units: z.string().trim().max(20).nullish(),
  min: z.number().nullish(),
  max: z.number().nullish(),
});
const generateSchema = z.object({
  design: z.enum(["full", "frac", "pb", "ccc", "ccf", "cci", "bbd", "dopt"]),
  factors: z.array(factorSchema).min(2).max(40),
  centres: z.number().int().min(0).max(12).default(3),
  replicates: z.number().int().min(1).max(6).default(1),
  seed: z.number().int().nullish(),
  minResolution: z.number().int().min(3).max(5).nullish(),
  nRuns: z.number().int().min(4).max(500).nullish(),
  model: z.enum(["main", "interaction", "quadratic"]).nullish(),
});

function toBody(p: z.infer<typeof generateSchema>) {
  return {
    design: p.design,
    factors: p.factors.map((f) => ({ name: f.name, low: f.low, high: f.high, units: f.units ?? null, min: f.min ?? null, max: f.max ?? null })),
    centres: p.centres, replicates: p.replicates, seed: p.seed ?? null, min_resolution: p.minResolution ?? null, n_runs: p.nRuns ?? null, model: p.model ?? null,
  };
}

export async function previewDesign(input: unknown): Promise<{ ok: true; design: Record<string, unknown> } | Fail> {
  await currentUser();
  const p = generateSchema.safeParse(input);
  if (!p.success) return { ok: false, error: p.error.issues[0]?.message ?? "Invalid input." };
  try {
    return { ok: true, design: await doeGenerate(toBody(p.data)) };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "Could not build the design." };
  }
}

const saveSchema = z.object({
  projectId: z.string().min(1),
  name: z.string().trim().min(1, "Give the experiment a name.").max(120),
  goal: z.enum(["screening", "optimization", "unsure"]),
  responses: z.array(z.string().trim().min(1).max(60)).min(1, "Name at least one response.").max(20),
  spec: generateSchema,
});

/** Rebuilds the design from the spec on the server, so what is stored is always exactly what the generator produced. */
export async function saveDesign(input: unknown): Promise<{ ok: true; designId: string } | Fail> {
  const user = await currentUser();
  const p = saveSchema.safeParse(input);
  if (!p.success) return { ok: false, error: p.error.issues[0]?.message ?? "Invalid input." };
  await requireProjectRole(p.data.projectId, user.id, "EDITOR");
  const names = new Set(p.data.spec.factors.map((f) => f.name));
  if (p.data.responses.some((r) => names.has(r))) return { ok: false, error: "A response cannot have the same name as a factor." };
  if (new Set(p.data.responses).size !== p.data.responses.length) return { ok: false, error: "Response names must be different." };
  let runs: Record<string, unknown>;
  try {
    runs = await doeGenerate(toBody(p.data.spec));
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "Could not build the design." };
  }
  const d = await db.experimentDesign.create({
    data: {
      projectId: p.data.projectId, name: p.data.name, goal: p.data.goal, designKey: p.data.spec.design,
      config: { spec: p.data.spec, responses: p.data.responses } as object, runs: runs as object, createdById: user.id,
    },
  });
  revalidatePath(`/projects/${p.data.projectId}`);
  return { ok: true, designId: d.id };
}

export async function deleteDesign(projectId: string, designId: string) {
  const user = await currentUser();
  await requireProjectRole(projectId, user.id, "EDITOR");
  await db.experimentDesign.delete({ where: { id: designId, projectId } });
  redirect(`/projects/${projectId}`);
}

const goalSchema = z.object({
  response: z.string().min(1).max(200),
  goal: z.enum(["none", "maximize", "minimize", "target"]),
  low: z.number().optional(),
  high: z.number().optional(),
  target: z.number().optional(),
  weight: z.number().min(0.1).max(10).default(1),
  importance: z.number().min(0.1).max(10).default(1),
});

/** Find the settings that best satisfy the goals, using the models stored with a finished DoE run. */
export async function optimizeRun(projectId: string, runId: string, goals: unknown): Promise<{ ok: true; result: Record<string, unknown> } | Fail> {
  const user = await currentUser();
  await requireProjectRole(projectId, user.id, "VIEWER");
  const g = z.array(goalSchema).min(1).safeParse(goals);
  if (!g.success) return { ok: false, error: g.error.issues[0]?.message ?? "Invalid goals." };
  const run = await db.analysisRun.findFirst({ where: { id: runId, projectId, type: "DOE", status: "DONE" } });
  const res = run?.results as { models?: Record<string, { model_for_optimisation: unknown }>; factors?: unknown; region?: unknown } | null | undefined;
  if (!res?.models) return { ok: false, error: "This analysis has no fitted models." };
  const models = Object.fromEntries(Object.entries(res.models).map(([k, v]) => [k, v.model_for_optimisation]));
  try {
    const result = await doeOptimize({ models, goals: g.data.filter((x) => x.goal !== "none"), factors: res.factors, region: res.region });
    return { ok: true, result };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "Optimisation failed." };
  }
}
