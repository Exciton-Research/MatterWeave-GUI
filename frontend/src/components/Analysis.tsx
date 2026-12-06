"use client";

import { useEffect, useRef, useState } from "react";
import { Chart, registerables, type Plugin } from "chart.js";
import { api, downloadFile } from "../api";
import { FileBrowser } from "./FileBrowser";
import type { BrowseMode } from "../types";
import { fmt } from "../format";

Chart.register(...registerables);
type Bounds = { mean: number; lower: number; upper: number };
type Curve = { label: string; points: (Bounds & { parameter: number })[] };
type Mode = {
  xlabel: string;
  curves: Curve[];
  references: (Bounds & { label: string })[];
};
type Entry = {
  label: string;
  modes?: Record<string, Mode>;
  checks?: (Bounds & {
    name: string;
    within_margin: boolean;
    margin: number;
  })[];
  note?: string;
  source_sha256?: string;
  definition_sha256?: string;
  states?: Record<string, Bounds>;
  contrasts?: Record<string, Bounds>;
  fractions?: Record<string, Bounds | null>;
};
type Case = {
  name: string;
  status: string;
  result_directory: string;
  [key: string]: unknown;
};
type Study = {
  cases: Record<string, Case>;
  limitations: string;
  failed: number;
};
type Comparison = {
  key: string;
  unit: string;
  means: number[];
  interval: (Bounds & { replicas: number }) | null;
  note: string;
  x_scale: number;
  x_label: string;
  series: { label: string; rows: Record<string, number>[] }[];
};
type Task = { id: string; status: string; path: string; error?: string };
const colors = [
  "#78adff",
  "#f1b36c",
  "#75d4b1",
  "#ce9cff",
  "#ed8c9b",
  "#c6d575",
  "#8bdaea",
  "#d6b59d",
];
const interval = (value: Bounds | null) =>
  value
    ? `${fmt(value.mean, 6)} [${fmt(value.lower, 6)}, ${fmt(value.upper, 6)}]`
    : "Withheld: total interval includes zero";

function AnalysisChart({
  view,
  comparison,
}: {
  view?: Mode;
  comparison?: Comparison | null;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (!canvas.current || (!view && !comparison)) return;
    const curves = view?.curves ?? [];
    const refs = view?.references ?? [];
    const all = curves.flatMap((curve) => curve.points.map((p) => p.parameter));
    const low = Math.min(...all),
      high = Math.max(...all);
    const ranges: Plugin<"line"> = {
      id: "recordedIntervals",
      afterDatasetsDraw(chart) {
        const ctx = chart.ctx;
        ctx.save();
        curves.forEach((curve, i) => {
          ctx.strokeStyle = colors[i % colors.length];
          for (const p of curve.points) {
            const x = chart.scales.x.getPixelForValue(p.parameter),
              a = chart.scales.y.getPixelForValue(p.lower),
              b = chart.scales.y.getPixelForValue(p.upper);
            ctx.beginPath();
            ctx.moveTo(x, a);
            ctx.lineTo(x, b);
            ctx.moveTo(x - 4, a);
            ctx.lineTo(x + 4, a);
            ctx.moveTo(x - 4, b);
            ctx.lineTo(x + 4, b);
            ctx.stroke();
          }
        });
        refs.forEach((ref, i) => {
          ctx.fillStyle = colors[(i + curves.length) % colors.length];
          ctx.globalAlpha = 0.1;
          const a = chart.scales.y.getPixelForValue(ref.upper),
            b = chart.scales.y.getPixelForValue(ref.lower);
          ctx.fillRect(chart.chartArea.left, a, chart.chartArea.width, b - a);
        });
        ctx.restore();
      },
    };
    const datasets = comparison
      ? comparison.series.map((s, i) => ({
          label: s.label,
          data: s.rows
            .filter((r) => Number.isFinite(r[comparison.key]))
            .map((r) => ({
              x: r.step * comparison.x_scale,
              y: r[comparison.key],
            })),
          borderColor: colors[i % colors.length],
          pointRadius: 0,
        }))
      : [
          ...curves.map((s, i) => ({
            label: s.label,
            data: s.points.map((p) => ({ x: p.parameter, y: p.mean })),
            borderColor: colors[i % colors.length],
            pointRadius: 3,
          })),
          ...refs.map((s, i) => ({
            label: s.label,
            data: [
              { x: low, y: s.mean },
              { x: high, y: s.mean },
            ],
            borderColor: colors[(i + curves.length) % colors.length],
            borderDash: [5, 4],
            pointRadius: 0,
          })),
          // Include the actual interval limits in the axis range.
          {
            label: "",
            data: [
              ...curves.flatMap((s) =>
                s.points.flatMap((p) => [
                  { x: p.parameter, y: p.lower },
                  { x: p.parameter, y: p.upper },
                ]),
              ),
              ...refs.flatMap((r) => [
                { x: low, y: r.lower },
                { x: high, y: r.upper },
              ]),
            ],
            showLine: false,
            pointRadius: 0,
            borderColor: "transparent",
          },
        ];
    const chart = new Chart(canvas.current, {
      type: "line",
      data: { datasets },
      plugins: [ranges],
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        parsing: false,
        plugins: {
          legend: {
            labels: { color: "#b7c9df", filter: (item) => !!item.text },
          },
        },
        scales: {
          x: {
            type: view ? "logarithmic" : "linear",
            title: {
              display: true,
              text: view?.xlabel || comparison?.x_label,
              color: "#b7c9df",
            },
            ticks: {
              color: "#b7c9df",
              maxTicksLimit: 7,
              maxRotation: 0,
              callback: (value) =>
                view ? Number(value).toExponential(0) : fmt(Number(value), 4),
            },
          },
          y: {
            title: {
              display: true,
              text: view ? "GPa" : comparison?.unit,
              color: "#b7c9df",
            },
            ticks: { color: "#b7c9df" },
          },
        },
      },
    });
    return () => chart.destroy();
  }, [view, comparison]);
  return (
    <div className="analysis-chart">
      <canvas
        ref={canvas}
        aria-label="Recorded analysis with uncertainty bounds"
      />
    </div>
  );
}

