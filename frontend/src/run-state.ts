import type { RunState } from "./types";

export function acceptsSnapshot(
  previous: RunState | null,
  next: RunState,
): boolean {
  return (
    !previous ||
    next.generation > previous.generation ||
    (next.generation === previous.generation &&
      next.recorded_observations >= previous.recorded_observations)
  );
}
