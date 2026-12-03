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
  await page.goto(base, { waitUntil: "networkidle" });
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
  } else await page.locator("#quick-fluid").click();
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
  await page.screenshot({
    path: resolve(output, "workbench.png"),
    fullPage: true,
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
    fullPage: true,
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
    await page.screenshot({
      path: resolve(output, "copper.png"),
      fullPage: true,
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
      fullPage: true,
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
    page_errors: errors,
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
      .screenshot({ path: resolve(output, "failed.png"), fullPage: true })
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
