export const fmt = (value: number | null | undefined, digits = 5) =>
  value != null && Number.isFinite(value)
    ? Number(value.toPrecision(digits)).toLocaleString("en-US", {
        maximumFractionDigits: 8,
      })
    : "--";

export function integer(
  raw: string,
  label: string,
  optional = false,
): number | null {
  if (optional && raw === "") return null;
  const value = Number(raw);
  if (raw === "" || !Number.isSafeInteger(value) || value < 0)
    throw new Error("Enter a nonnegative whole number for " + label);
  return value;
}

export const defaultOutput = () =>
  "runs/run-" + new Date().toISOString().replace(/[:.]/g, "-");
