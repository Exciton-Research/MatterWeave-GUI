"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import {
  atomRows,
  finiteInput,
  modelEntries,
  dynamicsFields,
  dynamicsSpec,
} from "../builder-forms";
import type { DynamicsFields, ModelSpec } from "../builder-forms";
import type { ModelPreview } from "../types";

export interface EditedDraft {
  document: string;
  preview: ModelPreview;
  report: string;
}
const titles: Record<string, string> = {
  lennard_jones: "Lennard-Jones",
  lennard_jones_mixture: "Typed Lennard-Jones",
  eam: "EAM (potential file)",
  bonds: "Harmonic bonds",
  angles: "Harmonic angles",
  dihedrals: "Fourier dihedrals",
};
const defaults: Record<string, Record<string, string>> = {
  lennard_jones: { epsilon: "1", sigma: "1", cutoff: "2.5", skin: ".3" },
  lennard_jones_mixture: { skin: ".3" },
  eam: {
    file: "",
    element: "Cu",
    format: "funcfl",
    array_backend: "reference",
  },
  bonds: { stiffness: "2", length: "1" },
  angles: { stiffness: "2", theta0: "1.5707963267948966" },
  dihedrals: {},
};
const rowColumns: Record<string, string[]> = {
  lennard_jones_mixture: ["Type A", "Type B", "Epsilon", "Sigma", "Cutoff"],
  bonds: ["Atom A", "Atom B"],
  angles: ["Atom A", "Atom B", "Atom C"],
  dihedrals: ["Atom A", "Atom B", "Atom C", "Atom D"],
};
const rowKeys: Record<string, string> = {
  lennard_jones_mixture: "coefficients",
  bonds: "bonds",
  angles: "angles",
  dihedrals: "dihedrals",
};

function DynamicsForm({
  value,
  onChange,
  prefix,
  arrays,
  stage = false,
}: {
  value: DynamicsFields;
  onChange: (value: DynamicsFields) => void;
  prefix: string;
  arrays: boolean;
  stage?: boolean;
}) {
  function field(key: keyof DynamicsFields, label: string) {
    return (
      <label className="builder-field" htmlFor={`${prefix}-${key}`}>
        {label}
        <input
          id={`${prefix}-${key}`}
          type="number"
          step="any"
          value={value[key]}
          onChange={(e) => onChange({ ...value, [key]: e.target.value })}
        />
      </label>
    );
  }
  return (
    <>
      {stage && (
        <>
          <label htmlFor={`${prefix}-name`}>
            Stage name
            <input
              id={`${prefix}-name`}
              value={value.name}
              onChange={(e) => onChange({ ...value, name: e.target.value })}
            />
          </label>
          <label htmlFor={`${prefix}-kind`}>
            Stage kind
            <select
              id={`${prefix}-kind`}
              value={value.kind}
              onChange={(e) => onChange({ ...value, kind: e.target.value })}
            >
              <option value="dynamics">Dynamics</option>
              <option value="minimize">Minimization</option>
            </select>
          </label>
        </>
      )}
      {stage && value.kind === "minimize" ? (
        <>
          <label>
            Method
            <select
              value={value.method}
              onChange={(e) => onChange({ ...value, method: e.target.value })}
            >
              {["cg", "sd", "fire", "quickmin", "hftn"].map((method) => (
                <option key={method}>{method}</option>
              ))}
            </select>
          </label>
          <div className="two-fields">
            {field("ftol", "Force tolerance")}
            {field("maxiter", "Max iterations")}
          </div>
        </>
      ) : (
        <>
          <label htmlFor={`${prefix}-ensemble`}>
            Dynamics
            <select
              id={`${prefix}-ensemble`}
              value={value.ensemble}
              onChange={(e) => onChange({ ...value, ensemble: e.target.value })}
            >
              <option value="nve">NVE</option>
              <option value="nvt" disabled={!arrays}>
                NVT
              </option>
              <option value="npt" disabled={!arrays}>
                Isotropic NPT
              </option>
              <option value="langevin">Langevin</option>
            </select>
          </label>
          <div className="two-fields">
            {field("dt", "Timestep")}
            {field("steps", "Steps")}
          </div>
          {value.ensemble !== "nve" && (
            <div className="two-fields">
              {field("temperature", "Bath temperature (input units)")}
              {field("tdamp", "Temperature damping time")}
            </div>
          )}
          {value.ensemble === "npt" && (
            <div className="two-fields">
              {field("pressure", "Target pressure")}
              {field("pdamp", "Pressure damping time")}
            </div>
          )}
          {value.ensemble === "langevin" && field("seed", "Seed")}
        </>
      )}
    </>
  );
}

