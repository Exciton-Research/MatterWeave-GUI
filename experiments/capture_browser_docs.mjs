// Record actual browser controls and saved scientific data; no mocked responses.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { relative, resolve } from "node:path";
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE || "playwright"
);
const base = process.argv[2],
  out = process.env.CAPTURE_OUT,
  workspace = process.env.CAPTURE_WORKSPACE;
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(base || ""))
  throw new Error("Pass a loopback workbench address");
const browser = await chromium.launch({
  ...(process.env.CHROMIUM_EXECUTABLE
    ? { executablePath: process.env.CHROMIUM_EXECUTABLE }
    : {}),
  args: JSON.parse(process.env.CHROMIUM_ARGS_JSON || "[]"),
});
const errors = [],
  captures = [],
  sources = {};
const sha = (path) =>
  createHash("sha256").update(readFileSync(path)).digest("hex");
const source = (path) => {
  sources[path] = sha(resolve(workspace, path));
  return path;
};
let context;
try {
  context = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
    recordVideo: {
      dir: resolve(out, "raw-video"),
      size: { width: 1280, height: 800 },
    },
  });
  let page = await context.newPage();
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base, { waitUntil: "networkidle" });
  const call = async (route, body) =>
    page.evaluate(
      async ({ route, body }) => {
        const token = document.querySelector(
          'meta[name="workbench-token"]',
        ).content;
        const response = await fetch("/api/" + route, {
          method: body === undefined ? "GET" : "POST",
          headers: {
            "X-Workbench-Token": token,
            "Content-Type": "application/json",
          },
          ...(body === undefined ? {} : { body: JSON.stringify(body) }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        return result;
      },
      { route, body },
    );
  const waitResult = async () => {
    const deadline = Date.now() + 60000;
    while (Date.now() < deadline) {
      const state = await call("status");
      if (!state.active && !state.indexing && state.status !== "idle") {
        if (state.error) throw new Error(state.error);
        return state;
      }
      await page.waitForTimeout(150);
    }
    throw new Error("Run did not finish");
  };
  const shot = async (name, details, target) => {
    await page.waitForTimeout(300);
    if (target) await page.locator(target).scrollIntoViewIfNeeded();
    await page.screenshot({
      path: resolve(out, name + ".png"),
      fullPage: false,
    });
    captures.push({ file: name + ".png", ...details });
  };
  await page.locator('[data-page="start"]').click();
  await page.waitForTimeout(900);
  await page.locator('[data-page="library"]').click();
  await page.locator("#library-fluid").click();
  await page.waitForFunction(() =>
    document.querySelector("#input-info")?.textContent.includes("64 particles"),
  );
  await page.locator("#steps").fill("1500");
  await page.locator("#record").fill("10");
  const demo = relative(workspace, resolve(out, "run")).replaceAll("\\", "/");
  await page.locator("#output").fill(demo);
  await page.waitForTimeout(700);
  await page.locator("#run").click();
  await page.waitForFunction(
    () => document.querySelector("#status")?.textContent === "completed",
    null,
    { timeout: 60000 },
  );
  const run = await waitResult();
  assert.equal(run.samples.at(-1).step, 1500);
  assert.equal(run.frame_steps.length, 151);
  await page.locator("#timeline").fill("35");
  await page.waitForFunction(() =>
    document.querySelector("#frame-label")?.textContent.includes("step 350"),
  );
  await page.locator("#play").click();
  await page.waitForTimeout(4500);
  await page.getByRole("button", { name: "Pause recorded trajectory" }).click();
  await shot("fluid", {
    kind: "new real LJ run",
    particles: 64,
    completed_step: 1500,
    recorded_frames: 151,
  });
  await page.locator('[data-page="builder"]').click();
  await page.getByText("Worked examples", { exact: true }).click();
  await page.locator("#builder-example-fluid").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      ?.textContent.includes("64 particles"),
  );
  await shot("builder", { kind: "browser builder", particles: 64 });
  await page.waitForTimeout(1200);
  await page.locator('[data-page="analysis"]').click();
  const load = async (kind, path) => {
    await page.locator("#analysis-kind").selectOption(kind);
    await page.locator("#analysis-path").fill(path);
    await page.locator("#analysis-load").click();
    await page.waitForFunction(
      (expected) =>
        document
          .querySelector("#page-analysis")
          ?.textContent.includes("Loaded " + expected),
      kind,
    );
  };
  const ensemble = source(
    "matterweave/benchmarks/results/copper-ensemble/analysis.json",
  );
  await load("curvature", ensemble);
  await page.locator("#analysis-condition").selectOption("5");
  await shot("curvature", {
    kind: "recorded curvature",
    source: ensemble,
    condition: "mishinB",
  });
  await page.waitForTimeout(2500);
  const video = page.video();
  await page.close();
  await context.close();
  const videoPath = await video.path();
  writeFileSync(
    resolve(out, "walkthrough-video.json"),
    JSON.stringify(
      {
        raw_video: relative(out, videoPath),
        demo,
        steps: 1500,
        particles: 64,
        frames: 151,
        kind: "Actual screen recording of the browser workflow; playback uses recorded coordinates, not real-time simulation pacing.",
      },
      null,
      2,
    ) + "\n",
  );
  context = await browser.newContext({
    viewport: { width: 1600, height: 1100 },
  });
  page = await context.newPage();
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base, { waitUntil: "networkidle" });
  // Open real source precision coordinates through the same browser file picker.
  await page.locator('[data-page="runs"]').click();
  await page.locator("#runs-browse").click();
  const copper =
    "matterweave/benchmarks/results/copper-precision/selected-raw/mishin-C-N864-langevin-g+0-r0";
  source(copper + "/complete.json");
  source(copper + "/configurations.npz");
  source(copper + "/energies.csv.gz");
  source("matterweave/benchmarks/results/copper-precision/environment.json");
  await page.locator("#browser-path").fill(copper);
  await page.locator("#browser-go").click();
  await page.waitForFunction(
    (value) => document.querySelector("#browser-path")?.value === value,
    copper,
  );
  await page.locator("#browser-select").click();
  await waitResult();
  await page.waitForFunction(
    () => Number(document.querySelector("#timeline")?.max) >= 240,
  );
  await page.locator("#timeline").fill("240");
  await page.waitForFunction(() =>
    document
      .querySelector("#frame-info")
      ?.textContent.includes("1,200 ps elapsed"),
  );
  await shot("copper", {
    kind: "saved precision playback",
    source: copper,
    particles: 864,
    frame_index: 240,
    elapsed_ps: 1200,
  });
  await page.locator('[data-page="analysis"]').click();
  const summary = source(
    "matterweave/benchmarks/results/copper-path/summary.json",
  );
  await load("experiments", summary);
  for (const [field, value] of [
    ["model", "mishin"],
    ["particles", "864"],
    ["target", "600"],
  ])
    await page
      .locator("#page-analysis label")
      .filter({ hasText: new RegExp("^" + field) })
      .locator("select")
      .selectOption(value);
  const filtered = await page.locator("#page-analysis tbody tr").count();
  assert.equal(filtered, 56);
  await shot("filters", {
    kind: "saved experiment filters",
    source: summary,
    visible_cases: filtered,
  });
  const stress = source(
    "matterweave/benchmarks/results/copper-response/stress-conventions.json",
  );
  await load("science", stress);
  const options = await page
    .locator("#analysis-condition option")
    .allTextContents();
  const index = options.findIndex(
    (s) =>
      s.includes("mishin") &&
      s.includes("MatterWeave") &&
      s.includes("Second Piola"),
  );
  assert(index >= 0);
  await page.locator("#analysis-condition").selectOption(String(index));
  await shot(
    "states",
    {
      kind: "recorded four-state results",
      source: stress,
      condition: options[index],
    },
    "#science-results",
  );
  const earlier = source(
    "matterweave/benchmarks/results/copper-response/analysis.json",
  );
  source("matterweave/benchmarks/results/copper-response/protocol.json");
  await load("curvature", earlier);
  const earlyOptions = await page
    .locator("#analysis-condition option")
    .allTextContents();
  const earlyIndex = earlyOptions.findIndex((s) => s.includes("mishin"));
  assert(earlyIndex >= 0);
  await page.locator("#analysis-condition").selectOption(String(earlyIndex));
  await shot("earlier-curvature", {
    kind: "recorded single-increment response",
    source: earlier,
  });
  const pairs = [];
  for (const [name, observable, expected] of [
    ["paired-conditions", "pressure", 1.9284150009505876],
    ["paired-timesteps", "pxy", 0.0003676964583357034],
  ]) {
    await load("experiments", summary);
    await page.locator("#analysis-key").fill(observable);
    const original = JSON.parse(
      readFileSync(
        resolve(workspace, "matterweave-gui/docs/" + name + ".json"),
        "utf8",
      ),
    );
    const names = Object.keys(original.source_sha256);
    const report = JSON.parse(
      readFileSync(resolve(workspace, summary), "utf8"),
    );
    const ids = names.map((n) =>
      String(report.cases.findIndex((row) => row.name === n)),
    );
    assert(ids.every((id) => id !== "-1"));
    for (const n of names)
      await page.getByLabel("Select " + n, { exact: true }).check();
    await page.locator("#compare-paired").click();
    await page.locator("#analysis-comparison").waitFor();
    const comparison = await call("analysis/compare", {
      path: summary,
      selected: ids,
      key: observable,
      window: {},
      paired: true,
    });
    assert(Math.abs(comparison.interval.mean - expected) < 1e-12);
    assert.equal(comparison.interval.replicas, 8);
    pairs.push({ name, interval: comparison.interval });
    await shot(
      name,
      {
        kind: "recorded paired run means",
        source: summary,
        observable,
        interval: comparison.interval,
      },
      "#analysis-comparison",
    );
  }
  const thermal =
    "matterweave/benchmarks/results/copper-confirmation/raw/cu-confirm-864-T300-r0";
  source(thermal + "/run.json");
  source(thermal + "/energies.csv.gz");
  await page.locator("#analysis-kind").selectOption("sampling");
  await page.locator("#report-start").fill("8000");
  await page.locator("#report-end").fill("32000");
  await load("sampling", thermal);
  await page.locator("#analysis-key").fill("internal_temperature");
  await page.locator("#sampling-results").waitFor();
  assert(
    (await page.locator("#sampling-results").innerText()).includes("2589"),
  );
  await shot(
    "sampling",
    {
      kind: "recorded thermal diagnostics",
      source: thermal,
      window: [8000, 32000],
      thermal_dof: 2589,
    },
    "#sampling-results",
  );
  await page.locator('[data-page="builder"]').click();
  await page.getByText("Worked examples", { exact: true }).click();
  await page.locator("#builder-example-fluid").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      ?.textContent.includes("64 particles"),
  );
  await page
    .getByText("Dynamics, minimization and stages", { exact: true })
    .click();
  await page.locator("#guided-add-stage").click();
  await page.locator("#guided-stage-0-name").fill("warm");
  await page.locator("#guided-stage-0-ensemble").selectOption("nvt");
  await page.locator("#guided-stage-0-steps").fill("100");
  await page.locator("#guided-add-stage").click();
  await page.locator("#guided-stage-1-name").fill("sample");
  await page.locator("#guided-stage-1-steps").fill("200");
  await page.locator("#guided-apply-stages").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-summary")
      ?.textContent.includes("300 steps"),
  );
  await shot(
    "guided-stages",
    {
      kind: "browser stage editor",
      stages: ["warm", "sample"],
      planned_steps: 300,
    },
    "#guided-stage-0-name",
  );
  assert.deepEqual(errors, []);
  writeFileSync(
    resolve(out, "capture.json"),
    JSON.stringify(
      {
        schema: "matterweave-browser-documentation-capture-v1",
        synthetic: false,
        captures,
        sources,
        paired_checks: pairs,
        console_errors: errors,
      },
      null,
      2,
    ) + "\n",
  );
} finally {
  if (context) await context.close();
  await browser.close();
}
