"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { ParticleScene } from "../scene";
import type { BrowseMode, ModelPreview } from "../types";
import { FileBrowser } from "./FileBrowser";
import { GuidedEditor } from "./GuidedEditor";
import type { EditedDraft } from "./GuidedEditor";

type Draft = { document: string };

function InitialStructure({
  preview,
  selected,
  onPick,
}: {
  preview: ModelPreview | null;
  selected: number[];
  onPick: (row: number) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ParticleScene | null>(null);
  const [compatibility, setCompatibility] = useState(false);
  const [renderer, setRenderer] = useState("pending");
  const pick = useRef(onPick);
  pick.current = onPick;
  useEffect(() => {
    if (!canvas.current) return;
    let view: ParticleScene;
    try {
      view = new ParticleScene(canvas.current, {
        compatibility:
          compatibility ||
          new URLSearchParams(location.search).get("renderer") === "canvas",
        onContextLost: () => setCompatibility(true),
        onPick: (row) => pick.current(row),
      });
    } catch (error) {
      if (compatibility) throw error;
      setCompatibility(true);
      return;
    }
    scene.current = view;
    setRenderer(view.mode.startsWith("WebGL") ? "webgl" : "canvas");
    return () => {
      view.dispose();
      scene.current = null;
    };
  }, [compatibility]);
  useEffect(() => {
    scene.current?.setFrame(preview?.frame ?? null);
  }, [preview, compatibility]);
  useEffect(() => {
    scene.current?.setSelection(selected);
  }, [selected, compatibility]);
  return (
    <div className="builder-preview">
      <div className="dialog-head">
        <div>
          <p className="eyebrow">INITIAL STRUCTURE</p>
          <h2>Inspect before running</h2>
        </div>
        <button onClick={() => scene.current?.reset()}>Reset view</button>
      </div>
      <div className="viewport">
        <canvas
          key={String(compatibility)}
          ref={canvas}
          id="builder-scene"
          data-renderer={renderer}
          aria-label="Initial particle positions; drag to orbit, scroll to zoom"
        />
        {!preview && (
          <p className="builder-empty">
            Generate or load a draft, then validate it to preview the initial
            coordinates.
          </p>
        )}
      </div>
      <p className="muted small">
        Initial positions only. Display radii do not represent atomic sizes;
        bonds are not drawn.
      </p>
    </div>
  );
}

export function SystemBuilder({
  ready,
  arrays,
  onUse,
}: {
  ready: boolean;
  arrays: boolean;
  onUse: (path: string) => Promise<void>;
}) {
  const [text, setText] = useState("");
  const [path, setPath] = useState("inputs/my-system.json");
  const [source, setSource] = useState("");
  const [kind, setKind] = useState("lammps_data");
  const [options, setOptions] = useState("{}");
  const [browse, setBrowse] = useState<BrowseMode | null>(null);
  const [preview, setPreview] = useState<ModelPreview | null>(null);
  const [saved, setSaved] = useState("");
  const [convention, setConvention] = useState("reduced");
  const [selected, setSelected] = useState<number[]>([]);
  const [history, setHistory] = useState<
    { document: string; convention: string }[]
  >([]);
  const [examples, setExamples] = useState<
    { id: string; name: string; description: string }[]
  >([]);
  useEffect(() => {
    if (!ready) return;
    let live = true;
    void api<{ examples: { id: string; name: string; description: string }[] }>(
      "builder/examples",
    )
      .then((value) => {
        if (live) setExamples(value.examples);
      })
      .catch((error) => {
        if (live) setError(String(error));
      });
    return () => {
      live = false;
    };
  }, [ready]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [uploadPath, setUploadPath] = useState("inputs/my-structure.xyz");
  const [lattice, setLattice] = useState("fcc");
  const [repeats, setRepeats] = useState(["3", "3", "3"]);
  const [model, setModel] = useState("lj");
  const [ensemble, setEnsemble] = useState("nve");
  const [fields, setFields] = useState({
    spacing: "1.7",
    mass: "1",
    temperature: "0.8",
    seed: "2026",
    epsilon: "1",
    sigma: "1",
    cutoff: "2.5",
    dt: "0.002",
    steps: "1000",
    tdamp: "0.2",
    pressure: "1",
    pdamp: "2",
  });
  function edit(value: string) {
    setText(value);
    setPreview(null);
    setSaved("");
    setMessage("");
    setError("");
    setSelected([]);
  }
  function destination(value: string) {
    setPath(value);
    setPreview(null);
    setSaved("");
    setMessage("");
    setError("");
  }
  function applyDraft(result: EditedDraft) {
    if (text)
      setHistory((old) => [...old.slice(-11), { document: text, convention }]);
    edit(result.document);
    setPreview(result.preview);
    setMessage(result.report);
  }
  async function act(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await task();
    } catch (error) {
      setError(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }
  const numeric = (name: keyof typeof fields) => {
    if (!fields[name].trim() || !Number.isFinite(Number(fields[name])))
      throw new Error(`${name} needs a finite number`);
    return Number(fields[name]);
  };
  async function validate(draft = text) {
    const result = await api<ModelPreview>("builder/preview", {
      path,
      document: draft,
      convention,
    });
    setPreview(result);
    setMessage(
      "Input validated. Review the initial structure and settings before saving.",
    );
  }
  async function generate() {
    const keys: (keyof typeof fields)[] = [
      "spacing",
      "mass",
      "temperature",
      "seed",
      "dt",
      "steps",
    ];
    if (model === "lj") keys.push("epsilon", "sigma", "cutoff");
    if (ensemble !== "nve") keys.push("tdamp");
    if (ensemble === "npt") keys.push("pressure", "pdamp");
    const values = Object.fromEntries(keys.map((key) => [key, numeric(key)]));
    const result = await api<Draft>("builder/lattice", {
      lattice,
      repeats: repeats.map((n) => (n.trim() ? Number(n) : null)),
      model,
      ensemble,
      ...values,
    });
    edit(result.document);
    await validate(result.document);
  }
  async function load(value: string) {
    const result = await api<Draft & { path: string; convention: string }>(
      "builder/load",
      {
        path: value,
      },
    );
    edit(result.document);
    setConvention(result.convention || "unspecified");
    setHistory([]);
    setPath(result.path.replace(/\.json$/i, "-copy.json"));
    setMessage(
      "Loaded into the editor. Save under a new name to keep the original input.",
    );
  }
  async function select(value: string, mode: BrowseMode) {
    await act(async () => {
      if (mode === "input") await load(value);
      else setSource(value);
    });
  }
  async function importStructure() {
    const result = await api<Draft>("builder/import", {
      path,
      source,
      format: kind,
      options: JSON.parse(options),
    });
    edit(result.document);
    setConvention("unspecified");
    setHistory([]);
    setMessage(
      "Structure import drafted with no interactions. Choose its unit convention, configure potentials, then validate.",
    );
  }
  function download() {
    const url = URL.createObjectURL(
      new Blob([text], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = path.split("/").at(-1) || "system.json";
    link.click();
    URL.revokeObjectURL(url);
  }
  function parameter(name: keyof typeof fields, label: string, hint?: string) {
    return (
      <label className="builder-field" key={name} htmlFor={`build-${name}`}>
        {label}
        <input
          id={`build-${name}`}
          type="number"
          step="any"
          value={fields[name]}
          onChange={(e) =>
            setFields((old) => ({ ...old, [name]: e.target.value }))
          }
        />
        {hint && <span className="muted small">{hint}</span>}
      </label>
    );
  }
  return (
    <section id="page-builder" className="page content-page builder-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">YOUR SYSTEM</p>
          <h1>Build, inspect, then simulate.</h1>
          <p className="muted">
            Generate a model lattice, import your structure, or edit a complete
            engine run file.
          </p>
        </div>
      </div>
      <div className="builder-feedback" aria-live="polite" aria-busy={busy}>
        {busy && <p>Working...</p>}
        {error && (
          <p className="builder-error" role="alert">
            {error}
          </p>
        )}
        {message && <p>{message}</p>}
        {preview && (
          <>
            <p id="builder-summary">
              <strong>{preview.particles.toLocaleString()} particles</strong> |{" "}
              {preview.steps.toLocaleString()} steps |{" "}
              {preview.periodic ? "cell present" : "open boundaries"}
              {preview.stages.length
                ? " | stages: " +
                  preview.stages.map(([name]) => name).join(" > ")
                : ""}
            </p>
            {preview.warnings
              .filter((warning) => !warning.startsWith("No interactions"))
              .map((warning) => (
                <p className="muted small" key={warning}>
                  {warning}
                </p>
              ))}
            <div id="builder-preflight" className="preflight">
              <strong>
                Scientific preflight{" "}
                {preview.preflight.blocking
                  ? ": fix errors before saving"
                  : ": no blocking issue found"}
              </strong>
              {preview.preflight.issues.map((issue, i) => (
                <div className={`preflight-${issue.level}`} key={i}>
                  <p>
                    <strong>{issue.level.toUpperCase()}</strong>
                    {issue.stage ? ` [${issue.stage}]` : ""}: {issue.message}
                  </p>
                  {issue.pairs?.length ? (
                    <button
                      onClick={() =>
                        setSelected([
                          ...new Set(issue.pairs!.flatMap((p) => p.rows)),
                        ])
                      }
                    >
                      Select affected atoms
                    </button>
                  ) : null}
                </div>
              ))}
              <p className="muted small">{preview.preflight.scope}</p>
            </div>
          </>
        )}
      </div>
      <fieldset className="builder-fieldset" disabled={busy || !ready}>
        <div className="builder-layout">
          <aside className="panel builder-controls">
            <div className="panel-heading">Create a draft</div>
            <div className="panel-body">
              <label htmlFor="builder-units">Numerical unit convention</label>
              <select
                id="builder-units"
                value={convention}
                onChange={(e) => {
                  setConvention(e.target.value);
                  setPreview(null);
                  setSaved("");
                  setSelected([]);
                }}
              >
                <option value="unspecified">
                  Unspecified: review units before running
                </option>
                <option value="reduced">Reduced units (k_B = 1)</option>
                <option value="ev_angstrom_ps">
                  eV, angstrom, ps (temperature = k_B*T in eV)
                </option>
              </select>
              <p className="muted small">
                Labels never convert values. For eV/angstrom/ps, mass is
                eV*ps^2/angstrom^2 and pressure is eV/angstrom^3.
              </p>
              <details>
                <summary>Worked examples</summary>
                {examples.map((example) => (
                  <article className="builder-example" key={example.id}>
                    <h3>{example.name}</h3>
                    <p className="muted small">{example.description}</p>
                    <button
                      id={`builder-example-${example.id}`}
                      onClick={() =>
                        void act(async () => {
                          const result = await api<
                            Draft & {
                              convention: string;
                              preview: ModelPreview;
                              description: string;
                            }
                          >("builder/example", { path, name: example.id });
                          if (text)
                            setHistory((old) => [
                              ...old.slice(-11),
                              { document: text, convention },
                            ]);
                          edit(result.document);
                          setConvention(result.convention);
                          setPreview(result.preview);
                          setMessage(result.description);
                        })
                      }
                    >
                      Load {example.name}
                    </button>
                  </article>
                ))}
              </details>
              <p className="muted small">
                Generation and import replace the editor draft. Files are kept
                until you save under a new name.
              </p>
              <details open>
                <summary>Model lattice (input units)</summary>
                <label htmlFor="build-lattice">Lattice</label>
                <select
                  id="build-lattice"
                  value={lattice}
                  onChange={(e) => setLattice(e.target.value)}
                >
                  <option value="fcc">Face-centered cubic (FCC)</option>
                  <option value="bcc">Body-centered cubic (BCC)</option>
                  <option value="sc">Simple cubic</option>
                </select>
                <div className="three-fields">
                  {repeats.map((n, i) => (
                    <label
                      className="builder-field"
                      key={i}
                      htmlFor={`build-repeat-${i}`}
                    >
                      Repeat {"XYZ"[i]}
                      <input
                        id={`build-repeat-${i}`}
                        type="number"
                        min="1"
                        step="1"
                        value={n}
                        onChange={(e) =>
                          setRepeats((old) =>
                            old.map((v, j) => (i === j ? e.target.value : v)),
                          )
                        }
                      />
                    </label>
                  ))}
                </div>
                {parameter(
                  "spacing",
                  "Lattice constant",
                  "Unit-cell edge length, not nearest-neighbor distance.",
                )}
                <div className="two-fields">
                  {parameter("mass", "Particle mass")}
                  {parameter(
                    "temperature",
                    "Initial temperature (k_B*T in input energy units)",
                  )}
                </div>
                {parameter(
                  "seed",
                  "Velocity seed",
                  "Zero center-of-mass velocity; reproducible initial state.",
                )}
                <label htmlFor="build-model">Interactions</label>
                <select
                  id="build-model"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                >
                  <option value="lj">Lennard-Jones model</option>
                  <option value="free">Free particles (no interactions)</option>
                </select>
                {model === "lj" && (
                  <div className="three-fields">
                    {parameter("epsilon", "Epsilon")}
                    {parameter("sigma", "Sigma")}
                    {parameter("cutoff", "Cutoff")}
                  </div>
                )}
                <label htmlFor="build-ensemble">Dynamics</label>
                <select
                  id="build-ensemble"
                  value={ensemble}
                  onChange={(e) => setEnsemble(e.target.value)}
                >
                  <option value="nve">NVE: fixed cell, no heat bath</option>
                  <option value="nvt" disabled={!arrays}>
                    NVT: fixed cell, temperature control
                  </option>
                  <option value="npt" disabled={!arrays}>
                    NPT: temperature and pressure control
                  </option>
                </select>
                {ensemble !== "nve" &&
                  parameter("tdamp", "Temperature damping time")}
                {ensemble === "npt" && (
                  <div className="two-fields">
                    {parameter("pressure", "Target pressure")}
                    {parameter("pdamp", "Pressure damping time")}
                  </div>
                )}
                <div className="two-fields">
                  {parameter("dt", "Timestep")}
                  {parameter("steps", "Steps")}
                </div>
                <button
                  id="builder-generate"
                  className="primary wide"
                  onClick={() => void act(generate)}
                >
                  Generate lattice draft
                </button>
                <p className="muted small">
                  Default coordinates and thermal energy use reduced units. This
                  does not assign a real material or force field. Up to 10,000
                  particles.
                </p>
              </details>
              <details>
                <summary>Import a structure</summary>
                <label htmlFor="builder-source">
                  Structure in server workspace
                </label>
                <div className="input-row">
                  <input
                    id="builder-source"
                    value={source}
                    onChange={(e) => setSource(e.target.value)}
                    placeholder="structures/sample.data"
                  />
                  <button onClick={() => setBrowse("structure")}>Browse</button>
                </div>
                <label htmlFor="builder-format">File format</label>
                <select
                  id="builder-format"
                  value={kind}
                  onChange={(e) => setKind(e.target.value)}
                >
                  {Object.entries({
                    lammps_data: "LAMMPS data",
                    xyz: "XYZ",
                    extxyz: "Extended XYZ",
                    pdb: "PDB",
                    gro: "GROMACS GRO",
                    cfg: "CFG",
                    yaml: "YAML",
                    lammps_dump: "LAMMPS text dump",
                    dcd: "DCD (server file)",
                  }).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
                <label htmlFor="builder-import-options">
                  Import options (JSON)
                </label>
                <textarea
                  id="builder-import-options"
                  rows={4}
                  value={options}
                  onChange={(e) => setOptions(e.target.value)}
                  spellCheck={false}
                />
                <p className="muted small">
                  For XYZ/PDB supply masses, for example{" "}
                  {`{"mass_by_element": [["Ar", 39.948]]}`}. Data files may need{" "}
                  {`{"atom_style": "atomic"}`}. Match length, energy and mass
                  units explicitly.
                </p>
                <button
                  id="builder-import"
                  className="wide"
                  onClick={() => void act(importStructure)}
                >
                  Create import draft
                </button>
              </details>
              <details>
                <summary>Load or upload a file</summary>
                <button
                  id="builder-load"
                  className="wide"
                  onClick={() => setBrowse("input")}
                >
                  Edit a workspace JSON file
                </button>
                <label htmlFor="builder-local-json">
                  Open JSON from this computer
                </label>
                <input
                  id="builder-local-json"
                  type="file"
                  accept=".json,application/json"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (file)
                      void act(async () => {
                        if (file.size > 2 * 1024 * 1024)
                          throw new Error(
                            "Choose a JSON file no larger than 2 MiB",
                          );
                        edit(await file.text());
                        setConvention("unspecified");
                        setHistory([]);
                        setMessage(
                          "Local draft loaded. Relative dependency paths refer to the save directory on the server.",
                        );
                      });
                  }}
                />
                <label htmlFor="builder-upload-path">
                  New upload path on server
                </label>
                <input
                  id="builder-upload-path"
                  value={uploadPath}
                  onChange={(e) => setUploadPath(e.target.value)}
                />
                <label htmlFor="builder-upload">
                  Upload a text structure (up to 2 MiB)
                </label>
                <input
                  id="builder-upload"
                  type="file"
                  accept=".data,.lmp,.xyz,.extxyz,.pdb,.gro,.cfg,.yaml,.dump"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (file)
                      void act(async () => {
                        if (file.size > 2 * 1024 * 1024)
                          throw new Error(
                            "Choose a text structure no larger than 2 MiB",
                          );
                        const result = await api<{ path: string }>(
                          "builder/upload",
                          { path: uploadPath, content: await file.text() },
                        );
                        setSource(result.path);
                        setMessage(
                          "Uploaded structure. Choose its format under Import a structure.",
                        );
                      });
                  }}
                />
                <p className="muted small">
                  Uploads and saved inputs stay inside the server workspace.
                  Existing files are never replaced.
                </p>
              </details>
            </div>
          </aside>
          <div className="builder-main">
            <InitialStructure
              preview={preview}
              selected={selected}
              onPick={(row) =>
                setSelected((old) =>
                  old.includes(row)
                    ? old.filter((i) => i !== row)
                    : [...old, row],
                )
              }
            />
            <div className="builder-actions">
              <button
                id="builder-undo"
                disabled={!history.length}
                onClick={() => {
                  const previous = history.at(-1)!;
                  setHistory(history.slice(0, -1));
                  edit(previous.document);
                  setConvention(previous.convention);
                  setMessage(
                    "Restored the previous draft. Validate to refresh the preview.",
                  );
                }}
              >
                Undo last guided edit
              </button>
            </div>
            <GuidedEditor
              text={text}
              path={path}
              convention={convention}
              preview={preview}
              selected={selected}
              onSelection={setSelected}
              onDraft={applyDraft}
              run={act}
              arrays={arrays}
            />
            <div className="panel builder-editor">
              <div className="panel-heading">Full run-file editor</div>
              <div className="panel-body">
                <p className="muted small">
                  Edit positions, types, masses, charges, cell, potentials,
                  bonded topology, minimization and stages using the
                  engine&apos;s JSON format. Python callbacks require the Python
                  API.
                </p>
                <label htmlFor="builder-path">
                  Save as a new workspace run file
                </label>
                <input
                  id="builder-path"
                  value={path}
                  onChange={(e) => destination(e.target.value)}
                  spellCheck={false}
                />
                <label htmlFor="builder-document">Run file (JSON)</label>
                <textarea
                  id="builder-document"
                  rows={18}
                  value={text}
                  onChange={(e) => edit(e.target.value)}
                  spellCheck={false}
                  placeholder="Generate a lattice or load your own JSON input to begin."
                />
                <div className="builder-actions">
                  <button
                    id="builder-format-json"
                    disabled={!text}
                    onClick={() =>
                      void act(async () => {
                        const result = await api<Draft>("builder/format", {
                          document: text,
                        });
                        edit(result.document);
                      })
                    }
                  >
                    Format JSON
                  </button>
                  <button
                    id="builder-validate"
                    disabled={!text}
                    onClick={() =>
                      void act(async () => {
                        setPreview(null);
                        await validate();
                      })
                    }
                  >
                    Validate and preview
                  </button>
                  <button
                    id="builder-download"
                    disabled={!text}
                    onClick={download}
                  >
                    Download draft
                  </button>
                  <button
                    id="builder-save"
                    className="primary"
                    disabled={!text || !!saved || !!preview?.preflight.blocking}
                    onClick={() =>
                      void act(async () => {
                        const result = await api<
                          ModelPreview & { path: string }
                        >("builder/save", { path, document: text, convention });
                        setPreview(result);
                        setSaved(result.path);
                        setMessage(
                          `Saved ${result.path}. Ready to configure output and run.`,
                        );
                      })
                    }
                  >
                    Validate and save new input
                  </button>
                  <button
                    id="builder-use"
                    className="primary"
                    disabled={!saved || !!preview?.preflight.blocking}
                    onClick={() => void act(() => onUse(saved))}
                  >
                    Use in simulation
                  </button>
                </div>
                <p className="muted small">
                  Paths inside JSON are relative to this save directory.
                  Changing the destination requires validation again. Saving
                  does not start a simulation.
                </p>
              </div>
            </div>
          </div>
        </div>
      </fieldset>
      {browse && (
        <FileBrowser
          mode={browse}
          models
          onClose={() => setBrowse(null)}
          onSelect={select}
          onError={setError}
        />
      )}
    </section>
  );
}
