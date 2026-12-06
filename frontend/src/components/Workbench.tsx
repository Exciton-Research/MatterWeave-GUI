"use client";

import { useEffect, useRef, useState } from "react";
import { Play, FolderOpen, RotateCcw } from "lucide-react";
import { api, downloadMeasurements } from "../api";
import { defaultOutput, fmt, integer } from "../format";
import type { BrowseMode, PageName, RunState, Statistics } from "../types";
import { useWorkbench } from "../useWorkbench";
import { FileBrowser } from "./FileBrowser";
import { MeasurementChart } from "./MeasurementChart";
import { ParticleView } from "./ParticleView";
import { Analysis } from "./Analysis";
import { Studies } from "./Studies";
import { SystemBuilder } from "./SystemBuilder";

export function Workbench() {
  const workbench = useWorkbench();
  const {
    current,
    frame,
    error,
    setError,
    workspace,
    arrays,
    ready,
    connection,
    follow,
    setFollow,
    playing,
    fps,
    setFps,
    seek,
    togglePlay,
    accept,
  } = workbench;
  const [page, setPage] = useState<PageName>("simulate");
  const [input, setInput] = useState("");
  const [resume, setResume] = useState(false);
  const [steps, setSteps] = useState("");
  const [workers, setWorkers] = useState("1");
  const [record, setRecord] = useState("20");
  const [output, setOutput] = useState("");
  const [inputInfo, setInputInfo] = useState(
    "Choose an input to inspect particles, stages and run length.",
  );
  const [starting, setStarting] = useState(false);
  const [browseMode, setBrowseMode] = useState<BrowseMode | null>(null);
  const [observable, setObservable] = useState("temperature");
  const [analysisStart, setAnalysisStart] = useState("0");
  const [analysisEnd, setAnalysisEnd] = useState("");
  const [block, setBlock] = useState("");
  const [observation, setObservation] = useState<Record<string, number> | null>(
    null,
  );
  const [statistics, setStatistics] = useState<Statistics | null>(null);
  const [recent, setRecent] = useState<string[]>([]);
  const [hideInspector, setHideInspector] = useState(false);
  const [showInspector, setShowInspector] = useState(false);
  const help = useRef<HTMLDialogElement>(null);
  const act = (task: () => Promise<unknown>) => {
    void task().catch((e) =>
      setError(e instanceof Error ? e.message : String(e)),
    );
  };
  useEffect(() => {
    setOutput(defaultOutput());
    try {
      const stored: unknown = JSON.parse(
        localStorage.getItem("matterweave-recent") || "[]",
      );
      if (Array.isArray(stored))
        setRecent(
          stored
            .filter((value): value is string => typeof value === "string")
            .slice(0, 12),
        );
    } catch {
      /* A blocked or expired local store does not prevent running. */
    }
  }, []);
  useEffect(() => {
    setStatistics(null);
  }, [current?.generation]);
  useEffect(() => {
    if (!arrays)
      setInputInfo(
        "Reference backend available. Install matterweave[arrays] for checkpoints, NVT/NPT and multiple workers.",
      );
  }, [arrays]);
  const last = current?.samples.at(-1);
  const fields = last
    ? Object.keys(last).filter((key) => !["step", "elapsed_ps"].includes(key))
    : ["temperature", "total", "potential", "pressure"];
  const fieldNames = fields.join("|");
  useEffect(() => {
    if (fields.length && !fields.includes(observable)) setObservable(fields[0]);
  }, [fieldNames, observable]);
  function remember(path: string | null) {
    if (!path) return;
    setRecent((previous) => {
      const next = [path, ...previous.filter((value) => value !== path)].slice(
        0,
        12,
      );
      try {
        localStorage.setItem("matterweave-recent", JSON.stringify(next));
      } catch {
        /* Optional. */
      }
      return next;
    });
  }
  async function example() {
    const result = await api<{
      path: string;
      particles: number;
      steps: number;
    }>("example", {});
    setInput(result.path);
    setResume(false);
    setSteps("");
    setOutput(defaultOutput());
    setInputInfo(
      `${result.particles} particles | ${result.steps.toLocaleString()} steps | periodic cell | reduced input units`,
    );
    setPage("simulate");
  }
  async function validate(path = input, checkpoint = resume) {
    if (checkpoint) {
      setInputInfo(
        "Checkpoint mode: choose an NPZ checkpoint and enter the number of additional steps.",
      );
      return;
    }
    const result = await api<{
      particles: number;
      steps: number;
      periodic: boolean;
      stages: [string, number][];
    }>("validate", { path });
    setInputInfo(
      `${result.particles.toLocaleString()} particles | ${result.steps.toLocaleString()} steps | ${result.periodic ? "periodic" : "open boundaries"}${result.stages.length ? " | " + result.stages.map((stage) => stage[0]).join(" > ") : ""}`,
    );
  }
  async function start() {
    const options = {
      path: input,
      output,
      resume,
      steps: integer(steps, "steps", true),
      workers: integer(workers, "workers"),
      record_every: integer(record, "record every"),
    };
    setStarting(true);
    try {
      const result = await api<RunState>("start", options);
      setFollow(true);
      accept(result);
      remember(result.output);
    } finally {
      setStarting(false);
    }
  }
  async function openResult(path: string) {
    accept(await api<RunState>("open", { path }));
    remember(path);
    setPage("simulate");
  }
  async function selectPath(path: string, mode: BrowseMode) {
    if (mode === "result") return openResult(path);
    setInput(path);
    setResume(mode === "checkpoint");
    setPage("simulate");
    await validate(path, mode === "checkpoint");
  }
  async function analyze() {
    setStatistics(
      await api<Statistics>("analysis", {
        key: observable,
        start: integer(analysisStart, "start step"),
        end: integer(analysisEnd, "end step", true),
        block: integer(block, "block length", true),
      }),
    );
  }
  useEffect(() => {
    let cancelled = false;
    setObservation(null);
    if (frame && current?.output && !current.active) {
      void api<{ row: Record<string, number> }>("analysis/observation", {
        path: current.output,
        step: frame.step,
      })
        .then((value) => {
          if (!cancelled) setObservation(value.row);
        })
        .catch((e) => {
          if (!cancelled) setError(e.message);
        });
    }
    return () => {
      cancelled = true;
    };
  }, [
    frame?.step,
    current?.generation,
    current?.active,
    current?.output,
    setError,
  ]);
  function selectStep(step: number) {
    if (!current?.frame_steps.length) return;
    const index = current.frame_steps.reduce(
      (best, value, i, values) =>
        Math.abs(value - step) < Math.abs(values[best] - step) ? i : best,
      0,
    );
    seek(index);
  }
  const title = current?.output?.split("/").at(-1) || "Simulation workspace";
  const done = last?.step ?? 0,
    advanced = done - (current?.first_step ?? 0);
  const progressStep = current?.metadata.resumed ? advanced : done,
    expected = current?.expected_steps;
  const percent = expected
    ? Math.min(100, (progressStep / expected) * 100)
    : current?.status === "completed"
      ? 100
      : 0;
  const progress = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (progress.current) progress.current.style.width = percent + "%";
  }, [percent]);
  const time =
    frame?.elapsed_ps ??
    (frame && current?.metadata.dt != null
      ? frame.step * current.metadata.dt
      : null);
  const frameCount = current?.frame_steps.length ?? 0;
  function toggleInspector() {
    if (window.innerWidth <= 1150) setShowInspector((value) => !value);
    else setHideInspector((value) => !value);
  }
  return (
    <>
      <header className="topbar">
        <a
          className="brand"
          href="#start"
          aria-label="MatterWeave home"
          onClick={(event) => {
            event.preventDefault();
            setPage("start");
          }}
        >
          <span className="brand-mark">M</span>matter<span>weave</span>
          <small>WORKBENCH</small>
        </a>
        <nav aria-label="Main navigation">
          {(
            [
              "start",
              "builder",
              "simulate",
              "runs",
              "studies",
              "analysis",
              "library",
            ] as PageName[]
          ).map((name) => (
            <button
              key={name}
              data-page={name}
              className={page === name ? "selected" : ""}
              onClick={() => setPage(name)}
            >
              {name[0].toUpperCase() + name.slice(1)}
            </button>
          ))}
        </nav>
        <div className="top-end">
          <span className="local">
            <i /> Workspace
          </span>
          <button
            id="help"
            className="quiet"
            onClick={() => help.current?.showModal()}
          >
            Help
          </button>
        </div>
      </header>
      <div id="error" className="error" role="alert" hidden={!error}>
        <span>{error}</span>
        <button aria-label="Dismiss error" onClick={() => setError("")}>
          Dismiss
        </button>
      </div>
      <main>
        <section
          id="page-simulate"
          className={`page workbench${hideInspector ? " hide-inspector" : ""}${showInspector ? " show-inspector" : ""}`}
          hidden={page !== "simulate"}
        >
          <aside className="setup panel">
            <div className="panel-heading">
              <span>Simulation setup</span>
              <span className="eyebrow">01</span>
            </div>
            <div className="panel-body">
              <p className="eyebrow">SOURCE</p>
              <h2>Your model, your parameters.</h2>
              <p className="muted">
                Open a run file or continue a saved checkpoint.
              </p>
              <button
                id="setup-builder"
                className="wide"
                disabled={!ready}
                onClick={() => setPage("builder")}
              >
                Create or edit a system
              </button>
              <label htmlFor="input">Run file</label>
              <div className="input-row">
                <input
                  id="input"
                  placeholder="inputs/model-fluid.json"
                  spellCheck={false}
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                />
                <button
                  id="browse-input"
                  aria-label="Browse input"
                  disabled={!ready}
                  onClick={() => setBrowseMode(resume ? "checkpoint" : "input")}
                >
                  <FolderOpen size={16} aria-hidden="true" />
                </button>
              </div>
              <label className="check">
                <input
                  id="resume"
                  type="checkbox"
                  checked={resume}
                  onChange={(event) => setResume(event.target.checked)}
                />{" "}
                Continue checkpoint
              </label>
              <button
                id="validate"
                className="wide"
                disabled={!ready}
                onClick={() => act(() => validate())}
              >
                Validate input
              </button>
              <div id="input-info" className="info">
                {inputInfo}
              </div>
              <div className="rule" />
              <p className="eyebrow">RUN SETTINGS</p>
              <label htmlFor="steps">
                Steps <span className="muted">optional</span>
              </label>
              <input
                id="steps"
                type="number"
                min="0"
                step="1"
                placeholder="Use configured run length"
                value={steps}
                onChange={(event) => setSteps(event.target.value)}
              />
              <div className="two-fields">
                <div>
                  <label htmlFor="workers">Workers</label>
                  <input
                    id="workers"
                    type="number"
                    min="1"
                    step="1"
                    value={workers}
                    onChange={(event) => setWorkers(event.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="record">Record every</label>
                  <input
                    id="record"
                    type="number"
                    min="1"
                    step="1"
                    value={record}
                    onChange={(event) => setRecord(event.target.value)}
                  />
                </div>
              </div>
              <label htmlFor="output">Output directory</label>
              <input
                id="output"
                placeholder="runs/new-run"
                spellCheck={false}
                value={output}
                onChange={(event) => setOutput(event.target.value)}
              />
              <p className="muted small">
                A new directory keeps every previous result intact. Recording
                intervals are in integration steps.
              </p>
            </div>
            <div className="panel-foot">
              <button
                id="run"
                className="primary wide"
                disabled={!ready || starting || !!current?.active}
                onClick={() => act(start)}
              >
                Run simulation <Play size={14} aria-hidden="true" />
              </button>
              <button
                id="stop"
                className="wide"
                disabled={!current?.active || current.status === "stopping"}
                onClick={() =>
                  act(async () => accept(await api<RunState>("stop", {})))
                }
              >
                Stop after current step
              </button>
            </div>
          </aside>
          <div className="stage">
            <ParticleView
              frame={frame}
              title={title}
              visible={page === "simulate"}
              ready={ready}
              onExample={() => act(example)}
              onOpen={() => setBrowseMode("result")}
              onInspector={toggleInspector}
              inspectorExpanded={!hideInspector || showInspector}
            />
            <div className="playback">
              <button
                id="play"
                aria-label={
                  playing
                    ? "Pause recorded trajectory"
                    : "Play recorded trajectory"
                }
                disabled={!frameCount}
                onClick={togglePlay}
              >
                {playing ? "II" : "\u25b6"}
              </button>
              <button
                id="previous"
                aria-label="Previous frame"
                disabled={!frameCount}
                onClick={() => seek((frame?.index ?? 0) - 1)}
              >
                &#9664;
              </button>
              <input
                id="timeline"
                aria-label="Recorded frame"
                type="range"
                min="0"
                max={Math.max(0, frameCount - 1)}
                value={frame?.index ?? 0}
                disabled={!frameCount}
                onChange={(event) => seek(Number(event.target.value))}
              />
              <button
                id="next"
                aria-label="Next frame"
                disabled={!frameCount}
                onClick={() => seek((frame?.index ?? -1) + 1)}
              >
                &#9654;|
              </button>
              <span id="frame-label">
                {frame
                  ? `${frame.index + 1}/${frameCount} | step ${frame.step.toLocaleString()}`
                  : current?.indexing
                    ? "Indexing saved frames"
                    : "No saved frames"}
              </span>
              <select
                id="fps"
                aria-label="Playback frame rate"
                value={fps}
                onChange={(event) => setFps(Number(event.target.value))}
              >
                {[12, 24, 6].map((value) => (
                  <option key={value} value={value}>
                    {value} fps
                  </option>
                ))}
              </select>
              <label className="check">
                <input
                  id="follow"
                  type="checkbox"
                  checked={follow}
                  onChange={(event) => setFollow(event.target.checked)}
                />{" "}
                Live
              </label>
            </div>
            <section className="measurements">
              <div className="chart-heading">
                <div>
                  <span className="eyebrow">MEASUREMENTS</span>
                  <h2 id="chart-title">{observable.replaceAll("_", " ")}</h2>
                </div>
                <select
                  id="observable"
                  aria-label="Plot observable"
                  value={observable}
                  onChange={(event) => {
                    setObservable(event.target.value);
                    setStatistics(null);
                  }}
                >
                  {fields.map((key) => (
                    <option key={key} value={key}>
                      {key.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </div>
              <MeasurementChart
                current={current}
                frame={frame}
                observable={observable}
                visible={page === "simulate"}
                onStep={selectStep}
                windowStart={Number(analysisStart) || 0}
                windowEnd={analysisEnd ? Number(analysisEnd) : undefined}
              />
              {observation && (
                <p id="observed-scalar" className="small muted">
                  Selected scalar: observed step {observation.step},{" "}
                  {observable} = {fmt(observation[observable])}{" "}
                  {current?.metadata.units?.[observable] || "input units"}
                </p>
              )}
            </section>
          </div>
          <aside className="inspector panel">
            <div className="panel-heading">
              <span>Run inspector</span>
              <span
                id="status"
                className={`badge ${current?.status ?? "idle"}`}
              >
                {current?.status ?? "Idle"}
              </span>
            </div>
            <div className="panel-body">
              <p className="eyebrow">CURRENT RUN</p>
              <h2 id="run-title">
                {current?.output ? title : "Ready when you are"}
              </h2>
              <p id="run-path" className="muted path">
                {current?.output || "No output selected"}
              </p>
              <div className="progress-track">
                <div id="progress" ref={progress} />
              </div>
              <div className="progress-caption">
                <span id="progress-label">
                  {last
                    ? `Step ${done.toLocaleString()}${expected ? (current?.metadata.resumed ? ` | ${progressStep.toLocaleString()} / ${expected.toLocaleString()} advanced` : ` / ${expected.toLocaleString()}`) : ""}`
                    : current?.indexing
                      ? "Indexing saved data"
                      : current?.active
                        ? "Waiting for completed steps"
                        : "No run started"}
                </span>
                <span id="sample-count">
                  {last
                    ? `${current?.recorded_observations || current?.samples.length} observations`
                    : ""}
                </span>
              </div>
              <div id="metrics" className="metrics">
                {["temperature", "total", "potential", "pressure"].map(
                  (key) => (
                    <div className="metric" key={key}>
                      <label>{key}</label>
                      <strong>{fmt(last?.[key])}</strong>
                      <small>
                        {Number.isFinite(last?.[key])
                          ? current?.metadata.units?.[key] || "input units"
                          : "Not recorded"}
                      </small>
                    </div>
                  ),
                )}
              </div>
              <div className="rule" />
              <p className="eyebrow">SELECTED FRAME</p>
              <dl id="frame-info">
                <dt>Step</dt>
                <dd>{frame?.step.toLocaleString() ?? "--"}</dd>
                <dt>Physical time</dt>
                <dd>
                  {time == null
                    ? "Not recorded"
                    : `${fmt(time)} ${frame?.elapsed_ps != null ? "ps elapsed" : current?.metadata.time_unit || "input units"}`}
                </dd>
                <dt>Cell</dt>
                <dd>
                  {!frame
                    ? "--"
                    : frame.corners.length
                      ? frame.periodic?.every(Boolean)
                        ? "Recorded periodic cell"
                        : "Recorded mixed-boundary cell"
                      : "Open boundaries"}
                </dd>
              </dl>
              <p className="muted small">
                Particle centers use arbitrary display radii. No inferred bonds
                or interpolated dynamics.
              </p>
              <div className="rule" />
              <p className="eyebrow">ANALYSIS WINDOW</p>
              <div className="two-fields">
                <div>
                  <label htmlFor="analysis-start">Start step</label>
                  <input
                    id="analysis-start"
                    type="number"
                    min="0"
                    value={analysisStart}
                    onChange={(event) => setAnalysisStart(event.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="analysis-end">End step</label>
                  <input
                    id="analysis-end"
                    type="number"
                    min="1"
                    placeholder="Exclusive"
                    value={analysisEnd}
                    onChange={(event) => setAnalysisEnd(event.target.value)}
                  />
                </div>
              </div>
              <label htmlFor="block">Block length (steps)</label>
              <input
                id="block"
                type="number"
                min="1"
                placeholder="Optional"
                value={block}
                onChange={(event) => setBlock(event.target.value)}
              />
              <button
                id="analyze"
                className="wide"
                disabled={!ready}
                onClick={() => act(analyze)}
              >
                Analyze selected observable
              </button>
              <div id="analysis-result" className="small muted">
                {statistics ? (
                  <>
                    <div>
                      Mean {fmt(statistics.mean)} | SD{" "}
                      {fmt(statistics.sample_sd)}
                    </div>
                    <div>
                      {statistics.observations} observations in the selected
                      interval
                    </div>
                    <div>
                      {statistics.block_standard_error == null
                        ? "Block uncertainty unavailable"
                        : `Block standard error ${fmt(statistics.block_standard_error)}; complete blocks assumed independent`}
                    </div>
                  </>
                ) : (
                  "Saved runs only. Individual frames are not independent replicas."
                )}
              </div>
              <details>
                <summary>Run log &amp; provenance</summary>
                <pre id="log">
                  {current
                    ? JSON.stringify(current.metadata, null, 2) +
                      "\n" +
                      current.logs.join("\n")
                    : "No run selected."}
                </pre>
                <button
                  id="download"
                  onClick={() =>
                    act(async () => {
                      if (!current?.output)
                        throw new Error("Open a saved run first");
                      await downloadMeasurements(current.output);
                    })
                  }
                >
                  Download measurements
                </button>
              </details>
            </div>
          </aside>
        </section>
        <section
          id="page-start"
          className="page landing"
          hidden={page !== "start"}
        >
          <p className="eyebrow">MATTERWEAVE WORKBENCH</p>
          <h1>
            From a model
            <br />
            to something you can measure.
          </h1>
          <p className="intro">
            Run particle simulations. Follow the dynamics, inspect the evidence,
            and keep every result connected to its inputs.
          </p>
          <div className="start-actions">
            <button
              id="start-builder"
              className="primary"
              disabled={!ready}
              onClick={() => setPage("builder")}
            >
              Build your own system
            </button>
            <button className="primary" onClick={() => setPage("simulate")}>
              Open simulation workspace
            </button>
            <button
              id="start-open"
              disabled={!ready}
              onClick={() => setBrowseMode("result")}
            >
              Open recorded result
            </button>
          </div>
          <div className="cards">
            <article>
              <span className="card-index">01 / SIMULATE</span>
              <h2>Watch the actual dynamics.</h2>
              <p>
                Orbit the cell, follow recorded particles and inspect a frame
                without losing the simulation view.
              </p>
              <button
                id="start-fluid"
                disabled={!ready}
                onClick={() => act(example)}
              >
                Try a model fluid &#8594;
              </button>
            </article>
            <article>
              <span className="card-index">02 / MEASURE</span>
              <h2>Keep the evidence in view.</h2>
              <p>
                Real measurements, explicit analysis windows, physical units
                when recorded, and complete saved data.
              </p>
              <button onClick={() => setPage("runs")}>
                Browse runs &#8594;
              </button>
            </article>
            <article>
              <span className="card-index">03 / UNDERSTAND</span>
              <h2>Read uncertainty honestly.</h2>
              <p>
                Explore registered studies and their parent-level comparisons.
                Inconclusive results stay visible.
              </p>
              <button onClick={() => setPage("studies")}>
                Explore studies &#8594;
              </button>
            </article>
          </div>
        </section>
        <section
          id="page-runs"
          className="page content-page"
          hidden={page !== "runs"}
        >
          <div className="page-heading">
            <div>
              <p className="eyebrow">RECORDED EVIDENCE</p>
              <h1>Runs</h1>
              <p className="muted">
                Open a result directory with recorded measurements and optional
                trajectories.
              </p>
            </div>
            <button
              id="runs-browse"
              className="primary"
              disabled={!ready}
              onClick={() => setBrowseMode("result")}
            >
              Browse results
            </button>
          </div>
          <div id="recent-runs" className="cards">
            {recent.length ? (
              recent.map((path) => (
                <article key={path}>
                  <span className="card-index">RECORDED RESULT</span>
                  <h2>{path.split("/").at(-1)}</h2>
                  <p className="path">{path}</p>
                  <button
                    disabled={!ready}
                    onClick={() => act(() => openResult(path))}
                  >
                    Open result
                  </button>
                </article>
              ))
            ) : (
              <p className="muted">
                No recently opened runs. Browse a result directory to begin.
              </p>
            )}
          </div>
          <div className="note">
            Output folders keep inputs, source hashes, CSV measurements,
            trajectories and available checkpoints together. Stopping requests a
            completed step and a final checkpoint when the array backend is
            available.
          </div>
        </section>
        <div hidden={page !== "builder"}>
          <SystemBuilder
            ready={ready}
            arrays={arrays}
            onUse={async (path) => {
              setSteps("");
              setOutput(defaultOutput());
              await selectPath(path, "input");
            }}
          />
        </div>
        <Analysis
          active={page === "analysis"}
          currentOutput={current?.output}
          onOpen={openResult}
          onError={setError}
        />
        <Studies active={page === "studies"} ready={ready} onError={setError} />
        <section
          id="page-library"
          className="page content-page"
          hidden={page !== "library"}
        >
          <p className="eyebrow">MODEL LIBRARY</p>
          <h1>A starting point for your next question.</h1>
          <div className="cards">
            <article>
              <span className="card-index">REDUCED UNITS / LJ</span>
              <h2>Periodic model fluid</h2>
              <p>
                64 particles, Lennard-Jones interactions and deterministic
                initial conditions. An NVE example in reduced input units.
              </p>
              <button
                id="library-fluid"
                className="primary"
                disabled={!ready}
                onClick={() => act(example)}
              >
                Load example
              </button>
            </article>
            <article>
              <span className="card-index">YOUR MODELS</span>
              <h2>Create your own system</h2>
              <p>
                Build a lattice, import coordinates, or edit a complete JSON run
                file. Preview and validate before saving a new input.
              </p>
              <button
                id="library-builder"
                disabled={!ready}
                onClick={() => setPage("builder")}
              >
                Open system builder
              </button>
              <button
                id="library-input"
                disabled={!ready}
                onClick={() => setBrowseMode("input")}
              >
                Browse input files
              </button>
            </article>
            <article>
              <span className="card-index">CONTINUE A RUN</span>
              <h2>Resume a checkpoint</h2>
              <p>
                Continue saved array-backend state into a new output directory,
                preserving the previous result.
              </p>
              <button
                id="library-checkpoint"
                disabled={!ready}
                onClick={() => setBrowseMode("checkpoint")}
              >
                Choose checkpoint
              </button>
            </article>
          </div>
        </section>
      </main>
      <footer>
        <span id="workspace-label">{workspace}</span>
        <span id="connection">{connection}</span>
        <span>Recorded data. Explicit assumptions.</span>
      </footer>
      {browseMode && (
        <FileBrowser
          mode={browseMode}
          onClose={() => setBrowseMode(null)}
          onSelect={selectPath}
          onError={setError}
        />
      )}
      <dialog id="help-dialog" ref={help}>
        <div className="dialog-head">
          <h2>A scientific workspace</h2>
          <button id="help-close" onClick={() => help.current?.close()}>
            Close
          </button>
        </div>
        <div className="help-body">
          <p>
            The browser is the interface. The installed MatterWeave engine runs
            on the connected server. Run files and result paths belong to that
            server&apos;s workspace.
          </p>
          <p>
            Use Builder to generate a reduced-unit lattice, import a structure,
            or edit an existing JSON input. Validate and save a new input, then
            use it in the simulation workspace. Choose a new output directory.
            Recorded frames remain visible while new data arrives. Turn off Live
            to inspect earlier frames; click Play to view saved frames at the
            chosen display frame rate.
          </p>
          <p>
            Analysis windows use completed integration steps with an exclusive
            end. Block errors rely on untested independence between complete
            blocks. They do not replace uncertainty across independent parents.
          </p>
          <p>
            Use Analysis for replica and paired comparisons, thermal sampling,
            four-state results, curvature plots, scientific exports and movies.
            Close this tab normally; press Ctrl+C in the server terminal to
            close the server and request a cooperative simulation stop.
          </p>
          <p>
            <RotateCcw size={14} aria-hidden="true" /> Reset view restores the
            camera without changing recorded coordinates.
          </p>
        </div>
      </dialog>
    </>
  );
}
