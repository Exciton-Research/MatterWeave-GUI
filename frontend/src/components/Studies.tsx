"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { fmt } from "../format";
import type { Study, StudyResult } from "../types";

function ComparisonReport({ result }: { result: StudyResult }) {
  return (
    <div className="comparison-report">
      <p className="muted">{result.status}</p>
      {!!result.interactions.length && (
        <h2>Full interaction I = A - B + C - D</h2>
      )}
      {result.interactions.map((row) => (
        <div
          className="note"
          key={`${row.model}-${row.sampler}-${row.particles}`}
        >
          <strong>
            {row.model} | {row.sampler} | N={row.particles}
          </strong>
          <p>
            {fmt(row.result.estimate.mean, 6)} [
            {fmt(row.result.estimate.lower, 6)},{" "}
            {fmt(row.result.estimate.upper, 6)}] GPa |{" "}
            {row.result.interaction?.replaceAll("_", " ")}
          </p>
          {Object.entries(row.components).map(([name, component]) => (
            <p className="small" key={name}>
              {name.replaceAll("_", " ")}: {fmt(component.estimate.mean, 6)} [
              {fmt(component.estimate.lower, 6)},{" "}
              {fmt(component.estimate.upper, 6)}] GPa
            </p>
          ))}
        </div>
      ))}
      {!!result.diagnostics.length && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Comparison",
                  "Condition",
                  "Mean [95% interval], GPa",
                  "Decision",
                ].map((name) => (
                  <th key={name}>{name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.diagnostics.map((row, index) => (
                <tr key={index}>
                  <td>{row.label}</td>
                  <td>
                    {row.context.filter((value) => value !== "").join(" / ")}
                  </td>
                  <td>
                    {fmt(row.estimate.mean, 6)} [{fmt(row.estimate.lower, 6)},{" "}
                    {fmt(row.estimate.upper, 6)}]
                  </td>
                  <td className={`decision ${row.comparison}`}>
                    {row.comparison?.replaceAll("_", " ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function StudyCard({
  study,
  onError,
}: {
  study: Study;
  onError: (message: string) => void;
}) {
  const [result, setResult] = useState<StudyResult | null>(null);
  const [loading, setLoading] = useState(false);
  async function inspect() {
    setLoading(true);
    try {
      setResult(
        await api<StudyResult>(
          "study-result?name=" + encodeURIComponent(study.name),
        ),
      );
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }
  return (
    <article className="study-card">
      <span className="card-index">{study.name.toUpperCase()}</span>
      <h2>{study.study}</h2>
      <div className="study-grid">
        {[
          [study.replicas, "parents per reference group"],
          [study.new_independent_parents ?? "--", "new independent parents"],
          [study.completed_local ?? "--", "completed local cases"],
        ].map(([value, label]) => (
          <div key={label}>
            <strong>{value}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <p>{study.scope || "Read the registered protocol for scope."}</p>
      <p className="small">
        {study.stopping || "Fixed study definitions and retained outcomes."}
      </p>
      <details>
        <summary>Protocol and available evidence</summary>
        <pre>{[study.protocol, ...study.available_reports].join("\n")}</pre>
      </details>
      {study.name !== "copper-ensemble" && (
        <button disabled={loading} onClick={() => void inspect()}>
          {loading ? "Loading comparisons..." : "Inspect recorded comparisons"}
        </button>
      )}
      {result && <ComparisonReport result={result} />}
    </article>
  );
}

export function Studies({
  active,
  ready,
  onError,
}: {
  active: boolean;
  ready: boolean;
  onError: (message: string) => void;
}) {
  const [studies, setStudies] = useState<Study[]>([]);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  const sequence = useRef(0);
  useEffect(() => {
    if (!active || !ready) return;
    const request = ++sequence.current;
    setLoading(true);
    api<{ studies: Study[] }>("studies")
      .then((data) => {
        if (request === sequence.current) setStudies(data.studies);
      })
      .catch((e) => {
        if (request === sequence.current)
          onError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (request === sequence.current) setLoading(false);
      });
    return () => {
      sequence.current++;
    };
  }, [active, ready, refresh, onError]);
  return (
    <section id="page-studies" className="page content-page" hidden={!active}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">REGISTERED SCIENCE</p>
          <h1>Studies &amp; comparisons</h1>
          <p className="muted">
            Study definitions and recorded evidence from this workspace.
          </p>
        </div>
        <button
          id="refresh-studies"
          disabled={!ready || loading}
          onClick={() => setRefresh((value) => value + 1)}
        >
          Refresh
        </button>
      </div>
      <div id="studies-list" aria-busy={loading}>
        {studies.length ? (
          studies.map((study) => (
            <StudyCard key={study.name} study={study} onError={onError} />
          ))
        ) : (
          <p className="muted">
            {loading
              ? "Loading registered studies..."
              : "Choose a workspace containing the MatterWeave checkout to view registered studies."}
          </p>
        )}
      </div>
      <div className="note">
        A zero-containing interval alone does not establish agreement. The
        copper comparisons use the registered +/-0.2 GPa margin and preserve
        independent reference-cell parent groups. Recorded frame counts are not
        independent parent counts.
      </div>
    </section>
  );
}
