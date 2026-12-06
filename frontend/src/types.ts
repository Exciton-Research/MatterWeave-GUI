export type Sample = Record<string, number> & {
  step: number;
  elapsed_ps?: number;
};
export interface RunMetadata {
  dt?: number | null;
  time_unit?: string;
  units?: Record<string, string>;
  resumed?: boolean;
  [key: string]: unknown;
}
export interface RunState {
  status: string;
  active: boolean;
  error: string | null;
  output: string | null;
  metadata: RunMetadata;
  samples: Sample[];
  logs: string[];
  indexing: boolean;
  frame_steps: number[];
  expected_steps: number | null;
  recorded_observations: number;
  first_step: number | null;
  generation: number;
}
export type Vector = [number, number, number];
export interface RecordedFrame {
  generation: number;
  index: number;
  step: number;
  positions: Vector[];
  labels: string[];
  corners: Vector[];
  periodic: boolean[] | null;
  elapsed_ps?: number;
}
export interface WorkspaceDirectory {
  path: string;
  parent: string | null;
  items: { name: string; path: string; directory: boolean }[];
}
export interface Estimate {
  mean: number;
  lower: number;
  upper: number;
}
export interface Decision {
  estimate: Estimate;
  comparison?: string;
  interaction?: string;
}
export interface Study {
  name: string;
  study: string;
  protocol: string;
  replicas: number;
  new_independent_parents: number | null;
  completed_local: number | null;
  available_reports: string[];
  scope?: string;
  stopping?: string;
}
export interface StudyResult {
  status: string;
  diagnostics: (Decision & { label: string; context: (string | number)[] })[];
  interactions: {
    model: string;
    sampler: string;
    particles: number;
    result: Decision;
    components: Record<string, Decision>;
  }[];
}
export type BrowseMode =
  | "input"
  | "checkpoint"
  | "result"
  | "structure"
  | "analysis";
export type PageName =
  | "start"
  | "builder"
  | "simulate"
  | "runs"
  | "studies"
  | "analysis"
  | "library";
export interface ModelPreview {
  particles: number;
  steps: number;
  periodic: boolean;
  needs_arrays: boolean;
  stages: [string, number][];
  warnings: string[];
  frame: RecordedFrame;
  atoms: {
    row: number;
    position: Vector;
    type: number;
    mass: number;
    charge: number;
  }[];
  preflight: {
    blocking: boolean;
    tested_pairs: number;
    pair_check_complete: boolean;
    scope: string;
    issues: {
      code: string;
      level: "info" | "warning" | "error";
      message: string;
      stage?: string;
      pairs?: { rows: number[]; distance: number }[];
    }[];
  };
}
export interface Statistics {
  mean: number;
  sample_sd: number;
  observations: number;
  block_standard_error: number | null;
}
