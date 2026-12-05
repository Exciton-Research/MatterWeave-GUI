import assert from "node:assert/strict";
import { test } from "node:test";
import { acceptsSnapshot } from "../src/run-state.ts";
import { integer } from "../src/format.ts";

test("a delayed previous run cannot replace the current selection", () => {
  const current = { generation: 7, recorded_observations: 100 };
  assert.equal(
    acceptsSnapshot(current, { generation: 6, recorded_observations: 10000 }),
    false,
  );
  assert.equal(
    acceptsSnapshot(current, { generation: 7, recorded_observations: 90 }),
    false,
  );
  assert.equal(
    acceptsSnapshot(current, { generation: 7, recorded_observations: 101 }),
    true,
  );
  assert.equal(
    acceptsSnapshot(current, { generation: 8, recorded_observations: 0 }),
    true,
  );
});

test("run bounds reject fractional, missing and unsafe steps", () => {
  assert.equal(integer("", "steps", true), null);
  assert.equal(integer("0", "steps"), 0);
  for (const value of ["", "-1", "2.5", "Infinity", "9007199254740992"])
    assert.throws(() => integer(value, "steps"), /whole number/);
});
