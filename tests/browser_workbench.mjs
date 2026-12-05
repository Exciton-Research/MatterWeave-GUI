// Optional real-browser check. Start a workbench on a fresh test workspace.
// PLAYWRIGHT_MODULE may point to an existing Playwright index.mjs installation.
import assert from "node:assert/strict";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE || "playwright"
);
const base = process.argv[2];
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(base || ""))
  throw new Error("Pass the local workbench address printed by the server");
const copper = process.argv[3] || null,
  precision = process.argv[4] || null,
  output = resolve(process.env.WORKBENCH_SCREENSHOTS || "build/browser-check");
mkdirSync(output, { recursive: true });
const browser = await chromium.launch({
  ...(process.env.CHROMIUM_EXECUTABLE
    ? { executablePath: process.env.CHROMIUM_EXECUTABLE }
    : {}),
  ...(process.env.CHROMIUM_ARGS_JSON
    ? { args: JSON.parse(process.env.CHROMIUM_ARGS_JSON) }
    : {}),
});
const errors = [];
let page;
try {
  page = await browser.newPage({
    viewport: { width: 1600, height: 1000 },
    deviceScaleFactor: 1,
  });
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(
    base +
      (process.env.WORKBENCH_RENDERER === "canvas" ? "?renderer=canvas" : ""),
    { waitUntil: "networkidle" },
  );
  async function visibleParticles() {
    await page.waitForFunction(() => {
      const canvas = document.querySelector("#scene"),
        size = 128;
      if (!canvas || canvas.width < size || canvas.height < size) return false;
      const x = Math.floor((canvas.width - size) / 2),
        y = Math.floor((canvas.height - size) / 2);
      let pixels;
      if (canvas.dataset.renderer === "webgl") {
        const gl = canvas.getContext("webgl");
        if (!gl || gl.isContextLost()) return false;
        pixels = new Uint8Array(size * size * 4);
        gl.readPixels(x, y, size, size, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      } else {
        const context = canvas.getContext("2d");
        if (!context) return false;
        pixels = context.getImageData(x, y, size, size).data;
      }
      let visible = 0;
      for (let i = 0; i < pixels.length; i += 4)
        if (
          pixels[i + 3] &&
          (pixels[i] < 245 || pixels[i + 1] < 245 || pixels[i + 2] < 245)
        )
          visible++;
      return visible > 32;
    });
  }
  const status = await page.evaluate(async () => {
    const token = document.querySelector(
      'meta[name="workbench-token"]',
    ).content;
    return (
      await fetch("/api/status", { headers: { "X-Workbench-Token": token } })
    ).json();
  });
  assert(!status.active, "Use an idle workbench in a test workspace");
  if (process.env.WORKBENCH_INPUT) {
    await page.locator("#input").fill(process.env.WORKBENCH_INPUT);
    await page.locator("#validate").click();
  } else if (await page.locator("#quick-fluid").isVisible()) {
    await page.locator("#quick-fluid").click();
  } else {
    await page.locator('[data-page="library"]').click();
    await page.locator("#library-fluid").click();
  }
  await page.waitForFunction(() =>
    document.querySelector("#input-info").textContent.includes("64 particles"),
  );
  await page.locator("#steps").fill("1500");
  await page.locator("#record").fill("10");
  const result =
    (process.env.WORKBENCH_OUTPUT_PREFIX || "runs/browser-check-") + Date.now();
  await page.locator("#output").fill(result);
  let releaseStatus;
  const capturedStatus = new Promise((resolve) => {
    releaseStatus = resolve;
  });
  let delayed = false;
  await page.route("**/api/status", async (route) => {
    const response = await route.fetch();
    if (!delayed) {
      delayed = true;
      releaseStatus();
      await new Promise((resolve) => setTimeout(resolve, 4000));
    }
    await route.fulfill({ response });
  });
  await capturedStatus;
  await page.locator("#run").click();
  await page.waitForFunction(
    (path) => document.querySelector("#run-path").textContent === path,
    result,
  );
  await page.waitForFunction(
    () => document.querySelector("#status").textContent === "completed",
    null,
    { timeout: 60000 },
  );
  await page.waitForFunction(() =>
    document
      .querySelector("#particle-count")
      .textContent.includes("64 particles"),
  );
  assert(!(await page.locator("#error").isVisible()));
  await page.locator("#timeline").fill("25");
  await page.waitForFunction(() =>
    document.querySelector("#frame-label").textContent.includes("step 250"),
  );
  await page.locator("#play").click();
  await page.waitForFunction(
    () =>
      !document.querySelector("#frame-label").textContent.includes("step 250"),
  );
  await page.getByRole("button", { name: "Pause recorded trajectory" }).click();
  await page.locator("#analyze").click();
  await page.waitForFunction(() =>
    document.querySelector("#analysis-result").textContent.includes("Mean"),
  );
  await visibleParticles();
  const contextLoss = await page.evaluate(() => {
    const canvas = document.querySelector("#scene");
    if (canvas.dataset.renderer !== "webgl") return false;
    const extension = canvas
      .getContext("webgl")
      .getExtension("WEBGL_lose_context");
    if (!extension) throw new Error("WebGL context-loss control unavailable");
    extension.loseContext();
    return true;
  });
  if (contextLoss) {
    await page.waitForFunction(
      () => document.querySelector("#scene").dataset.renderer === "canvas",
    );
    await visibleParticles();
  }
  await page.screenshot({
    path: resolve(output, "workbench.png"),
    fullPage: false,
  });
  for (const name of ["start", "runs", "studies", "library", "simulate"]) {
    await page.locator(`[data-page="${name}"]`).click();
    assert(await page.locator("#page-" + name).isVisible());
  }
  await page.setViewportSize({ width: 390, height: 844 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.screenshot({
    path: resolve(output, "narrow.png"),
    fullPage: false,
  });
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.locator("#help").click();
  assert(await page.locator("#help-dialog").isVisible());
  await page.locator("#help-close").click();
  await page.locator('[data-page="runs"]').click();
  await page.locator("#runs-browse").click();
  await page.locator("#browser").waitFor({ state: "visible" });
  await page.locator("#browser-close").click();
  let comparisons = null;
  if (copper) {
    // This explicit option reads a real retained scientific archive, not fixtures.
    await page.locator("#runs-browse").click();
    await page.locator("#browser-path").fill(copper);
    await page.locator("#browser-go").click();
    await page.waitForFunction(
      (p) => document.querySelector("#browser-path").value === p,
      copper,
    );
    await page.locator("#browser-select").click();
    await page.waitForFunction(() =>
      document
        .querySelector("#particle-count")
        .textContent.includes("2,048 particles"),
    );
    const last = Number(await page.locator("#timeline").getAttribute("max"));
    await page.locator("#timeline").fill(String(Math.floor(last / 2)));
    await page.waitForFunction(() =>
      document.querySelector("#frame-info").textContent.includes("ps elapsed"),
    );
    await page.locator("#observable").selectOption("temperature");
    await page.locator("#analyze").click();
    await page.waitForFunction(() =>
      document.querySelector("#analysis-result").textContent.includes("Mean"),
    );
    assert(
      await page.evaluate(
        () => document.documentElement.scrollHeight <= innerHeight,
      ),
    );
    assert((await page.locator("#metrics").textContent()).includes("K"));
    await visibleParticles();
    await page.screenshot({
      path: resolve(output, "copper.png"),
      fullPage: false,
    });
    await page.locator('[data-page="studies"]').click();
    const study = page
      .locator(".study-card")
      .filter({ hasText: "Targeted diagnostic sampling" });
    await study
      .getByRole("button", { name: "Inspect recorded comparisons" })
      .click();
    await page.waitForFunction(
      () =>
        document.querySelectorAll(".comparison-report tbody tr").length === 222,
    );
    const inconclusive = await page.locator("td.inconclusive").count(),
      within = await page.locator("td.within_margin").count();
    assert(inconclusive > 0 && within > 0);
    comparisons = { rows: 222, inconclusive, within_margin: within };
    await page.screenshot({
      path: resolve(output, "comparisons.png"),
      fullPage: false,
    });
  }
  let precisionComparisons = null;
  if (precision) {
    await page.locator('[data-page="runs"]').click();
    await page.locator("#runs-browse").click();
    await page.locator("#browser-path").fill(precision);
    await page.locator("#browser-go").click();
    await page.waitForFunction(
      (path) => document.querySelector("#browser-path").value === path,
      precision,
    );
    await page.locator("#browser-select").click();
    await page.waitForFunction(() =>
      document
        .querySelector("#particle-count")
        .textContent.includes("864 particles"),
    );
    await page.waitForFunction(
      () => Number(document.querySelector("#timeline").max) === 480,
    );
    await page.locator("#timeline").fill("240");
    await page.waitForFunction(() =>
      document
        .querySelector("#frame-info")
        .textContent.includes("1,200 ps elapsed"),
    );
    assert((await page.locator("#metrics").textContent()).includes("K"));
    await visibleParticles();
    await page.screenshot({
      path: resolve(output, "precision-copper.png"),
      fullPage: false,
    });
    await page.locator('[data-page="studies"]').click();
    const study = page.locator(".study-card").filter({
      has: page.locator(".card-index", { hasText: /^COPPER-PRECISION$/ }),
    });
    await study
      .getByRole("button", { name: "Inspect recorded comparisons" })
      .click();
    await study.locator(".comparison-report tbody tr").nth(131).waitFor();
    assert.equal(
      await study.locator(".comparison-report tbody tr").count(),
      132,
    );
    assert.equal(await study.locator(".comparison-report > .note").count(), 5);
    const source = await page.evaluate(async () => {
      const token = document.querySelector(
        'meta[name="workbench-token"]',
      ).content;
      return (
        await (
          await fetch("/api/study-result?name=copper-precision", {
            headers: { "X-Workbench-Token": token },
          })
        ).json()
      ).source;
    });
    assert(source.endsWith("analysis.json.gz"));
    precisionComparisons = {
      rows: 132,
      interactions: 5,
      source,
      recorded_frame: 240,
      elapsed_ps: 1200,
    };
    // The complete archive is checked above; bound the illustration to a viewport.
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: resolve(output, "precision-comparisons.png"),
    });
  }
  assert.equal(errors.length, 0, errors.join("\n"));
  const receipt = {
    passed: true,
    result,
    steps: 1500,
    particles: 64,
    record_every: 10,
    desktop: [1600, 1000],
    narrow: [390, 844],
    checks: [
      "real_run",
      "delayed_previous_result_response",
      "recorded_playback",
      "seek",
      "analysis",
      "navigation",
      "dialogs",
      "responsive_layout",
    ],
    copper_archive: copper,
    published_comparisons: comparisons,
    precision_archive: precision,
    precision_comparisons: precisionComparisons,
    page_errors: errors,
    particle_pixels_checked: true,
    renderer: await page.locator("#render-mode").textContent(),
    automatic_context_loss_fallback_checked: contextLoss,
    scope:
      "Real local browser and engine checks. UI rendering and statistical reporting checks, not an equilibration or material-accuracy certificate.",
  };
  writeFileSync(
    resolve(output, "browser.json"),
    JSON.stringify(receipt, null, 2) + "\n",
  );
  console.log(JSON.stringify(receipt));
} catch (error) {
  if (page) {
    await page
      .screenshot({ path: resolve(output, "failed.png"), fullPage: false })
      .catch(() => {});
    console.error(
      JSON.stringify({
        page_errors: errors,
        display: await page
          .evaluate(() =>
            Object.fromEntries(
              ["status", "particle-count", "frame-label", "error"].map((id) => [
                id,
                document.getElementById(id)?.textContent,
              ]),
            ),
          )
          .catch(() => null),
      }),
    );
  }
  throw error;
} finally {
  await browser.close();
}
