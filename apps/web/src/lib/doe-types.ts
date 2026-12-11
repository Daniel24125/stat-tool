/** Shapes returned by the stats service for design of experiments (client-safe, no server imports). */

export type DesignKey = "full" | "frac" | "pb" | "ccc" | "ccf" | "cci" | "bbd" | "dopt";

export interface DesignOption {
  key: DesignKey;
  variant: string | null;
  name: string;
  runs: number;
  centre_points: number;
  model: "main" | "interaction" | "quadratic";
  model_terms: number;
  residual_df: number;
  pure_error_df: number;
  lack_of_fit_df: number;
  resolution: string | null;
  max_vif: number | null;
  d_efficiency: number | null;
  detectable_effect_sigma: number | null;
  why: string;
  alpha: number | null;
  fits_budget: boolean;
  recommended: boolean;
  flags: string[];
  min_resolution: number | null;
  params: { design: DesignKey; min_resolution: number | null; centres: number; variant: string | null; n_runs: number | null; model: string };
}

export interface Advice {
  n_factors: number;
  goal: "screening" | "optimization" | "unsure";
  budget: number | null;
  recommended: DesignOption | null;
  options: DesignOption[];
  reasoning: string[];
  warnings: string[];
  sequence: string[];
}

export interface DesignQuality {
  runs: number;
  model: string;
  model_terms: number;
  estimable: boolean;
  pure_error_df: number;
  residual_df: number;
  lack_of_fit_df: number;
  centre_points: number;
  d_efficiency?: number | null;
  max_vif?: number | null;
  detectable_effect_sigma?: number | null;
  max_factor_correlation?: number | null;
}

export interface GeneratedDesign {
  design: DesignKey;
  name: string;
  factor_names: string[];
  n_runs: number;
  n_factors: number;
  centre_points: number;
  replicates: number;
  alpha: number | null;
  model: string;
  resolution: string | null;
  coded: number[][];
  actual: number[][];
  point_type: string[];
  std_order: number[];
  run_order: number[];
  run_sequence: number[];
  quality: DesignQuality;
  alias: { terms: string[]; order: number }[];
  notes: string[];
  warnings: string[];
  seed: number | null;
  factors: { name: string; low: number; high: number; units?: string | null }[];
}

export interface DesignConfig {
  spec: {
    design: DesignKey;
    factors: { name: string; low: number; high: number; units?: string | null; min?: number | null; max?: number | null }[];
    centres: number;
    replicates: number;
    seed?: number | null;
    minResolution?: number | null;
    nRuns?: number | null;
    model?: string | null;
  };
  responses: string[];
}
