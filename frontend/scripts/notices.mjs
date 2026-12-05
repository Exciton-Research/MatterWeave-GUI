import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const lockText = readFileSync(join(root, "package-lock.json"), "utf8");
const lock = JSON.parse(lockText);
const direct = Object.keys(
  JSON.parse(readFileSync(join(root, "package.json"), "utf8")).dependencies,
);
const names = [
  ...new Set([
    ...direct,
    "@kurkle/color",
    "scheduler",
    "styled-jsx",
    "@swc/helpers",
    "tslib",
  ]),
].sort();
const legal = /^(?:licen[sc]e|notice|copying|copyright)(?:[._-].*)?$/i;
const sections = [
  "# Frontend third-party notices",
  "Generated from installed packages and the pinned npm lockfile. Upstream license text is preserved, with LF line endings and trailing whitespace removed.",
  `Lockfile SHA-256: ${createHash("sha256").update(lockText).digest("hex")}`,
  "These dependencies retain their own licenses. The conservative inventory also retains Next.js vendored notices, including tools that may not appear in an individual browser bundle. Python dependencies and native build tools are not redistributed in the static frontend.",
];
function append(directory, relative, heading) {
  const text = readFileSync(join(directory, relative), "utf8")
    .replace(/\r\n?/g, "\n")
    .replace(/[ \t]+$/gm, "")
    .trimEnd();
  if (!text) throw new Error("Empty upstream license: " + heading);
  sections.push(`## ${heading}\n\n\`\`\`\`text\n${text}\n\`\`\`\``);
}
for (const name of names) {
  const directory = join(root, "node_modules", name),
    info = JSON.parse(readFileSync(join(directory, "package.json"), "utf8"));
  if (info.version !== lock.packages["node_modules/" + name]?.version)
    throw new Error("Installed version differs from lockfile: " + name);
  const files = readdirSync(directory)
    .filter((name) => legal.test(name))
    .sort();
  if (!files.length) throw new Error("Missing upstream license: " + name);
  for (const file of files)
    append(directory, file, `${name} ${info.version}/${file}`);
}
function walk(directory, prefix = "") {
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    const name = prefix + entry.name;
    if (entry.isDirectory()) walk(join(directory, entry.name), name + "/");
    else if (entry.isFile() && legal.test(entry.name))
      append(directory, entry.name, "next/dist/compiled/" + name);
  }
}
walk(join(root, "node_modules/next/dist/compiled"));
const output = sections.join("\n\n") + "\n";
const destination = join(root, "THIRD_PARTY_NOTICES.md");
if (process.argv.includes("--check")) {
  if (readFileSync(destination, "utf8") !== output)
    throw new Error("Regenerate notices after dependency changes");
} else writeFileSync(destination, output);
console.log("Frontend notices match installed dependencies.");
