import { createHash } from "node:crypto";
import {
  cpSync,
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  renameSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const destination = resolve(root, "../matterweave_gui/web");
const staging = destination + ".next-build";
const files = (directory) =>
  readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    return entry.isDirectory() ? files(path) : [path];
  });
const digest = (path) =>
  createHash("sha256").update(readFileSync(path)).digest("hex");
const html = readFileSync(join(root, "out/index.html"), "utf8");
if (!html.includes("__TOKEN__") || !html.includes("/_next/static/"))
  throw new Error("A complete Next.js export is required");
if (existsSync(staging))
  throw new Error(
    "Remove the retained incomplete web.next-build directory before rebuilding",
  );
mkdirSync(staging);
cpSync(join(root, "out/index.html"), join(staging, "index.html"));
cpSync(join(root, "out/404.html"), join(staging, "404.html"));
cpSync(join(root, "out/_next"), join(staging, "_next"), { recursive: true });
// The Python example loader continues to use its original, fixed input.
cpSync(join(destination, "fluid.json"), join(staging, "fluid.json"));
cpSync(
  join(root, "THIRD_PARTY_NOTICES.md"),
  join(staging, "THIRD_PARTY_NOTICES.md"),
);
const sources = Object.fromEntries(
  ["app", "src", "scripts"]
    .flatMap((name) => files(join(root, name)))
    .concat(
      [
        "package.json",
        "package-lock.json",
        "next.config.ts",
        "tsconfig.json",
      ].map((name) => join(root, name)),
    )
    .sort()
    .map((path) => [relative(root, path).replaceAll("\\", "/"), digest(path)]),
);
const artifacts = Object.fromEntries(
  files(staging)
    .sort()
    .map((path) => [
      relative(staging, path).replaceAll("\\", "/"),
      digest(path),
    ]),
);
const packages = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
writeFileSync(
  join(staging, "frontend-manifest.json"),
  JSON.stringify(
    {
      framework: "Next.js static export",
      dependencies: packages.dependencies,
      sources_sha256: sources,
      artifacts_sha256: artifacts,
    },
    null,
    2,
  ) + "\n",
);
// Validation happens before replacing the previous runnable bundle.
const previous = destination + ".previous";
if (existsSync(previous))
  throw new Error("A previous bundle is retained at " + previous);
renameSync(destination, previous);
try {
  renameSync(staging, destination);
} catch (error) {
  renameSync(previous, destination);
  throw error;
}
rmSync(previous, { recursive: true });
console.log(
  `Packaged ${Object.keys(artifacts).length} static assets for the Python runtime.`,
);
