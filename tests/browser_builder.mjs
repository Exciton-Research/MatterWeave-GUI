// Run against a fresh scratch workspace; exercises the installed public engine.
// Uses the same optional Playwright/Chromium environment as browser_workbench.mjs.
import assert from "node:assert/strict";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE || "playwright"
);
const base = process.argv[2];
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(base || ""))
  throw new Error("Pass the loopback workbench URL");
const output = resolve(
  process.env.WORKBENCH_SCREENSHOTS || "build/builder-browser",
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
const errors = [];
let page;
try {
  page = await browser.newPage({ viewport: { width: 1600, height: 1100 } });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(
    base +
      (process.env.WORKBENCH_RENDERER === "canvas" ? "?renderer=canvas" : ""),
    { waitUntil: "networkidle" },
  );
  const input = page.locator("#builder-document");
  const info = page.locator("#builder-summary");
  const message = page.locator(".builder-feedback");
  async function api(route, body) {
    return page.evaluate(
      async ({ route, body }) => {
        const token = document.querySelector(
          'meta[name="workbench-token"]',
        ).content;
        const result = await fetch("/api/" + route, {
          method: body ? "POST" : "GET",
          headers: {
            "X-Workbench-Token": token,
            ...(body ? { "Content-Type": "application/json" } : {}),
          },
          ...(body ? { body: JSON.stringify(body) } : {}),
        });
        const value = await result.json();
        if (!result.ok) throw new Error(value.error);
        return value;
      },
      { route, body },
    );
  }
  await page.locator('[data-page="builder"]').click();
  await page.locator("#build-seed").fill("77");
  await page.locator("#build-ensemble").selectOption("nvt");
  await page.locator("#build-steps").fill("30");
  await page.locator("#builder-generate").click();
  await info.waitFor();
  assert.match(await info.innerText(), /108 particles/);
  const generated = JSON.parse(await input.inputValue());
  assert.equal(generated.nvt.temperature, 0.8);
  await page.locator("#builder-scene").scrollIntoViewIfNeeded();
  async function visibleParticles() {
    await page.waitForFunction(() => {
      const canvas = document.querySelector("#builder-scene");
      if (canvas.width < 100 || canvas.height < 100) return false;
      const gl =
        canvas.dataset.renderer === "webgl" ? canvas.getContext("webgl") : null;
      let data;
      if (gl) {
        data = new Uint8Array(canvas.width * canvas.height * 4);
        gl.readPixels(
          0,
          0,
          canvas.width,
          canvas.height,
          gl.RGBA,
          gl.UNSIGNED_BYTE,
          data,
        );
      } else
        data = canvas
          .getContext("2d")
          .getImageData(0, 0, canvas.width, canvas.height).data;
      let colored = 0;
      for (let i = 0; i < data.length; i += 4)
        if (
          data[i + 3] > 0 &&
          data[i] > 110 &&
          data[i + 1] > 65 &&
          data[i + 2] < data[i] * 0.9
        )
          colored++;
      return colored > 500;
    });
  }
  await visibleParticles();
  let fallbackChecked = false;
  if (
    (await page.locator("#builder-scene").getAttribute("data-renderer")) ===
    "webgl"
  ) {
    await page.evaluate(() =>
      document
        .querySelector("#builder-scene")
        .getContext("webgl")
        .getExtension("WEBGL_lose_context")
        .loseContext(),
    );
    await page.waitForFunction(
      () =>
        document.querySelector("#builder-scene").dataset.renderer === "canvas",
    );
    await visibleParticles();
    fallbackChecked = true;
  }
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: output + "/system-builder.png" });
  await input.fill('{"version":1,"positions":[],"potentials":{}}');
  await page.locator("#builder-validate").click();
  await page.locator(".builder-error").waitFor();
  assert.match(await message.innerText(), /positions/);
  assert.equal(await info.count(), 0);
  generated.types = Array(generated.positions.length).fill(2);
  generated.charges = Array(generated.positions.length).fill(0.1);
  await input.fill(JSON.stringify(generated));
  await page.locator("#builder-path").fill("inputs/browser-created.json");
  await page.locator("#builder-save").click();
  await page.locator("#builder-use").waitFor({ state: "visible" });
  await page.waitForFunction(
    () => !document.querySelector("#builder-use").disabled,
  );
  const original = (
    await api("builder/load", { path: "inputs/browser-created.json" })
  ).document;
  await page.locator("#builder-use").click();
  await page.locator("#page-simulate").waitFor({ state: "visible" });
  assert.equal(
    await page.locator("#input").inputValue(),
    "inputs/browser-created.json",
  );
  await page.locator("#output").fill("runs/browser-created");
  await page.locator("#record").fill("10");
  await page.locator("#run").click();
  let run;
  const deadline = Date.now() + 60000;
  while (Date.now() < deadline) {
    run = await api("status");
    if (run.status === "failed") throw new Error(run.error);
    if (
      !run.active &&
      run.status === "completed" &&
      run.output === "runs/browser-created" &&
      run.samples.at(-1)?.step === 30
    )
      break;
    await page.waitForTimeout(100);
  }
  assert.equal(run.status, "completed");
  assert.equal(run.samples.at(-1).step, 30);
  assert.deepEqual(run.frame_steps, [0, 10, 20, 30]);
  await page.locator('[data-page="builder"]').click();
  assert.deepEqual(JSON.parse(await input.inputValue()), generated);
  await page.getByText("Load or upload a file", { exact: true }).click();
  await page.locator("#builder-load").click();
  await page.waitForFunction(
    () => !document.querySelector("#browser-path").disabled,
  );
  await page.locator("#browser-path").fill("inputs");
  await page.locator("#browser-go").click();
  await page
    .getByRole("button", { name: "JSON browser-created.json", exact: true })
    .click();
  await page.waitForFunction(
    () =>
      document.querySelector("#builder-path").value ===
      "inputs/browser-created-copy.json",
  );
  await page.locator("#browser").waitFor({ state: "hidden" });
  assert.equal(
    await page.locator("#builder-path").inputValue(),
    "inputs/browser-created-copy.json",
  );
  const copy = JSON.parse(await input.inputValue());
  assert.deepEqual(copy.types, generated.types);
  assert.deepEqual(copy.charges, generated.charges);
  copy.steps = 40;
  await input.fill(JSON.stringify(copy));
  await page.locator("#builder-save").click();
  await page.waitForFunction(
    () => !document.querySelector("#builder-use").disabled,
  );
  assert.equal(
    (await api("builder/load", { path: "inputs/browser-created.json" }))
      .document,
    original,
  );
  await page.locator("#builder-path").fill("inputs/browser-created.json");
  await page.locator("#builder-save").click();
  await page.locator(".builder-error").waitFor();
  assert.match(await message.innerText(), /already exists/);
  await page
    .locator("#builder-upload-path")
    .fill("structures/browser-argon.xyz");
  await page.locator("#builder-upload").setInputFiles({
    name: "argon.xyz",
    mimeType: "text/plain",
    buffer: Buffer.from("2\nMy structure\nAr 0 0 0\nAr 1.4 0 0\n"),
  });
  await page.waitForFunction(
    () =>
      document.querySelector("#builder-source").value ===
      "structures/browser-argon.xyz",
  );
  await page.getByText("Import a structure", { exact: true }).click();
  await page.locator("#builder-path").fill("inputs/browser-import.json");
  await page.locator("#builder-format").selectOption("xyz");
  await page
    .locator("#builder-import-options")
    .fill('{"mass_by_element":[["Ar",1]]}');
  await page.locator("#builder-import").click();
  await page.waitForFunction(() =>
    document
      .querySelector("#builder-document")
      .value.includes("browser-argon.xyz"),
  );
  assert.deepEqual(JSON.parse(await input.inputValue()).potentials, {});
  await page.locator("#builder-validate").click();
  await info.waitFor();
  assert.match(await info.innerText(), /2 particles/);
  await page.locator("#builder-save").click();
  await page.waitForFunction(
    () => !document.querySelector("#builder-use").disabled,
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => window.scrollTo(0, 0));
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  );
  await page.screenshot({ path: output + "/system-builder-narrow.png" });
  assert.deepEqual(errors, []);
  writeFileSync(
    output + "/verification.json",
    JSON.stringify(
      {
        passed: true,
        initial_particles_visible: true,
        generated_particles: 108,
        ensemble: "nvt",
        actual_steps: 30,
        recorded_frames: 4,
        imported_particles: 2,
        upload: true,
        original_preserved: true,
        advanced_fields_preserved: true,
        invalid_input_rejected: true,
        overwrite_rejected: true,
        narrow_width: 390,
        webgl_fallback_checked: fallbackChecked,
        browser_errors: errors,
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
