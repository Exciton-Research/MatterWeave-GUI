// Optional Chromium parity check. Fixture setup: tests/test_analysis_service.py.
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
  process.env.WORKBENCH_SCREENSHOTS || "build/browser-analysis",
);
mkdirSync(output, { recursive: true });
const browser = await chromium.launch({
  ...(process.env.CHROMIUM_EXECUTABLE
    ? { executablePath: process.env.CHROMIUM_EXECUTABLE }
    : {}),
  args: JSON.parse(process.env.CHROMIUM_ARGS_JSON || "[]"),
});
const errors = [];
try {
  const page = await browser.newPage({
    viewport: { width: 1600, height: 1050 },
  });
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base, { waitUntil: "networkidle" });
  await page.locator('[data-page="analysis"]').click();
  const load = async (kind, path) => {
    await page.locator("#analysis-kind").selectOption(kind);
    await page.locator("#analysis-path").fill(path);
    await page.locator("#analysis-load").click();
  };
  await load("experiments", "summary.json");
  await page.getByLabel("Select A0", { exact: true }).check();
  await page.getByLabel("Select A1", { exact: true }).check();
  await page.locator("#compare-runs").click();
  await page.waitForFunction(() =>
    document.querySelector("#analysis-comparison")?.textContent.includes("5.5"),
  );
  assert(
    (await page.locator("#analysis-comparison").innerText()).includes(
      "coverage is unverified",
    ),
  );
  await page.getByLabel("Select B0", { exact: true }).check();
  await page.getByLabel("Select B1", { exact: true }).check();
  await page.locator("#compare-paired").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#analysis-comparison")
      ?.textContent.includes("B - A: B minus A"),
  );
  assert(
    (await page.locator("#analysis-comparison").innerText()).includes(
      "2 [2, 2]",
    ),
  );
  await page.screenshot({ path: resolve(output, "paired.png") });
  await load("sampling", "A0");
  await page.locator("#sampling-results").waitFor();
  assert(
    (await page.locator("#sampling-results").innerText()).includes(
      "Declared thermal degrees: 321",
    ),
  );
  await load("science", "science.json");
  await page.locator("#science-results").waitFor();
  assert(
    (await page.locator("#science-results").innerText()).includes("Withheld"),
  );
  assert((await page.locator("#science-results").innerText()).includes("1.2"));
  await page.locator("#analysis-condition").selectOption("1");
  await page.screenshot({ path: resolve(output, "science.png") });
  await load("curvature", "curvature.json");
  await page.waitForFunction(
    () => document.querySelector("#analysis-condition")?.options.length === 8,
  );
  await page.locator("#analysis-condition").selectOption("5");
  await page.locator("#analysis-mode").selectOption("Shear vs shell width");
  assert(
    (await page.locator("#page-analysis").innerText()).includes(
      "Reference band",
    ),
  );
  await page
    .locator("#analysis-mode")
    .selectOption("Cutoff boundary vs shell width");
  assert(
    !(await page.locator("#page-analysis").innerText()).includes(
      "Reference band",
    ),
  );
  await page.locator("#analysis-mode").selectOption("Shear vs increment");
  await page.locator("#export-destination").fill("browser-curve.csv");
  await page.locator("#analysis-export").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#export-status")
      ?.textContent.includes("completed:"),
  );
  const downloadPromise = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download export", exact: true })
    .click();
  const download = await downloadPromise;
  assert.equal(download.suggestedFilename(), "browser-curve.csv");
  await page.screenshot({ path: resolve(output, "curvature.png") });
  await page.locator("#movie-source").fill("A0");
  await page.locator("#export-destination").fill("browser-movie.mp4");
  await page.locator("#analysis-export").click();
  await page.waitForFunction(() => document.querySelector("#export-status")?.textContent.includes("completed: browser-movie.mp4"));
  const receiptPromise = page.waitForEvent("download");
  await page.getByRole("button", {name: "Download frame receipt"}).click();
  assert.equal((await receiptPromise).suggestedFilename(), "browser-movie.mp4.json");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForFunction(
    () => document.documentElement.scrollWidth <= innerWidth,
  );
  writeFileSync(
    resolve(output, "narrow-layout.json"),
    JSON.stringify(
      await page.evaluate(() => ({
        width: innerWidth,
        scroll: document.documentElement.scrollWidth,
        offenders: [...document.querySelectorAll("body *")]
          .filter(
            (e) =>
              e.getBoundingClientRect().right > innerWidth + 1 &&
              e.getBoundingClientRect().width > 0,
          )
          .map((e) => ({
            tag: e.tagName,
            id: e.id,
            class: e.className,
            width: e.getBoundingClientRect().width,
            right: e.getBoundingClientRect().right,
          }))
          .slice(0, 30),
      })),
      null,
      2,
    ),
  );
  await page.screenshot({
    path: resolve(output, "narrow-before.png"),
    fullPage: true,
  });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.screenshot({
    path: resolve(output, "narrow.png"),
    fullPage: true,
  });
  assert.deepEqual(errors, []);
  writeFileSync(
    resolve(output, "browser.json"),
    JSON.stringify(
      {
        schema: "matterweave-browser-analysis-check-v1",
        synthetic_controls: true,
        replica_mean: 5.5,
        paired_difference: 2,
        curvature_conditions: 8,
        csv_download: true,
        movie_receipt_download: true,
        narrow_width: 390,
        console_errors: errors,
      },
      null,
      2,
    ) + "\n",
  );
} finally {
  await browser.close();
}
