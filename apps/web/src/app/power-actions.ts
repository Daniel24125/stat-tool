"use server";

import { z } from "zod";
import { currentUser } from "@/lib/session";
import { powerCalc, type PowerResult } from "@/lib/stats";

const num = z.number().finite().nullish();
const schema = z.object({
  test: z.enum(["two-sample", "paired", "one-sample", "anova", "regression", "correlation", "doe"]),
  n: num, power: num, effect: num,
  alpha: z.number().gt(0).lt(1).default(0.05),
  alternative: z.enum(["two-sided", "larger", "smaller"]).default("two-sided"),
  k: z.number().int().min(2).max(50).nullish(),
  predictors: z.number().int().min(1).max(100).nullish(),
  factors: z.number().int().min(2).max(10).nullish(),
  centres: z.number().int().min(0).max(12).default(0),
  sigma: z.number().positive().nullish(),
});

/** Solve for the one empty quantity. Stores nothing, so it needs a login but no project. */
export async function calculatePower(input: unknown): Promise<{ ok: true; result: PowerResult } | { ok: false; error: string }> {
  await currentUser();
  const p = schema.safeParse(input);
  if (!p.success) return { ok: false, error: p.error.issues[0]?.message ?? "Invalid input." };
  const body = Object.fromEntries(Object.entries(p.data).filter(([, v]) => v != null));
  try {
    return { ok: true, result: await powerCalc(body) };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "Could not compute power." };
  }
}
