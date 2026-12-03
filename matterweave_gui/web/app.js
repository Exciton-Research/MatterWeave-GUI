import { ParticleScene } from "./scene.js";
const $ = (id) => document.getElementById(id),
  token = document.querySelector('meta[name="workbench-token"]').content;
let current = null,
  frame = null,
  frameIndex = -1,
  requested = 0,
  fetchingFrame = false,
  pendingFrame = null,
  playing = false,
  lastPlay = 0,
  polling = false,
  starting = false,
  browseMode = "input",
  browseFolder = ".",
  recent = [];
const scene = new ParticleScene($("scene"));
$("render-mode").textContent = scene.mode;
const fmt = (value, digits = 5) =>
  Number.isFinite(value)
    ? Number(value.toPrecision(digits)).toLocaleString("en-US", {
        maximumFractionDigits: 8,
      })
    : "--";
const text = (tag, value, cls) => {
  const e = document.createElement(tag);
  e.textContent = value;
  if (cls) e.className = cls;
  return e;
};
async function api(path, body) {
  const response = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: {
      "X-Workbench-Token": token,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}
function error(message) {
  $("error").hidden = false;
  $("error").querySelector("span").textContent = message;
}
function action(fn) {
  return async (...args) => {
    try {
      await fn(...args);
    } catch (e) {
      error(e.message);
    }
  };
}
$("error").querySelector("button").onclick = () => {
  $("error").hidden = true;
};
function page(name) {
  for (const e of document.querySelectorAll("main>.page"))
    e.hidden = e.id !== "page-" + name;
  for (const b of document.querySelectorAll("[data-page]"))
    b.classList.toggle("selected", b.dataset.page === name);
  if (name === "studies") loadStudies();
  if (name === "runs") renderRecent();
  scene.draw();
  drawPlot();
}
document
  .querySelectorAll("[data-page]")
  .forEach((b) => (b.onclick = () => page(b.dataset.page)));
document
  .querySelectorAll("[data-goto]")
  .forEach((b) => (b.onclick = () => page(b.dataset.goto)));
document.querySelector(".brand").onclick = (e) => {
  e.preventDefault();
  page("start");
};
$("help").onclick = () => $("help-dialog").showModal();
$("help-close").onclick = () => $("help-dialog").close();
$("reset-camera").onclick = () => scene.reset();
$("toggle-inspector").onclick = () => {
  const e = $("page-simulate"),
    narrow = window.innerWidth <= 1150;
  e.classList.toggle(narrow ? "show-inspector" : "hide-inspector");
  $("toggle-inspector").setAttribute(
    "aria-expanded",
    String(
      narrow
        ? e.classList.contains("show-inspector")
        : !e.classList.contains("hide-inspector"),
    ),
  );
};
function defaultOutput() {
  return "runs/run-" + new Date().toISOString().replace(/[:.]/g, "-");
}
$("output").value = defaultOutput();
async function example() {
  const d = await api("example", {});
  $("input").value = d.path;
  $("resume").checked = false;
  $("steps").value = "";
  $("input-info").textContent =
    `${d.particles} particles | ${d.steps.toLocaleString()} steps | periodic cell | reduced input units`;
  $("output").value = defaultOutput();
  page("simulate");
}
["quick-fluid", "start-fluid", "library-fluid"].forEach(
  (id) => ($(id).onclick = action(example)),
);
$("validate").onclick = action(async () => {
  if ($("resume").checked) {
    $("input-info").textContent =
      "Checkpoint mode: choose an NPZ checkpoint and enter the number of additional steps.";
    return;
  }
  const d = await api("validate", { path: $("input").value });
  $("input-info").textContent =
    `${d.particles.toLocaleString()} particles | ${d.steps.toLocaleString()} steps | ${d.periodic ? "periodic" : "open boundaries"}${d.stages.length ? " | " + d.stages.map((s) => s[0]).join(" > ") : ""}`;
});
function integer(id, optional = false) {
  const raw = $(id).value;
  if (optional && !raw) return null;
  const n = Number(raw);
  if (!Number.isSafeInteger(n) || n < 0)
    throw new Error("Enter a nonnegative whole number for " + id);
  return n;
}
$("run").onclick = action(async () => {
  playing = false;
  const options = {
    path: $("input").value,
    output: $("output").value,
    resume: $("resume").checked,
    steps: integer("steps", true),
    workers: integer("workers"),
    record_every: integer("record"),
  };
  starting = true;
  $("run").disabled = true;
  try {
    const d = await api("start", options);
    $("follow").checked = true;
    frameIndex = -1;
    frame = null;
    update(d);
    remember(d.output);
  } finally {
    starting = false;
    $("run").disabled = !!current?.active;
  }
});
$("stop").onclick = action(async () => update(await api("stop", {})));
function remember(path) {
  if (!path) return;
  recent = [path, ...recent.filter((p) => p !== path)].slice(0, 12);
  try {
    localStorage.setItem("matterweave-recent", JSON.stringify(recent));
  } catch {}
  renderRecent();
}
try {
  recent = JSON.parse(localStorage.getItem("matterweave-recent") || "[]");
  if (!Array.isArray(recent)) recent = [];
  recent = recent.filter((p) => typeof p === "string");
} catch {}
function renderRecent() {
  const root = $("recent-runs");
  root.replaceChildren();
  if (!recent.length) {
    root.append(
      text(
        "p",
        "No recently opened runs. Browse a result directory to begin.",
        "muted",
      ),
    );
    return;
  }
  recent.forEach((path) => {
    const c = text("article", "");
    c.append(
      text("span", "LOCAL RESULT", "card-index"),
      text("h2", path.split("/").at(-1)),
      text("p", path, "path"),
    );
    const b = text("button", "Open result");
    b.onclick = action(() => openResult(path));
    c.append(b);
    root.append(c);
  });
}
async function openResult(path) {
  playing = false;
  frameIndex = -1;
  frame = null;
  update(await api("open", { path }));
  remember(path);
  page("simulate");
}
async function browse(mode, path = ".") {
  browseMode = mode;
  $("browser-title").textContent =
    mode === "result"
      ? "Open a saved result"
      : mode === "checkpoint"
        ? "Choose a checkpoint"
        : "Choose a run file";
  $("browser-select").hidden = mode !== "result";
  $("browser-hint").textContent =
    mode === "result"
      ? "Open a directory containing energies.csv."
      : "Select a file inside the workspace.";
  await browseAt(path);
  if (!$("browser").open) $("browser").showModal();
}
async function browseAt(path) {
  const d = await api("browse?path=" + encodeURIComponent(path));
  browseFolder = d.path;
  $("browser-path").value = d.path || ".";
  $("browser-up").disabled = d.parent === null;
  $("browser-up").onclick = action(() => browseAt(d.parent));
  const root = $("browser-items");
  root.replaceChildren();
  d.items.forEach((item) => {
    if (
      !item.directory &&
      ((browseMode === "checkpoint" && !item.name.endsWith(".npz")) ||
        (browseMode === "input" && !item.name.endsWith(".json")) ||
        browseMode === "result")
    )
      return;
    const b = text("button", "", "file-row");
    b.append(
      text(
        "span",
        item.directory ? "DIR" : item.name.endsWith(".npz") ? "NPZ" : "JSON",
      ),
      text("span", item.name),
    );
    b.onclick = action(async () => {
      if (item.directory) return browseAt(item.path);
      $("input").value = item.path;
      $("resume").checked = browseMode === "checkpoint";
      $("browser").close();
      page("simulate");
      $("validate").click();
    });
    root.append(b);
  });
  if (!root.childElementCount)
    root.append(text("p", "No matching files here.", "muted"));
}
$("browse-input").onclick = action(() =>
  browse($("resume").checked ? "checkpoint" : "input"),
);
["quick-open", "start-open", "runs-browse"].forEach(
  (id) => ($(id).onclick = action(() => browse("result"))),
);
$("library-input").onclick = action(() => browse("input"));
$("library-checkpoint").onclick = action(() => browse("checkpoint"));
$("browser-go").onclick = action(() => browseAt($("browser-path").value));
$("browser-path").onkeydown = (e) => {
  if (e.key === "Enter") $("browser-go").click();
};
$("browser-close").onclick = () => $("browser").close();
$("browser-select").onclick = action(async () => {
  await openResult(browseFolder);
  $("browser").close();
});
function timeFor(step) {
  return current?.metadata?.dt != null ? step * current.metadata.dt : null;
}
function update(data) {
  // A poll begun before a run/result change may arrive after its response.
  if (current && data.generation < current.generation) return;
  if (
    current &&
    data.generation === current.generation &&
    data.recorded_observations < current.recorded_observations
  )
    return;
  const changed = !current || current.generation !== data.generation;
  current = data;
  if (changed) {
    requested++;
    pendingFrame = null;
    frameIndex = -1;
    frame = null;
    $("analysis-result").textContent =
      "Saved runs only. Individual frames are not independent replicas.";
  }
  $("status").textContent = data.status;
  $("status").className = "badge " + data.status;
  $("run").disabled = data.active || starting;
  $("stop").disabled = !data.active || data.status === "stopping";
  $("run-title").textContent = data.output
    ? data.output.split("/").at(-1)
    : "Ready when you are";
  $("run-path").textContent = data.output || "No output selected";
  $("scene-title").textContent = data.output
    ? data.output.split("/").at(-1)
    : "Simulation workspace";
  const rows = data.samples,
    last = rows.at(-1),
    done = last?.step ?? 0,
    expected = data.expected_steps,
    advanced = done - (data.first_step ?? 0);
  const resumed = data.metadata.resumed;
  const progressStep = resumed ? advanced : done;
  $("progress").style.width = expected
    ? Math.min(100, (progressStep / expected) * 100) + "%"
    : data.status === "completed"
      ? "100%"
      : "0%";
  $("progress-label").textContent = last
    ? `Step ${done.toLocaleString()}${expected ? (resumed ? " | " + progressStep.toLocaleString() + " / " + expected.toLocaleString() + " advanced" : " / " + expected.toLocaleString()) : ""}`
    : data.indexing
      ? "Indexing saved data"
      : data.active
        ? "Waiting for completed steps"
        : "No run started";
  $("sample-count").textContent = rows.length
    ? `${data.recorded_observations || rows.length} observations`
    : "";
  const fields = last
    ? Object.keys(last).filter((k) => !["step", "elapsed_ps"].includes(k))
    : [];
  const selected = $("observable").value;
  if (
    fields.length &&
    Array.from($("observable").options)
      .map((o) => o.value)
      .join("|") !== fields.join("|")
  ) {
    const select = $("observable");
    select.replaceChildren(
      ...fields.map((k) => {
        const o = text("option", k.replaceAll("_", " "));
        o.value = k;
        return o;
      }),
    );
    select.value = fields.includes(selected) ? selected : fields[0];
  }
  const metrics = $("metrics");
  metrics.replaceChildren();
  ["temperature", "total", "potential", "pressure"].forEach((k) => {
    const e = text("div", "", "metric");
    e.append(
      text("label", k.replace("_", " ")),
      text("strong", fmt(last?.[k])),
      text(
        "small",
        Number.isFinite(last?.[k])
          ? data.metadata.units?.[k] || "input units"
          : "Not recorded",
      ),
    );
    metrics.append(e);
  });
  const n = data.frame_steps.length;
  $("timeline").max = String(Math.max(0, n - 1));
  for (const id of ["play", "previous", "next", "timeline"])
    $(id).disabled = !n;
  $("empty-scene").hidden = !!frame;
  if (!frame && data.indexing)
    $("frame-label").textContent = "Indexing saved frames";
  if (data.error) error(data.error);
  $("log").textContent =
    JSON.stringify(data.metadata, null, 2) + "\n" + data.logs.join("\n");
  if (
    n &&
    (frameIndex < 0 ||
      ($("follow").checked && !playing && frameIndex !== n - 1))
  )
    showFrame($("follow").checked ? n - 1 : 0);
  drawPlot();
}
async function showFrame(index) {
  if (!current?.frame_steps.length) return false;
  if (fetchingFrame) {
    pendingFrame = index;
    return false;
  }
  index = Math.max(0, Math.min(index, current.frame_steps.length - 1));
  const generation = current.generation,
    sequence = ++requested;
  fetchingFrame = true;
  try {
    const d = await api(`frame?index=${index}&generation=${generation}`);
    if (sequence !== requested || current.generation !== d.generation)
      return false;
    frame = d;
    frameIndex = d.index;
    scene.setFrame(d);
    $("empty-scene").hidden = true;
    $("timeline").value = String(frameIndex);
    $("particle-count").textContent =
      `${d.positions.length.toLocaleString()} particles | ${d.corners.length ? "recorded cell" : "open boundaries"}`;
    $("frame-label").textContent =
      `${frameIndex + 1}/${current.frame_steps.length} | step ${d.step.toLocaleString()}`;
    const t = d.elapsed_ps ?? timeFor(d.step),
      dl = $("frame-info");
    dl.replaceChildren();
    [
      ["Step", d.step.toLocaleString()],
      [
        "Physical time",
        t == null
          ? "Not recorded"
          : fmt(t) +
            " " +
            (d.elapsed_ps != null
              ? "ps elapsed"
              : current.metadata.time_unit || "input units"),
      ],
      [
        "Cell",
        d.corners.length
          ? d.periodic?.every(Boolean)
            ? "Recorded periodic cell"
            : "Recorded mixed-boundary cell"
          : "Open boundaries",
      ],
    ].forEach(([k, v]) => dl.append(text("dt", k), text("dd", v)));
    drawPlot();
    return true;
  } catch (e) {
    if (
      generation !== current?.generation ||
      sequence !== requested ||
      e.message.startsWith("Result changed")
    )
      return false;
    error(e.message);
    return false;
  } finally {
    fetchingFrame = false;
    if (pendingFrame !== null) {
      const next = pendingFrame;
      pendingFrame = null;
      if (next !== frameIndex) showFrame(next);
    }
  }
}
$("timeline").oninput = () => {
  $("follow").checked = false;
  playing = false;
  showFrame(Number($("timeline").value));
};
$("previous").onclick = () => {
  $("follow").checked = false;
  playing = false;
  showFrame(frameIndex - 1);
};
$("next").onclick = () => {
  $("follow").checked = false;
  playing = false;
  showFrame(frameIndex + 1);
};
$("play").onclick = () => {
  playing = !playing;
  $("follow").checked = false;
  if (playing && frameIndex === current.frame_steps.length - 1) showFrame(0);
};
function animate(now) {
  $("play").textContent = playing ? "II" : "\u25b6";
  $("play").setAttribute(
    "aria-label",
    playing ? "Pause recorded trajectory" : "Play recorded trajectory",
  );
  if (
    playing &&
    !fetchingFrame &&
    now - lastPlay > 1000 / Number($("fps").value)
  ) {
    lastPlay = now;
    if (frameIndex + 1 < current.frame_steps.length) showFrame(frameIndex + 1);
    else playing = false;
  }
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);
function drawPlot() {
  const canvas = $("plot"),
    rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const dpr = Math.min(devicePixelRatio || 1, 2);
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const w = rect.width,
    h = rect.height,
    key = $("observable").value;
  const rows = (current?.samples || []).filter((r) => Number.isFinite(r[key])),
    unit = current?.metadata.units?.[key] || "input units";
  $("chart-title").textContent = key.replaceAll("_", " ");
  ctx.font = "9px monospace";
  ctx.fillStyle = "#859bb9";
  if (!rows.length) {
    ctx.fillText("No recorded values for this observable", 8, h / 2);
    return;
  }
  const physical = current.metadata.dt != null,
    x = (r) =>
      r.elapsed_ps ?? (physical ? r.step * current.metadata.dt : r.step),
    xs = rows.map(x),
    ys = rows.map((r) => r[key]);
  let lo = Math.min(...ys),
    hi = Math.max(...ys);
  const pad = (hi - lo || Math.abs(hi) * 0.02 || 1) * 0.12;
  lo -= pad;
  hi += pad;
  const left = 56,
    right = w - 8,
    top = 15,
    bottom = h - 21,
    xmin = xs[0],
    xmax = xs.at(-1),
    px = (v) => left + ((v - xmin) / (xmax - xmin || 1)) * (right - left),
    py = (v) => bottom - ((v - lo) / (hi - lo)) * (bottom - top);
  ctx.lineWidth = 1;
  for (let i = 0; i < 3; i++) {
    const v = lo + ((hi - lo) * i) / 2,
      y = py(v);
    ctx.strokeStyle = "#283448";
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(right, y);
    ctx.stroke();
    ctx.fillStyle = "#91a7c5";
    ctx.fillText(fmt(v, 4), 0, y + 3);
  }
  ctx.strokeStyle = "#709fff";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  rows.forEach((r, i) =>
    i ? ctx.lineTo(px(xs[i]), py(r[key])) : ctx.moveTo(px(xs[i]), py(r[key])),
  );
  ctx.stroke();
  if (frame) {
    const selected =
      rows[0].elapsed_ps != null
        ? (frame.elapsed_ps ?? frame.step * (current.metadata.dt || 0))
        : physical
          ? frame.step * current.metadata.dt
          : frame.step;
    if (selected >= xmin && selected <= xmax) {
      ctx.setLineDash([3, 3]);
      ctx.strokeStyle = "#d0aa75";
      ctx.beginPath();
      ctx.moveTo(px(selected), top);
      ctx.lineTo(px(selected), bottom);
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }
  ctx.fillStyle = "#91a7c5";
  ctx.fillText(fmt(xmin, 4), left, h - 5);
  ctx.textAlign = "right";
  ctx.fillText(fmt(xmax, 4), right, h - 5);
  ctx.textAlign = "left";
  $("plot-caption").textContent =
    `${unit} | ${rows[0].elapsed_ps != null ? "elapsed ps" : physical ? "simulation time (" + (current.metadata.time_unit || "input units") + ")" : "integration step"} | display sample; full data retained`;
  $("plot-range").textContent =
    rows.length.toLocaleString() + " display points";
}
$("observable").onchange = () => drawPlot();
new ResizeObserver(drawPlot).observe($("plot"));
$("analyze").onclick = action(async () => {
  const d = await api("analysis", {
    key: $("observable").value,
    start: integer("analysis-start"),
    end: integer("analysis-end", true),
    block: integer("block", true),
  });
  const e = $("analysis-result");
  e.replaceChildren(
    text("div", `Mean ${fmt(d.mean)} | SD ${fmt(d.sample_sd)}`),
    text("div", `${d.observations} observations in the selected interval`),
    text(
      "div",
      d.block_standard_error == null
        ? "Block uncertainty unavailable"
        : `Block standard error ${fmt(d.block_standard_error)}; complete blocks assumed independent`,
    ),
  );
});
$("download").onclick = action(async () => {
  if (!current?.output) throw new Error("Open a saved run first");
  let name = "energies.csv";
  let response = await fetch(
    "/api/download?path=" + encodeURIComponent(current.output + "/" + name),
    { headers: { "X-Workbench-Token": token } },
  );
  if (!response.ok) {
    name += ".gz";
    response = await fetch(
      "/api/download?path=" + encodeURIComponent(current.output + "/" + name),
      { headers: { "X-Workbench-Token": token } },
    );
  }
  if (!response.ok) throw new Error((await response.json()).error);
  const blob = await response.blob(),
    url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
});
async function loadStudies() {
  try {
    const d = await api("studies"),
      root = $("studies-list");
    root.replaceChildren();
    if (!d.studies.length)
      root.append(
        text(
          "p",
          "Choose a workspace containing the MatterWeave checkout to view registered studies.",
          "muted",
        ),
      );
    for (const s of d.studies) {
      const c = text("article", "", "study-card");
      c.append(
        text("span", s.name.toUpperCase(), "card-index"),
        text("h2", s.study),
      );
      const grid = text("div", "", "study-grid");
      for (const [v, label] of [
        [s.replicas, "parents per reference group"],
        [s.new_independent_parents ?? "--", "new independent parents"],
        [s.completed_local ?? "--", "completed local cases"],
      ]) {
        const item = text("div", "");
        item.append(text("strong", String(v)), text("span", label));
        grid.append(item);
      }
      c.append(
        grid,
        text("p", s.scope || "Read the registered protocol for scope."),
        text(
          "p",
          s.stopping || "Fixed study definitions and retained outcomes.",
          "small",
        ),
      );
      const details = text("details", "");
      details.append(
        text("summary", "Protocol and available evidence"),
        text("pre", [s.protocol, ...s.available_reports].join("\n")),
      );
      c.append(details);
      if (s.name !== "copper-ensemble") {
        const button = text("button", "Inspect recorded comparisons");
        button.onclick = action(async () => {
          const r = await api(
            "study-result?name=" + encodeURIComponent(s.name),
          );
          let view = c.querySelector(".comparison-report");
          if (!view) {
            view = text("div", "", "comparison-report");
            c.append(view);
          }
          view.replaceChildren(text("p", r.status, "muted"));
          if (r.interactions.length) {
            view.append(text("h2", "Full interaction I = A - B + C - D"));
            for (const interaction of r.interactions) {
              const d = interaction.result,
                v = d.estimate,
                box = text("div", "", "note");
              box.append(
                text(
                  "strong",
                  `${interaction.model} | ${interaction.sampler} | N=${interaction.particles}`,
                ),
                text(
                  "p",
                  `${fmt(v.mean, 6)} [${fmt(v.lower, 6)}, ${fmt(v.upper, 6)}] GPa | ${d.interaction.replaceAll("_", " ")}`,
                ),
              );
              for (const [name, component] of Object.entries(
                interaction.components,
              )) {
                const e = component.estimate;
                box.append(
                  text(
                    "p",
                    `${name.replaceAll("_", " ")}: ${fmt(e.mean, 6)} [${fmt(e.lower, 6)}, ${fmt(e.upper, 6)}] GPa`,
                    "small",
                  ),
                );
              }
              view.append(box);
            }
          }
          if (r.diagnostics.length) {
            const scroll = text("div", "", "table-scroll"),
              table = text("table", ""),
              head = document.createElement("thead"),
              tr = document.createElement("tr");
            for (const label of [
              "Comparison",
              "Condition",
              "Mean [95% interval], GPa",
              "Decision",
            ])
              tr.append(text("th", label));
            head.append(tr);
            table.append(head);
            const body = document.createElement("tbody");
            for (const d of r.diagnostics) {
              const tr = document.createElement("tr"),
                v = d.estimate;
              tr.append(
                text("td", d.label),
                text("td", d.context.filter((x) => x !== "").join(" / ")),
                text(
                  "td",
                  `${fmt(v.mean, 6)} [${fmt(v.lower, 6)}, ${fmt(v.upper, 6)}]`,
                ),
                text(
                  "td",
                  d.comparison.replaceAll("_", " "),
                  "decision " + d.comparison,
                ),
              );
              body.append(tr);
            }
            table.append(body);
            scroll.append(table);
            view.append(scroll);
          }
        });
        c.append(button);
      }
      root.append(c);
    }
  } catch (e) {
    error(e.message);
  }
}
$("refresh-studies").onclick = loadStudies;
async function poll() {
  if (polling) return;
  polling = true;
  try {
    update(await api("status"));
    $("connection").textContent = "Connected to local engine";
  } catch (e) {
    $("connection").textContent = "Connection lost; retrying";
  } finally {
    polling = false;
    setTimeout(poll, 750);
  }
}
action(async () => {
  const c = await api("config");
  $("workspace-label").textContent = c.workspace;
  if (!c.arrays)
    $("input-info").textContent =
      "Reference backend available. Install matterweave[arrays] for checkpoints, NVT/NPT and multiple workers.";
  poll();
})();