export function Analysis({
  active,
  currentOutput,
  onOpen,
  onError,
}: {
  active: boolean;
  currentOutput?: string | null;
  onOpen: (path: string) => Promise<void>;
  onError: (message: string) => void;
}) {
  const [browsing, setBrowsing] = useState<BrowseMode | null>(null);
  const [kind, setKind] = useState("experiments");
  const [path, setPath] = useState("");
  const [loaded, setLoaded] = useState("");
  const [study, setStudy] = useState<Study | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [choice, setChoice] = useState(0);
  const [mode, setMode] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [key, setKey] = useState("temperature");
  const [start, setStart] = useState("0");
  const [end, setEnd] = useState("");
  const [block, setBlock] = useState("");
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [sampling, setSampling] = useState<{
    caption: string;
    record: {
      observed: Record<
        string,
        { mean: number; sample_variance: number | null; observations: number }
      >;
    };
    rows: Record<string, number>[];
    metadata: {
      dt?: number;
      time_unit?: string;
      units?: Record<string, string>;
    };
  } | null>(null);
  const [movieSource, setMovieSource] = useState("");
  const [destination, setDestination] = useState("");
  const [task, setTask] = useState<Task | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadedKind, setLoadedKind] = useState("");
  const entry = entries[choice];
  const view = entry?.modes?.[mode];
  const act = (f: () => Promise<void>) => {
    setBusy(true);
    void f()
      .catch((e) => onError(String(e.message || e)))
      .finally(() => setBusy(false));
  };
  const window = () => {
    const parse = (text: string, label: string) => {
      const value = Number(text);
      if (!Number.isSafeInteger(value) || value < 0)
        throw new Error(`${label} must be a nonnegative integer`);
      return value;
    };
    return {
      discard_step: parse(start, "Start"),
      end_step: end ? parse(end, "End") : null,
      block_steps: block ? parse(block, "Block length") : null,
    };
  };
  useEffect(() => {
    if (!task || task.status !== "running") return;
    const timer = setInterval(() => {
      void api<Task>("export-status?id=" + task.id)
        .then(setTask)
        .catch((e) => onError(e.message));
    }, 500);
    return () => clearInterval(timer);
  }, [task, onError]);
  async function load() {
    setComparison(null);
    setEntries([]);
    setStudy(null);
    setSampling(null);
    setSelected([]);
    setFilters({});
    setLoadedKind("");
    if (kind === "experiments")
      setStudy(await api<Study>("analysis/study", { path }));
    else if (kind === "sampling")
      setSampling(await api("analysis/sampling", { path, window: window() }));
    else {
      const result = await api<{ entries: Entry[] }>("analysis/report", {
        path,
        kind,
      });
      setEntries(result.entries);
      setChoice(0);
      setMode(Object.keys(result.entries[0]?.modes || {})[0] || "");
    }
    setLoaded(path);
    setLoadedKind(kind);
  }
  const fields = [
    "family",
    "model",
    "particles",
    "target",
    "ensemble",
    "condition_id",
  ];
  const visibleCases = Object.entries(study?.cases || {}).filter(([, row]) =>
    fields.every(
      (field) =>
        !filters[field] ||
        String(row[field] ?? "Not recorded") === filters[field],
    ),
  );
  const rows: [string, Bounds | null, string][] = entry?.states
    ? [
        ...Object.entries(entry.states).map(
          ([name, v]) =>
            [`State ${name}`, v, "GPa"] as [string, Bounds, string],
        ),
        ...Object.entries(entry.contrasts || {}).map(
          ([name, v]) => [name, v, "GPa"] as [string, Bounds, string],
        ),
        ...Object.entries(entry.fractions || {}).map(
          ([name, v]) =>
            [`Volume fraction (${name})`, v, ""] as [
              string,
              Bounds | null,
              string,
            ],
        ),
      ]
    : [];
  return (
    <section id="page-analysis" className="page content-page" hidden={!active}>
      <h1>Analysis and exports</h1>
      <p className="muted">
        Open recorded results, compare independent runs, inspect scientific
        intervals, or export recorded coordinates. Paths are relative to your
        workspace.
      </p>
      {browsing && (
        <FileBrowser
          mode={browsing}
          onClose={() => setBrowsing(null)}
          onSelect={async (value) => setPath(value)}
          onError={onError}
        />
      )}
      <div className="analysis-controls">
        <label>
          Analysis type
          <select
            id="analysis-kind"
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
            }}
          >
            <option value="experiments">Experiment summary</option>
            <option value="sampling">Thermal sampling</option>
            <option value="science">Four-state scientific results</option>
            <option value="curvature">Curvature and cutoff diagnostics</option>
          </select>
        </label>
        <label className="analysis-path">
          Report or result folder
          <input
            id="analysis-path"
            value={path}
            onChange={(e) => setPath(e.target.value)}
            placeholder={
              kind === "sampling"
                ? "runs/my-result"
                : "experiments/results/summary.json"
            }
          />
        </label>
        <button
          onClick={() =>
            setBrowsing(kind === "sampling" ? "result" : "analysis")
          }
        >
          Browse
        </button>
        <button
          id="analysis-load"
          disabled={busy || !path}
          onClick={() => act(load)}
        >
          Load
        </button>
        {currentOutput && (
          <button
            onClick={() => {
              setPath(currentOutput);
              setKind("sampling");
            }}
          >
            Use current result
          </button>
        )}
      </div>
      {(kind === "experiments" || kind === "sampling") && (
        <>
          <div className="analysis-controls">
            <label>
              Observable
              <input
                id="analysis-key"
                value={key}
                onChange={(e) => setKey(e.target.value)}
              />
            </label>
            <label>
              Start step
              <input
                id="report-start"
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </label>
            <label>
              End step (exclusive)
              <input
                id="report-end"
                value={end}
                onChange={(e) => setEnd(e.target.value)}
                placeholder="Last observation"
              />
            </label>
            <label>
              Block length (steps)
              <input
                value={block}
                onChange={(e) => setBlock(e.target.value)}
                placeholder="Automatic"
              />
            </label>
          </div>
        </>
      )}
      {loadedKind && (
        <p className="small analysis-hash">
          Loaded {loadedKind}: {loaded}
        </p>
      )}
      {study && (
        <>
          <p>
            {study.limitations} Failed cases: {study.failed}.
          </p>
          <div className="analysis-controls">
            {fields.map((field) => (
              <label key={field}>
                {field.replaceAll("_", " ")}
                <select
                  value={filters[field] || ""}
                  onChange={(e) => {
                    setFilters({ ...filters, [field]: e.target.value });
                    setSelected([]);
                    setComparison(null);
                  }}
                >
                  <option value="">All</option>
                  {Array.from(
                    new Set(
                      Object.values(study.cases).map((r) =>
                        String(r[field] ?? "Not recorded"),
                      ),
                    ),
                  )
                    .sort()
                    .map((v) => (
                      <option key={v}>{v}</option>
                    ))}
                </select>
              </label>
            ))}
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Select</th>
                  <th>Run</th>
                  <th>Status</th>
                  <th>Model / particles / target</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {visibleCases.map(([id, row]) => (
                  <tr key={id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Select ${row.name}`}
                        checked={selected.includes(id)}
                        onChange={(e) => {
                          setSelected(
                            e.target.checked
                              ? [...selected, id]
                              : selected.filter((v) => v !== id),
                          );
                          setComparison(null);
                        }}
                      />
                    </td>
                    <td>
                      {row.name}
                      <details>
                        <summary>Case details</summary>
                        <pre className="analysis-caption">
                          {JSON.stringify(row, null, 2)}
                        </pre>
                      </details>
                    </td>
                    <td>
                      {row.status}
                      {row.error ? `: ${String(row.error)}` : ""}
                      {(row.metrics as Record<string, unknown> | undefined)
                        ?.exact_continuation === false
                        ? " | DIFFERENT restart"
                        : ""}
                    </td>
                    <td>
                      {[row.model, row.particles, row.target]
                        .map((v) => String(v ?? "Not recorded"))
                        .join(" / ")}
                    </td>
                    <td>
                      <button
                        disabled={!row.result_directory}
                        onClick={() =>
                          act(async () => {
                            const parent = loaded.includes("/")
                              ? loaded.slice(0, loaded.lastIndexOf("/"))
                              : ".";
                            await onOpen(parent + "/" + row.result_directory);
                          })
                        }
                      >
                        Open run
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="analysis-controls">
            <span>{selected.length} selected</span>
            <button
              id="compare-runs"
              disabled={busy || selected.length < 2 || selected.length > 8}
              onClick={() =>
                act(async () => {
                  setComparison(null);
                  setComparison(
                    await api("analysis/compare", {
                      path: loaded,
                      selected,
                      key,
                      window: window(),
                    }),
                  );
                })
              }
            >
              Overlay / replica interval
            </button>
            <button
              id="compare-paired"
              disabled={busy || selected.length < 4 || selected.length > 16}
              onClick={() =>
                act(async () => {
                  setComparison(null);
                  setComparison(
                    await api("analysis/compare", {
                      path: loaded,
                      selected,
                      key,
                      window: window(),
                      paired: true,
                    }),
                  );
                })
              }
            >
              Paired B - A interval
            </button>
          </div>
        </>
      )}
      {comparison && (
        <div id="analysis-comparison">
          <AnalysisChart comparison={comparison} />
          <p>
            Individual observation-weighted means:{" "}
            {comparison.means.map((n) => fmt(n, 6)).join(", ")}
          </p>
          <p>
            {comparison.interval
              ? `${comparison.interval.replicas} parents/replicas: ${interval(comparison.interval)} ${comparison.unit}`
              : "No replica interval"}
            . {comparison.note}
          </p>
        </div>
      )}
      {sampling && (
        <div id="sampling-results">
          <pre className="analysis-caption">{sampling.caption}</pre>
          <AnalysisChart
            comparison={{
              key,
              unit: sampling.metadata.units?.[key] || "input units",
              means: [],
              interval: null,
              note: "",
              x_scale: sampling.metadata.dt || 1,
              x_label: sampling.metadata.dt
                ? `Time (${sampling.metadata.time_unit || "input units"})`
                : "Step",
              series: [{ label: key, rows: sampling.rows }],
            }}
          />
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Quantity</th>
                  <th>Mean</th>
                  <th>Sample variance</th>
                  <th>Observations</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(sampling.record.observed).map(([k, v]) => (
                  <tr key={k}>
                    <td>{k}</td>
                    <td>{fmt(v.mean, 6)}</td>
                    <td>
                      {v.sample_variance == null
                        ? "Unavailable"
                        : fmt(v.sample_variance, 6)}
                    </td>
                    <td>{v.observations}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <button
            disabled={busy}
            onClick={() =>
              act(async () =>
                setSampling(
                  await api("analysis/sampling", {
                    path: loaded,
                    window: window(),
                  }),
                ),
              )
            }
          >
            Apply sampling window
          </button>
        </div>
      )}
      {entries.length > 0 && (
        <>
          <label>
            Recorded condition
            <select
              id="analysis-condition"
              value={choice}
              onChange={(e) => {
                const n = Number(e.target.value);
                setChoice(n);
                setMode(Object.keys(entries[n].modes || {})[0] || "");
              }}
            >
              {entries.map((e, i) => (
                <option key={e.label} value={i}>
                  {e.label}
                </option>
              ))}
            </select>
          </label>
          {entry?.modes && (
            <label>
              Diagnostic plot
              <select
                id="analysis-mode"
                value={mode}
                onChange={(e) => setMode(e.target.value)}
              >
                {Object.keys(entry.modes).map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </label>
          )}
          {view && (
            <>
              <AnalysisChart view={view} />
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Estimator</th>
                      <th>Parameter</th>
                      <th>Mean [pointwise 95% interval], GPa</th>
                    </tr>
                  </thead>
                  <tbody>
                    {view.curves.flatMap((curve) =>
                      curve.points.map((p) => (
                        <tr key={`${curve.label}-${p.parameter}`}>
                          <td>{curve.label}</td>
                          <td>{p.parameter}</td>
                          <td>{interval(p)}</td>
                        </tr>
                      )),
                    )}
                    {view.references.map((r) => (
                      <tr key={r.label}>
                        <td>{r.label}</td>
                        <td>Reference band</td>
                        <td>{interval(r)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {rows.length > 0 && (
            <>
              <p>
                Recorded eight-parent state and contrast intervals. Fractions
                are not clipped; intervals containing zero withhold the
                fraction.
              </p>
              <div className="table-scroll">
                <table id="science-results">
                  <thead>
                    <tr>
                      <th>Quantity</th>
                      <th>Mean [95% interval]</th>
                      <th>Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map(([name, value, unit]) => (
                      <tr key={name}>
                        <td>{name}</td>
                        <td>{interval(value)}</td>
                        <td>{unit}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>
                Independent parents assumed; coverage unverified. These results
                do not establish convergence outside their recorded conditions.
              </p>
            </>
          )}
          {!!entry?.checks?.length && (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Diagnostic</th>
                    <th>Mean [interval], GPa</th>
                    <th>Margin, GPa</th>
                    <th>Whole interval within margin</th>
                  </tr>
                </thead>
                <tbody>
                  {entry.checks.map((c) => (
                    <tr key={c.name}>
                      <td>{c.name}</td>
                      <td>{interval(c)}</td>
                      <td>{c.margin}</td>
                      <td>{c.within_margin ? "Yes" : "No"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="note">{entry?.note}</p>
          {entry?.source_sha256 && (
            <p className="small analysis-hash">
              Source SHA256: {entry.source_sha256}
              <br />
              Definition SHA256: {entry.definition_sha256}
            </p>
          )}
        </>
      )}
      <h2>Export</h2>
      <p>
        MP4 uses recorded frames and writes a source-frame receipt. Curvature
        exports retain recorded intervals and provenance. Install the media
        extra for MP4 and the plots extra for PNG/PDF/SVG.
      </p>
      <label>
        Movie source result folder
        <input
          id="movie-source"
          value={movieSource}
          onChange={(e) => setMovieSource(e.target.value)}
          placeholder={currentOutput || "runs/my-result"}
        />
      </label>
      {currentOutput && (
        <button onClick={() => setMovieSource(currentOutput)}>
          Export current result
        </button>
      )}
      <div className="analysis-controls">
        <label className="analysis-path">
          New output path
          <input
            id="export-destination"
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
            placeholder="exports/curvature.svg or runs/movie.mp4"
          />
        </label>
        <button
          id="analysis-export"
          disabled={busy || !destination || task?.status === "running"}
          onClick={() =>
            act(async () => {
              const movie = destination.toLowerCase().endsWith(".mp4");
              if (!movie && loadedKind !== "curvature")
                throw new Error(
                  "Load a curvature report before exporting a table or figure",
                );
              setTask(
                await api("analysis/export", {
                  kind: movie ? "movie" : "curvature",
                  source: movie ? movieSource || currentOutput || path : loaded,
                  destination,
                  entry: choice,
                  mode,
                }),
              );
            })
          }
        >
          Export {destination.endsWith(".mp4") ? "recorded movie" : "curvature"}
        </button>
      </div>
      <p id="export-status" role="status">
        {task
          ? `${task.status}: ${task.error || task.path}`
          : "Choose a new filename in an existing workspace folder."}
      </p>
      {task?.status === "completed" && (
        <>
          <button onClick={() => act(() => downloadFile(task.path))}>
            Download export
          </button>
          {task.path.endsWith(".mp4") && (
            <button
              onClick={() => act(() => downloadFile(task.path + ".json"))}
            >
              Download frame receipt
            </button>
          )}
        </>
      )}
    </section>
  );
}
