export function atomRows(value: string, count: number): number[] {
  if (!Number.isInteger(count) || count < 1)
    throw new Error("Validate a structure first");
  const rows = new Set<number>();
  for (const entry of value.split(",")) {
    const match = entry.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/);
    if (!match)
      throw new Error("Use atom rows such as 1, 3-8 (rows start at 1)");
    const low = Number(match[1]),
      high = Number(match[2] || match[1]);
    if (
      !Number.isSafeInteger(low) ||
      !Number.isSafeInteger(high) ||
      low < 1 ||
      high < low ||
      high > count
    )
      throw new Error(`Choose rows from 1 to ${count}`);
    for (let i = low; i <= high; i++) rows.add(i - 1);
  }
  return [...rows].sort((a, b) => a - b);
}

export function finiteInput(value: string, name: string): number {
  if (!value.trim() || !Number.isFinite(Number(value)))
    throw new Error(`${name} needs a finite number`);
  return Number(value);
}

export type ModelSpec = Record<string, unknown> & { style: string };
export function modelEntries(value: unknown): ModelSpec[] {
  if (Array.isArray(value))
    return value.map((entry) =>
      entry &&
      typeof entry === "object" &&
      !Array.isArray(entry) &&
      typeof entry.style === "string"
        ? (entry as ModelSpec)
        : { style: "invalid" },
    );
  if (value && typeof value === "object")
    return Object.entries(value).map(([style, params]) => ({
      ...((params && typeof params === "object" && !Array.isArray(params)
        ? params
        : {}) as object),
      style,
    }));
  return [];
}

export interface DynamicsFields {
  name: string;
  kind: string;
  dt: string;
  steps: string;
  ensemble: string;
  temperature: string;
  tdamp: string;
  pressure: string;
  pdamp: string;
  seed: string;
  method: string;
  ftol: string;
  maxiter: string;
}
export function dynamicsFields(
  value: Record<string, unknown> = {},
  name = "stage-1",
): DynamicsFields {
  const ensemble = value.npt
    ? "npt"
    : value.nvt
      ? "nvt"
      : value.thermostat
        ? "langevin"
        : "nve";
  const control = (value.npt || value.nvt || value.thermostat || {}) as Record<
    string,
    unknown
  >;
  const minimize = (value.minimize || {}) as Record<string, unknown>;
  return {
    name: String(value.name || name),
    kind: value.minimize ? "minimize" : "dynamics",
    dt: String(value.dt ?? 0.002),
    steps: String(value.steps ?? 1000),
    ensemble,
    temperature: String(control.temperature ?? 0.8),
    tdamp: String(control.tdamp ?? control.damp ?? 0.2),
    pressure: String(control.pressure ?? 1),
    pdamp: String(control.pdamp ?? 2),
    seed: String(control.seed ?? 2026),
    method: String(minimize.method || "cg"),
    ftol: String(minimize.ftol ?? 1e-6),
    maxiter: String(minimize.maxiter ?? 1000),
  };
}
export function dynamicsSpec(value: DynamicsFields) {
  const result: Record<string, unknown> = {
    name: value.name,
    kind: value.kind,
  };
  if (value.kind === "minimize")
    return {
      ...result,
      settings: {
        method: value.method,
        ftol: finiteInput(value.ftol, "Force tolerance"),
        maxiter: finiteInput(value.maxiter, "Max iterations"),
      },
    };
  Object.assign(result, {
    ensemble: value.ensemble,
    dt: finiteInput(value.dt, "Timestep"),
    steps: finiteInput(value.steps, "Steps"),
  });
  if (value.ensemble !== "nve")
    Object.assign(result, {
      temperature: finiteInput(value.temperature, "Bath temperature"),
      tdamp: finiteInput(value.tdamp, "Damping time"),
    });
  if (value.ensemble === "npt")
    Object.assign(result, {
      pressure: finiteInput(value.pressure, "Pressure"),
      pdamp: finiteInput(value.pdamp, "Pressure damping"),
    });
  if (value.ensemble === "langevin")
    result.seed = finiteInput(value.seed, "Seed");
  return result;
}
