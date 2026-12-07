import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { once } from "node:events";
const require = createRequire(import.meta.url);
const ts = require("../frontend/node_modules/typescript");
const gui = process.env.MOVIE_GUI,
  out = process.env.MOVIE_OUT;
const source = readFileSync(join(gui, "frontend/src/scene.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;
writeFileSync(join(out, "scene.mjs"), compiled);
const sha = (data) => createHash("sha256").update(data).digest("hex");
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE || "playwright"
);
const browser = await chromium.launch({
  ...(process.env.CHROMIUM_EXECUTABLE
    ? { executablePath: process.env.CHROMIUM_EXECUTABLE }
    : {}),
  args: JSON.parse(process.env.CHROMIUM_ARGS_JSON || "[]"),
});
try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 800 },
    deviceScaleFactor: 1,
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(process.argv[2], { waitUntil: "networkidle" });
  await page.waitForFunction(() => window.movieReady === true);
  const plan = await (
    await page.request.get(process.argv[2] + "/plan.json")
  ).json();
  for (const item of plan) {
    let stderr = "";
    const writer = spawn(
      process.env.FFMPEG_BINARY,
      [
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-n",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "-framerate",
        String(item.fps),
        "-i",
        "pipe:0",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-an",
        join(out, item.name + ".mp4"),
      ],
      { stdio: ["pipe", "ignore", "pipe"] },
    );
    writer.stderr.on("data", (chunk) => {
      stderr = (stderr + chunk.toString()).slice(-8000);
    });
    const closed = once(writer, "close");
    writer.stdin.on("error", () => {});
    const rendered = [];
    const posterIndices = new Set([
      0,
      Math.floor(item.steps.length / 2),
      item.steps.length - 1,
    ]);
    try {
      for (let index = 0; index < item.steps.length; index++) {
        const response = await page.request.get(
          process.argv[2] +
            "/frame?name=" +
            encodeURIComponent(item.name) +
            "&index=" +
            index,
        );
        assert(response.ok());
        const record = await response.json();
        const view = await page.evaluate(
          async ({ item, record }) => window.renderRecorded(item, record),
          { item, record },
        );
        assert.equal(view.step, item.steps[index]);
        assert.equal(view.time, item.elapsed_ps[index]);
        assert.equal(view.time_unit, item.time_unit || "ps");
        assert.equal(view.particles, item.particles);
        assert.equal(view.renderer, "WebGL particle centers");
        const png = await page.screenshot({ type: "png" });
        if (posterIndices.has(index))
          writeFileSync(join(out, item.name + "-" + index + ".png"), png);
        if (index === 0) writeFileSync(join(out, item.name + ".png"), png);
        rendered.push({
          index,
          source_index: record.source_index,
          step: record.step,
          elapsed_ps: record.elapsed_ps,
          positions_sha256: record.positions_sha256,
          png_sha256: sha(png),
        });
        if (!writer.stdin.write(png)) await once(writer.stdin, "drain");
        if (index % 64 === 0)
          console.log(item.name, index + 1, "/", item.steps.length);
      }
    } finally {
      writer.stdin.end();
    }
    const [code] = await closed;
    if (code !== 0) throw new Error("FFmpeg: " + stderr);
    assert.deepEqual(errors, []);
    writeFileSync(
      join(out, item.name + ".json"),
      JSON.stringify(
        {
          schema: "matterweave-webgl-movie-v1",
          ...item,
          renderer: "Unchanged browser ParticleScene",
          scene_source_sha256: sha(source),
          compiled_scene_sha256: sha(compiled),
          camera: { yaw: 0.62, pitch: 0.38, zoom: 1, fixed: true },
          interpolation: false,
          display_radii: "arbitrary",
          canvas: [1280, 800],
          frames: rendered,
          video_sha256: sha(readFileSync(join(out, item.name + ".mp4"))),
          console_errors: errors,
        },
        null,
        2,
      ) + "\n",
    );
    console.log("Completed", item.name, item.steps.length, "frames");
  }
} finally {
  await browser.close();
}
