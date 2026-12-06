"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { BrowseMode, WorkspaceDirectory } from "../types";

export function FileBrowser({
  mode,
  onClose,
  onSelect,
  onError,
  models = false,
}: {
  mode: BrowseMode | null;
  onClose: () => void;
  onSelect: (path: string, mode: BrowseMode) => Promise<void>;
  onError: (message: string) => void;
  models?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const sequence = useRef(0);
  const [directory, setDirectory] = useState<WorkspaceDirectory | null>(null);
  const [path, setPath] = useState(".");
  const [loading, setLoading] = useState(false);
  const browse = useCallback(
    async (value: string) => {
      const request = ++sequence.current;
      setLoading(true);
      try {
        const result = await api<WorkspaceDirectory>(
          (mode === "analysis"
            ? "analysis/browse?path="
            : models || mode === "structure"
              ? "builder/browse?path="
              : "browse?path=") + encodeURIComponent(value),
        );
        if (request === sequence.current) {
          setDirectory(result);
          setPath(result.path || ".");
        }
      } catch (e) {
        if (request === sequence.current)
          onError(e instanceof Error ? e.message : String(e));
      } finally {
        if (request === sequence.current) setLoading(false);
      }
    },
    [onError, models, mode],
  );
  useEffect(() => {
    if (mode) {
      setDirectory(null);
      dialog.current?.showModal();
      void browse(".");
    } else dialog.current?.close();
    return () => {
      sequence.current++;
    };
  }, [mode, browse]);
  const select = async (value: string) => {
    try {
      if (mode) {
        await onSelect(value, mode);
        onClose();
      }
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e));
    }
  };
  const items =
    directory?.items.filter(
      (item) =>
        item.directory ||
        (mode === "structure" && !item.name.endsWith(".json")) ||
        (mode === "analysis" &&
          (item.name.endsWith(".json") || item.name.endsWith(".json.gz"))) ||
        (mode === "checkpoint" && item.name.endsWith(".npz")) ||
        (mode === "input" &&
          item.name.endsWith(".json") &&
          !item.name.endsWith(".json.units.json")),
    ) ?? [];
  return (
    <dialog
      id="browser"
      ref={dialog}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className="dialog-head">
        <h2 id="browser-title">
          {mode === "result"
            ? "Open a saved result"
            : mode === "checkpoint"
              ? "Choose a checkpoint"
              : mode === "analysis"
                ? "Choose an analysis report"
                : mode === "structure"
                  ? "Choose a structure file"
                  : "Choose a run file"}
        </h2>
        <button
          id="browser-close"
          aria-label="Close file browser"
          onClick={onClose}
        >
          Close
        </button>
      </div>
      <div className="browser-path">
        <button
          id="browser-up"
          disabled={directory?.parent == null || loading}
          onClick={() => void browse(directory!.parent!)}
        >
          Up
        </button>
        <input
          id="browser-path"
          aria-label="Workspace directory"
          disabled={!directory || loading}
          value={path}
          onChange={(event) => setPath(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void browse(path);
          }}
        />
        <button
          id="browser-go"
          onClick={() => void browse(path)}
          disabled={loading}
        >
          Go
        </button>
      </div>
      <div id="browser-items" aria-busy={loading}>
        {loading ? (
          <p className="muted">Loading workspace...</p>
        ) : items.length ? (
          items.map((item) => (
            <button
              key={item.path}
              className="file-row"
              onClick={() =>
                item.directory ? void browse(item.path) : void select(item.path)
              }
            >
              <span>
                {item.directory
                  ? "DIR"
                  : item.name.endsWith(".npz")
                    ? "NPZ"
                    : item.name.split(".").at(-1)?.toUpperCase()}
              </span>
              <span>{item.name}</span>
            </button>
          ))
        ) : (
          <p className="muted">No matching files here.</p>
        )}
      </div>
      <div className="dialog-foot">
        <span id="browser-hint" className="muted small">
          {mode === "result"
            ? "Open a directory containing energies.csv."
            : "Select a file inside the workspace."}
        </span>
        <button
          id="browser-select"
          className="primary"
          hidden={mode !== "result"}
          disabled={!directory || loading}
          onClick={() => void select(directory!.path)}
        >
          Open this result directory
        </button>
      </div>
    </dialog>
  );
}
