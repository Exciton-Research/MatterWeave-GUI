// Optional Chromium check; use a fresh workspace and the environment from browser_builder.mjs.
import assert from "node:assert/strict";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE || "playwright"
);
const base = process.argv[2];
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(base || ""))
  throw new Error("Pass a local workbench URL");
const output = resolve(
  process.env.WORKBENCH_SCREENSHOTS || "build/advanced-browser",
);
mkdirSync(output, { recursive: true });
const browser = await chromium.launch({
  ...(process.env.CHROMIUM_EXECUTABLE
    ? { executablePath: process.env.CHROMIUM_EXECUTABLE }
    : {}),
  ...(process.env.CHROMIUM_ARGS_JSON
    ? { args: JSON.parse(process.env.CHROMIUM_ARGS_JSON) }
    : {}),
});
let page;
const errors = [];
try {
  page = await browser.newPage({ viewport: { width: 1600, height: 1100 } });
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base, { waitUntil: "networkidle" });
  await page.locator('[data-page="builder"]').click();
  await page.getByText("Worked examples", { exact: true }).click();
  await page.locator("#builder-example-fluid").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      ?.textContent.includes("64 particles"),
  );
  const draft = () => page.locator("#builder-document").inputValue();
  const data = async () => JSON.parse(await draft());
  await page.locator("#builder-scene").scrollIntoViewIfNeeded();
  const point = await page.evaluate(() => {
    const canvas = document.querySelector("#builder-scene");
    const gl = canvas.getContext("webgl");
    if (!gl) throw new Error("WebGL preview is required for the picking check");
    const pixels = new Uint8Array(canvas.width * canvas.height * 4);
    gl.readPixels(
      0,
      0,
      canvas.width,
      canvas.height,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      pixels,
    );
    for (let y = Math.floor(canvas.height * 0.3); y < canvas.height * 0.7; y++)
      for (
        let x = Math.floor(canvas.width * 0.3);
        x < canvas.width * 0.7;
        x++
      ) {
        const n = (y * canvas.width + x) * 4;
        if (
          pixels[n] > 180 &&
          pixels[n + 1] > 100 &&
          pixels[n + 2] < pixels[n] * 0.8 &&
          pixels[n + 3] > 200
        )
          return {
            x: (x * canvas.clientWidth) / canvas.width,
            y: ((canvas.height - y) * canvas.clientHeight) / canvas.height,
          };
      }
    throw new Error("No visible particle pixels found for picking");
  });
  await page.locator("#builder-scene").click({ position: point });
  await page.waitForFunction(() =>
    document
      .querySelector("#guided-selected")
      .textContent.includes("1 selected"),
  );
  await page.locator("#guided-selection").fill("1, 3-4");
  await page.locator("#guided-select").click();
  assert.match(
    await page.locator("#guided-selected").innerText(),
    /3 selected/,
  );
  await page.locator("#guided-type").fill("2");
  await page.locator("#guided-mass").fill("2");
  await page.locator("#guided-charge").fill("0.1");
  await page.locator("#guided-assign").click();
  await page.waitForFunction(
    () =>
      JSON.parse(document.querySelector("#builder-document").value)
        .masses[0] === 2,
  );
  const assigned = await data();
  assert.equal(assigned.types[2], 2);
  assert.equal(assigned.charges[3], 0.1);
  await page
    .getByText("Interactions and bonded topology", { exact: true })
    .click();
  await page.locator("#guided-interaction").selectOption("0");
  await page.locator("#guided-style").selectOption("lennard_jones_mixture");
  await page.locator("#guided-add-topology").click();
  for (const [label, value] of Object.entries({
    "Type A": "1",
    "Type B": "1",
    Epsilon: "1",
    Sigma: "1",
    Cutoff: "2.5",
  }))
    await page.getByLabel("topology 1 " + label, { exact: true }).fill(value);
  await page.locator("#guided-apply-interaction").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-preflight")
      .textContent.includes("diagonal Lennard-Jones coefficients"),
  );
  assert.equal(await page.locator("#builder-save").isDisabled(), true);
  await page.locator("#guided-add-topology").click();
  for (const [label, value] of Object.entries({
    "Type A": "2",
    "Type B": "2",
    Epsilon: "0.7",
    Sigma: "0.9",
    Cutoff: "2.5",
  }))
    await page.getByLabel("topology 2 " + label, { exact: true }).fill(value);
  await page.locator("#guided-apply-interaction").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-preflight")
      .textContent.includes("no blocking issue found"),
  );
  assert.equal((await data()).potentials[0].coefficients.length, 2);
  await page.locator("#guided-selection").fill("1");
  await page.locator("#guided-select").click();
  await page.locator("#guided-delete").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      .textContent.includes("63 particles"),
  );
  await page
    .getByText("Replicate, surfaces and imported structures", { exact: true })
    .click();
  await page.locator("#guided-replicate").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      .textContent.includes("126 particles"),
  );
  await page.locator("#guided-surface").click();
  await page.waitForFunction(
    () =>
      JSON.parse(document.querySelector("#builder-document").value)
        .periodic?.[2] === false,
  );
  const slab = await data();
  assert.equal(slab.box[2], assigned.box[2] + 5);
  await page.locator("#builder-undo").click();
  await page.locator("#builder-validate").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      ?.textContent.includes("126 particles"),
  );
  assert.ok(((await data()).periodic || [true, true, true]).every(Boolean));
  await page
    .getByText("Dynamics, minimization and stages", { exact: true })
    .click();
  await page.locator("#guided-add-stage").click();
  await page.locator("#guided-stage-0-name").fill("warm");
  await page.locator("#guided-stage-0-ensemble").selectOption("nvt");
  await page.locator("#guided-stage-0-steps").fill("5");
  await page.locator("#guided-stage-0-dt").fill("0.001");
  await page.locator("#guided-add-stage").click();
  await page.locator("#guided-stage-1-name").fill("sample");
  await page.locator("#guided-stage-1-steps").fill("10");
  await page.locator("#guided-stage-1-dt").fill("0.001");
  await page.locator("#guided-apply-stages").click();
  await page.waitForFunction(() =>
    document.querySelector("#builder-summary").textContent.includes("15 steps"),
  );
  const staged = await draft();
  const invalid = JSON.parse(staged);
  invalid.potentials = [null];
  await page.locator("#builder-document").fill(JSON.stringify(invalid));
  await page.locator("#builder-validate").click();
  await page.locator(".builder-error").waitFor();
  assert.ok(await page.locator("#builder-document").isVisible());
  const overlap = JSON.parse(staged);
  overlap.positions[1] = overlap.positions[0];
  await page.locator("#builder-document").fill(JSON.stringify(overlap));
  await page.locator("#builder-validate").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-preflight")
      ?.textContent.includes("Coincident"),
  );
  assert.equal(await page.locator("#builder-save").isDisabled(), true);
  await page.locator("#builder-document").fill(staged);
  await page.locator("#builder-path").fill("inputs/advanced.json");
  await page.locator("#builder-validate").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-preflight")
      ?.textContent.includes("no blocking issue found"),
  );
  await page.locator("#guided-editor").scrollIntoViewIfNeeded();
  await page.screenshot({ path: output + "/guided-editor.png" });
  await page.locator("#builder-save").click();
  await page.waitForFunction(
    () => !document.querySelector("#builder-use").disabled,
  );
  await page.locator("#builder-use").click();
  await page.locator("#page-simulate").waitFor({ state: "visible" });
  await page.locator("#output").fill("runs/advanced");
  await page.locator("#record").fill("5");
  await page.locator("#run").click();
  let status;
  const deadline = Date.now() + 60000;
  while (Date.now() < deadline) {
    status = await page.evaluate(async () => {
      const token = document.querySelector(
        'meta[name="workbench-token"]',
      ).content;
      return (
        await fetch("/api/status", {
          headers: { "X-Workbench-Token": token },
          cache: "no-store",
        })
      ).json();
    });
    if (status.status === "failed") throw new Error(status.error);
    if (
      !status.active &&
      status.status === "completed" &&
      status.samples.at(-1)?.step === 15
    )
      break;
    await page.waitForTimeout(100);
  }
  assert.equal(status.samples.at(-1).step, 15);
  assert.equal(status.metadata.unit_convention, "reduced");
  assert.ok(status.frame_steps.length >= 4);
  await page.locator('[data-page="builder"]').click();
  await page.locator("#builder-path").fill("inputs/copper-copy.json");
  await page.locator("#builder-example-copper").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      ?.textContent.includes("108 particles"),
  );
  assert.equal(
    await page.locator("#builder-units").inputValue(),
    "ev_angstrom_ps",
  );
  const copper = await data();
  assert.equal(copper.potentials[0].style, "eam");
  await page.locator("#guided-interaction").selectOption("0");
  assert.equal(
    await page.locator("#guided-parameter-array_backend").inputValue(),
    "numpy",
  );
  await page.locator("#builder-path").fill("inputs/bonded-copy.json");
  await page.locator("#builder-example-bonded").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      ?.textContent.includes("2 particles"),
  );
  await page.locator("#guided-interaction").selectOption("0");
  assert.equal(
    await page.getByLabel("topology 1 Atom A", { exact: true }).inputValue(),
    "1",
  );
  assert.equal(
    await page.getByLabel("topology 1 Atom B", { exact: true }).inputValue(),
    "2",
  );
  await page.locator("#guided-parameter-stiffness").fill("3");
  await page.locator("#guided-apply-interaction").click();
  await page.waitForFunction(
    () =>
      JSON.parse(document.querySelector("#builder-document").value)
        .potentials?.[0]?.stiffness === 3,
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator("#guided-editor").scrollIntoViewIfNeeded();
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.screenshot({ path: output + "/guided-narrow.png" });
  assert.deepEqual(errors, []);
  writeFileSync(
    output + "/verification.json",
    JSON.stringify(
      {
        passed: true,
        viewport_picking: true,
        assigned_atom_properties: true,
        missing_coefficients_blocked: true,
        overlaps_blocked: true,
        deleted_particles: 1,
        replicated_particles: 126,
        surface_and_undo: true,
        actual_staged_steps: 15,
        units_preserved: true,
        examples_loaded: ["fluid", "copper", "bonded"],
        bonded_form_edited: true,
        narrow_width: 390,
        page_errors: errors,
      },
      null,
      2,
    ) + "\n",
  );
} catch (error) {
  if (page)
    await page.screenshot({ path: output + "/failed.png" }).catch(() => {});
  throw error;
} finally {
  await browser.close();
}