export function GuidedEditor({
  text,
  path,
  convention,
  preview,
  selected,
  onSelection,
  onDraft,
  run,
  arrays,
}: {
  text: string;
  path: string;
  convention: string;
  preview: ModelPreview | null;
  selected: number[];
  onSelection: (rows: number[]) => void;
  onDraft: (result: EditedDraft) => void;
  run: (task: () => Promise<void>) => Promise<void>;
  arrays: boolean;
}) {
  const parsed = useMemo(() => {
    try {
      return JSON.parse(text) as Record<string, unknown>;
    } catch {
      return null;
    }
  }, [text]);
  const specs = useMemo(() => modelEntries(parsed?.potentials), [parsed]);
  const [range, setRange] = useState("1");
  const [properties, setProperties] = useState({
    type: "",
    mass: "",
    charge: "",
  });
  const [page, setPage] = useState(0);
  const [repeats, setRepeats] = useState(["2", "1", "1"]);
  const [axis, setAxis] = useState("2");
  const [padding, setPadding] = useState("5");
  const [interaction, setInteraction] = useState(-1);
  const [style, setStyle] = useState("lennard_jones");
  const [parameters, setParameters] = useState(defaults.lennard_jones);
  const [rows, setRows] = useState<string[][]>([]);
  const [terms, setTerms] = useState<string[][]>([["1", "1", "0"]]);
  const [cutoffMode, setCutoffMode] = useState("energy_shift");
  const [mix, setMix] = useState("geometric");
  const [dynamics, setDynamics] = useState(dynamicsFields());
  const [stages, setStages] = useState<DynamicsFields[]>([]);
  const [minimize, setMinimize] = useState({
    enabled: false,
    method: "cg",
    ftol: "0.000001",
    maxiter: "1000",
  });
  useEffect(() => {
    if (!parsed) return;
    setDynamics(dynamicsFields(parsed));
    const list = Array.isArray(parsed.stages) ? parsed.stages : [];
    setStages(
      list.map((s, i) =>
        dynamicsFields(
          s && typeof s === "object" && !Array.isArray(s)
            ? (s as Record<string, unknown>)
            : {},
          `stage-${i + 1}`,
        ),
      ),
    );
    const m = parsed.minimize as Record<string, unknown> | undefined;
    setMinimize({
      enabled: !!m,
      method: String(m?.method || "cg"),
      ftol: String(m?.ftol ?? 0.000001),
      maxiter: String(m?.maxiter ?? 1000),
    });
    setPage(0);
  }, [parsed]);
  function loadInteraction(index: number) {
    setInteraction(index);
    const spec = specs[index];
    if (!spec) return;
    chooseStyle(spec.style, spec);
  }
  useEffect(() => {
    if (interaction < 0) return;
    if (!specs[interaction]) {
      setInteraction(-1);
      return;
    }
    chooseStyle(specs[interaction].style, specs[interaction]);
  }, [specs, interaction]);
  function chooseStyle(kind: string, spec?: ModelSpec) {
    setStyle(kind);
    setParameters(
      Object.fromEntries(
        Object.entries(defaults[kind] || {}).map(([key, value]) => [
          key,
          String(
            spec?.[key] ??
              (key === "array_backend" && !spec && arrays ? "numpy" : value),
          ),
        ]),
      ),
    );
    const topology = spec?.[rowKeys[kind]];
    setRows(
      Array.isArray(topology)
        ? topology.map((r: unknown) =>
            Array.isArray(r)
              ? r.map((v) =>
                  String(
                    kind === "lennard_jones_mixture" || typeof v !== "number"
                      ? v
                      : v + 1,
                  ),
                )
              : (rowColumns[kind] || []).map(() => ""),
          )
        : [],
    );
    setTerms(
      Array.isArray(spec?.terms)
        ? (spec.terms as unknown[]).map((r) =>
            Array.isArray(r) ? r.map(String) : ["", "", ""],
          )
        : [["1", "1", "0"]],
    );
    setCutoffMode(String(spec?.cutoff_mode || "energy_shift"));
    setMix(String(spec?.mix || "geometric"));
  }
  async function apply(operation: string, options: unknown) {
    await run(async () =>
      onDraft(
        await api<EditedDraft>("builder/edit", {
          path,
          document: text,
          operation,
          options,
          convention,
        }),
      ),
    );
  }
  function matrix(
    value: string[][],
    columns: string[],
    change: (rows: string[][]) => void,
    id: string,
    initial?: string[],
  ) {
    return (
      <div className="guided-table">
        <table>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column}>{column}</th>
              ))}
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {value.map((row, i) => (
              <tr key={i}>
                {columns.map((column, j) => (
                  <td key={column}>
                    <input
                      aria-label={`${id} ${i + 1} ${column}`}
                      type="number"
                      step="any"
                      value={row[j] ?? ""}
                      onChange={(e) =>
                        change(
                          value.map((r, n) =>
                            n === i
                              ? r.map((v, a) => (a === j ? e.target.value : v))
                              : r,
                          ),
                        )
                      }
                    />
                  </td>
                ))}
                <td>
                  <button
                    aria-label={`Remove ${id} ${i + 1}`}
                    onClick={() => change(value.filter((_, n) => n !== i))}
                  >
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <button
          id={`guided-add-${id}`}
          onClick={() => change([...value, initial || columns.map(() => "1")])}
        >
          Add row
        </button>
      </div>
    );
  }
  function interactionSpec() {
    const spec: ModelSpec = { style };
    for (const [name, value] of Object.entries(parameters))
      spec[name] = ["file", "element", "format", "array_backend"].includes(name)
        ? value
        : finiteInput(value, name);
    if (rowKeys[style])
      spec[rowKeys[style]] = rows.map((row) =>
        row.map((v, i) => {
          const n = finiteInput(v, `${rowColumns[style][i]}`);
          return style === "lennard_jones_mixture" ? n : n - 1;
        }),
      );
    if (style === "lennard_jones" || style === "lennard_jones_mixture")
      spec.cutoff_mode = cutoffMode;
    if (style === "lennard_jones_mixture") spec.mix = mix;
    if (style === "dihedrals")
      spec.terms = terms.map((row) =>
        row.map((v) => finiteInput(v, "Dihedral coefficient")),
      );
    return spec;
  }
  const visible = preview?.atoms.slice(page * 50, (page + 1) * 50) || [];
  const chosen = new Set(selected);
  return (
    <div className="panel guided-editor" id="guided-editor">
      <div className="panel-heading">Guided parameters and structure tools</div>
      <div className="panel-body">
        <p className="muted small">
          Each Apply updates the draft and validates it. Other settings are
          preserved. Atom rows start at 1 in these forms.
        </p>
        {!parsed && <p>Generate or load a valid JSON draft first.</p>}
        <details open>
          <summary>Atoms and selection</summary>
          <p className="muted small">
            Validate to load atom properties. Click a particle in the preview,
            use row ranges, or select checkboxes.
          </p>
          <div className="input-row">
            <input
              id="guided-selection"
              aria-label="Atom rows"
              value={range}
              onChange={(e) => setRange(e.target.value)}
              placeholder="1, 3-8"
            />
            <button
              id="guided-select"
              disabled={!preview}
              onClick={() =>
                void run(async () =>
                  onSelection(atomRows(range, preview!.particles)),
                )
              }
            >
              Select rows
            </button>
          </div>
          <div className="builder-actions">
            <button
              id="guided-select-all"
              disabled={!preview}
              onClick={() => onSelection(preview!.atoms.map((a) => a.row))}
            >
              Select all
            </button>
            <button onClick={() => onSelection([])}>Clear selection</button>
            <strong id="guided-selected">{selected.length} selected</strong>
          </div>
          <div className="guided-table">
            <table>
              <thead>
                <tr>
                  <th>Select</th>
                  <th>Atom</th>
                  <th>Type</th>
                  <th>Mass</th>
                  <th>Charge</th>
                  <th>X / Y / Z</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((a) => (
                  <tr
                    key={a.row}
                    className={chosen.has(a.row) ? "atom-selected" : ""}
                  >
                    <td>
                      <input
                        id={`atom-select-${a.row + 1}`}
                        aria-label={`Select atom ${a.row + 1}`}
                        type="checkbox"
                        checked={chosen.has(a.row)}
                        onChange={() =>
                          onSelection(
                            chosen.has(a.row)
                              ? selected.filter((i) => i !== a.row)
                              : [...selected, a.row],
                          )
                        }
                      />
                    </td>
                    <td>{a.row + 1}</td>
                    <td>{a.type}</td>
                    <td>{a.mass.toPrecision(6)}</td>
                    <td>{a.charge}</td>
                    <td>
                      {a.position.map((n) => n.toPrecision(5)).join(" / ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="builder-actions">
            <button disabled={page === 0} onClick={() => setPage(page - 1)}>
              Previous 50
            </button>
            <span>
              Rows {visible.length ? page * 50 + 1 : 0}-
              {page * 50 + visible.length}
            </span>
            <button
              disabled={!preview || (page + 1) * 50 >= preview.particles}
              onClick={() => setPage(page + 1)}
            >
              Next 50
            </button>
          </div>
          <div className="three-fields">
            {(
              [
                ["type", "New particle type"],
                ["mass", "New mass"],
                ["charge", "New charge"],
              ] as const
            ).map(([key, label]) => (
              <label htmlFor={`guided-${key}`} key={key}>
                {label}
                <input
                  id={`guided-${key}`}
                  type="number"
                  step="any"
                  value={properties[key]}
                  placeholder="Keep current"
                  onChange={(e) =>
                    setProperties({ ...properties, [key]: e.target.value })
                  }
                />
              </label>
            ))}
          </div>
          <button
            id="guided-assign"
            disabled={!selected.length}
            onClick={() =>
              void run(async () => {
                const values = Object.fromEntries(
                  Object.entries(properties)
                    .filter(([, v]) => v.trim())
                    .map(([k, v]) => [k, finiteInput(v, k)]),
                );
                if (!Object.keys(values).length)
                  throw new Error(
                    "Enter at least one type, mass or charge value",
                  );
                onDraft(
                  await api<EditedDraft>("builder/edit", {
                    path,
                    document: text,
                    operation: "assign",
                    options: { rows: selected, ...values },
                    convention,
                  }),
                );
              })
            }
          >
            Apply to selected atoms
          </button>
          <button
            id="guided-delete"
            disabled={!selected.length}
            onClick={() => void apply("delete", { rows: selected })}
          >
            Delete selected atoms / create vacancies
          </button>
        </details>
        <details>
          <summary>Replicate, surfaces and imported structures</summary>
          <div className="three-fields">
            {repeats.map((n, i) => (
              <label key={i}>
                Repeat {"XYZ"[i]}
                <input
                  id={`guided-repeat-${i}`}
                  type="number"
                  step="1"
                  min="1"
                  value={n}
                  onChange={(e) =>
                    setRepeats(
                      repeats.map((v, j) => (i === j ? e.target.value : v)),
                    )
                  }
                />
              </label>
            ))}
          </div>
          <button
            id="guided-replicate"
            disabled={!parsed}
            onClick={() =>
              void run(async () => {
                onDraft(
                  await api<EditedDraft>("builder/edit", {
                    path,
                    document: text,
                    operation: "replicate",
                    options: {
                      repeats: repeats.map((n) =>
                        finiteInput(n, "Repeat count"),
                      ),
                    },
                    convention,
                  }),
                );
              })
            }
          >
            Replicate cell and topology
          </button>
          <label>
            Surface normal
            <select
              id="guided-surface-axis"
              value={axis}
              onChange={(e) => setAxis(e.target.value)}
            >
              {["X", "Y", "Z"].map((a, i) => (
                <option value={i} key={a}>
                  {a}
                </option>
              ))}
            </select>
          </label>
          <label>
            Total added vacuum
            <input
              id="guided-vacuum"
              type="number"
              step="any"
              value={padding}
              onChange={(e) => setPadding(e.target.value)}
            />
          </label>
          <button
            id="guided-surface"
            disabled={!parsed}
            onClick={() =>
              void run(async () =>
                onDraft(
                  await api<EditedDraft>("builder/edit", {
                    path,
                    document: text,
                    operation: "vacuum",
                    options: {
                      axis: Number(axis),
                      padding: finiteInput(padding, "Vacuum thickness"),
                    },
                    convention,
                  }),
                ),
              )
            }
          >
            Add vacuum and open boundary
          </button>
          <button
            id="guided-materialize"
            disabled={!parsed?.system}
            onClick={() => void apply("materialize", {})}
          >
            Make imported coordinates explicit
          </button>
          <p className="muted small">
            Deletion removes touching bonds/angles/dihedrals and renumbers
            surviving topology. Replication keeps finite molecules whole. Custom
            atom-selection models require the full editor.
          </p>
        </details>
        <details>
          <summary>Interactions and bonded topology</summary>
          <label>
            Edit interaction
            <select
              id="guided-interaction"
              value={interaction}
              onChange={(e) => loadInteraction(Number(e.target.value))}
            >
              <option value={-1}>Add a new interaction</option>
              {specs.map((spec, i) => (
                <option value={i} key={i}>
                  {i + 1}. {titles[spec.style] || spec.style}
                </option>
              ))}
            </select>
          </label>
          <label>
            Model
            <select
              id="guided-style"
              value={style}
              onChange={(e) => chooseStyle(e.target.value)}
            >
              {Object.entries(titles).map(([s, title]) => (
                <option value={s} key={s}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <div className="three-fields">
            {Object.entries(parameters).map(([name, value]) => (
              <label htmlFor={`guided-parameter-${name}`} key={name}>
                {name === "array_backend" ? "EAM evaluation" : name}
                {name === "array_backend" ? (
                  <select
                    id={`guided-parameter-${name}`}
                    value={value}
                    onChange={(e) =>
                      setParameters({ ...parameters, [name]: e.target.value })
                    }
                  >
                    <option value="reference">Reference</option>
                    <option value="numpy" disabled={!arrays}>
                      NumPy
                    </option>
                  </select>
                ) : (
                  <input
                    id={`guided-parameter-${name}`}
                    type={
                      ["file", "element", "format"].includes(name)
                        ? "text"
                        : "number"
                    }
                    step="any"
                    value={value}
                    onChange={(e) =>
                      setParameters({ ...parameters, [name]: e.target.value })
                    }
                  />
                )}
              </label>
            ))}
          </div>
          {(style === "lennard_jones" || style === "lennard_jones_mixture") && (
            <label>
              Cutoff convention
              <select
                id="guided-cutoff-mode"
                value={cutoffMode}
                onChange={(e) => setCutoffMode(e.target.value)}
              >
                {["energy_shift", "force_shift", "quadratic_shift"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          )}
          {style === "lennard_jones_mixture" && (
            <label>
              Mixing rule
              <select value={mix} onChange={(e) => setMix(e.target.value)}>
                {["geometric", "arithmetic", "sixthpower"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          )}
          {rowColumns[style] &&
            matrix(rows, rowColumns[style], setRows, "topology")}
          {style === "dihedrals" &&
            matrix(
              terms,
              ["Amplitude", "Multiplicity", "Phase (radians)"],
              setTerms,
              "fourier",
              ["1", "1", "0"],
            )}
          <div className="builder-actions">
            <button
              id="guided-apply-interaction"
              disabled={!parsed}
              onClick={() =>
                void run(async () =>
                  onDraft(
                    await api<EditedDraft>("builder/edit", {
                      path,
                      document: text,
                      operation: "interaction",
                      options: {
                        action: interaction < 0 ? "add" : "replace",
                        index: interaction,
                        spec: interactionSpec(),
                      },
                      convention,
                    }),
                  ),
                )
              }
            >
              {interaction < 0
                ? "Add interaction"
                : "Apply interaction changes"}
            </button>
            <button
              id="guided-remove-interaction"
              disabled={interaction < 0}
              onClick={() =>
                void apply("interaction", {
                  action: "remove",
                  index: interaction,
                })
              }
            >
              Remove interaction
            </button>
          </div>
          <p className="muted small">
            Bond, angle and dihedral atom numbers are 1-based here and converted
            to engine rows. Angles/phases are in radians. Harmonic energy is
            k*(r-r0)^2/2. EAM files are relative to the input save directory. No
            force field is inferred.
          </p>
        </details>
        <details>
          <summary>Dynamics, minimization and stages</summary>
          <DynamicsForm
            value={dynamics}
            onChange={setDynamics}
            prefix="guided-run"
            arrays={arrays}
          />
          <div className="builder-actions">
            <button
              id="guided-apply-dynamics"
              disabled={!parsed || !!parsed.stages}
              onClick={() =>
                void run(async () =>
                  onDraft(
                    await api<EditedDraft>("builder/edit", {
                      path,
                      document: text,
                      operation: "dynamics",
                      options: dynamicsSpec({ ...dynamics, kind: "dynamics" }),
                      convention,
                    }),
                  ),
                )
              }
            >
              Apply single-stage settings
            </button>
            <button
              id="guided-single"
              disabled={!parsed?.stages}
              onClick={() =>
                void run(async () =>
                  onDraft(
                    await api<EditedDraft>("builder/edit", {
                      path,
                      document: text,
                      operation: "single",
                      options: dynamicsSpec({ ...dynamics, kind: "dynamics" }),
                      convention,
                    }),
                  ),
                )
              }
            >
              Replace stages with single-stage settings
            </button>
          </div>
          <label className="check">
            <input
              id="guided-minimize-enabled"
              type="checkbox"
              checked={minimize.enabled}
              onChange={(e) =>
                setMinimize({ ...minimize, enabled: e.target.checked })
              }
            />
            Minimize before dynamics
          </label>
          <div className="three-fields">
            <label>
              Method
              <select
                value={minimize.method}
                onChange={(e) =>
                  setMinimize({ ...minimize, method: e.target.value })
                }
              >
                {["cg", "sd", "fire", "quickmin", "hftn"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <label>
              Force tolerance
              <input
                id="guided-ftol"
                value={minimize.ftol}
                onChange={(e) =>
                  setMinimize({ ...minimize, ftol: e.target.value })
                }
              />
            </label>
            <label>
              Max iterations
              <input
                id="guided-maxiter"
                value={minimize.maxiter}
                onChange={(e) =>
                  setMinimize({ ...minimize, maxiter: e.target.value })
                }
              />
            </label>
          </div>
          <button
            id="guided-apply-minimize"
            disabled={!parsed || !!parsed.stages}
            onClick={() =>
              void run(async () =>
                onDraft(
                  await api<EditedDraft>("builder/edit", {
                    path,
                    document: text,
                    operation: "minimize",
                    options: {
                      enabled: minimize.enabled,
                      settings: {
                        method: minimize.method,
                        ftol: finiteInput(minimize.ftol, "Force tolerance"),
                        maxiter: finiteInput(
                          minimize.maxiter,
                          "Max iterations",
                        ),
                      },
                    },
                    convention,
                  }),
                ),
              )
            }
          >
            Apply minimization settings
          </button>
          <h3>Stage sequence</h3>
          {stages.map((stage, i) => (
            <div className="guided-stage" key={i}>
              <DynamicsForm
                value={stage}
                stage
                onChange={(value) =>
                  setStages(stages.map((s, n) => (n === i ? value : s)))
                }
                prefix={`guided-stage-${i}`}
                arrays={arrays}
              />
              <div className="builder-actions">
                <button
                  disabled={i === 0}
                  onClick={() =>
                    setStages(
                      stages.map((s, n) =>
                        n === i ? stages[i - 1] : n === i - 1 ? stage : s,
                      ),
                    )
                  }
                >
                  Move up
                </button>
                <button
                  onClick={() => setStages(stages.filter((_, n) => n !== i))}
                >
                  Remove stage
                </button>
              </div>
            </div>
          ))}
          <div className="builder-actions">
            <button
              id="guided-add-stage"
              onClick={() =>
                setStages([
                  ...stages,
                  dynamicsFields({}, `stage-${stages.length + 1}`),
                ])
              }
            >
              Add stage
            </button>
            <button
              id="guided-apply-stages"
              disabled={!stages.length || !arrays}
              onClick={() =>
                void run(async () =>
                  onDraft(
                    await api<EditedDraft>("builder/edit", {
                      path,
                      document: text,
                      operation: "stages",
                      options: { stages: stages.map(dynamicsSpec) },
                      convention,
                    }),
                  ),
                )
              }
            >
              Apply stage sequence
            </button>
          </div>
        </details>
      </div>
    </div>
  );
}
