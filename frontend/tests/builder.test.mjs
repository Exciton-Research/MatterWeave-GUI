import assert from "node:assert/strict";
import { test } from "node:test";
import {
  atomRows,
  dynamicsFields,
  dynamicsSpec,
  modelEntries,
} from "../src/builder-forms.ts";

test("invalid model rows remain fixable without shifting interaction indices", () => {
  const rows = modelEntries([null, { style: "lennard_jones", epsilon: 1 }]);
  assert.equal(rows.length, 2);
  assert.equal(rows[1].style, "lennard_jones");
  assert.equal(rows[0].style, "invalid");
});

test("atom ranges are bounded and converted once from display rows", () => {
  assert.deepEqual(atomRows("1, 3-5, 4", 8), [0, 2, 3, 4]);
  for (const value of ["0", "1-1000000000", "3-1", "1.5", "", "9"])
    assert.throws(() => atomRows(value, 8));
});
test("guided dynamics reads controls and preserves the numerical temperature", () => {
  const fields = dynamicsFields({
    dt: 0.001,
    steps: 20,
    npt: { temperature: 0.025, pressure: 0.1, tdamp: 0.2, pdamp: 2 },
  });
  const spec = dynamicsSpec(fields);
  assert.equal(spec.ensemble, "npt");
  assert.equal(spec.temperature, 0.025);
  assert.equal(spec.pressure, 0.1);
  assert.equal(
    dynamicsFields({ minimize: { method: "fire" } }).kind,
    "minimize",
  );
});
