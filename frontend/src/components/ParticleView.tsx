"use client";

import { useEffect, useRef, useState } from "react";
import { ParticleScene } from "../scene";
import type { RecordedFrame } from "../types";

export function ParticleView({
  frame,
  title,
  visible,
  onExample,
  onOpen,
  onInspector,
  inspectorExpanded,
  ready,
}: {
  frame: RecordedFrame | null;
  title: string;
  visible: boolean;
  onExample: () => void;
  onOpen: () => void;
  onInspector: () => void;
  inspectorExpanded: boolean;
  ready: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ParticleScene | null>(null);
  const [mode, setMode] = useState("Particle centers");
  const [compatibility, setCompatibility] = useState(false);
  useEffect(() => {
    if (!canvas.current) return;
    if (
      !compatibility &&
      new URLSearchParams(window.location.search).get("renderer") === "canvas"
    ) {
      setCompatibility(true);
      return;
    }
    let view: ParticleScene;
    try {
      view = new ParticleScene(canvas.current, {
        compatibility,
        onContextLost: () => setCompatibility(true),
      });
    } catch (error) {
      if (compatibility) throw error;
      setCompatibility(true);
      return;
    }
    scene.current = view;
    setMode(view.mode);
    return () => {
      view.dispose();
      scene.current = null;
    };
  }, [compatibility]);
  useEffect(() => {
    scene.current?.setFrame(frame);
  }, [frame, visible, compatibility]);
  return (
    <>
      <div className="stage-toolbar">
        <div>
          <span className="eyebrow">PARTICLE VIEW</span>
          <h1 id="scene-title">{title}</h1>
        </div>
        <div className="toolbar-actions">
          <button
            id="reset-camera"
            title="Reset camera"
            onClick={() => scene.current?.reset()}
          >
            Reset view
          </button>
          <button
            id="toggle-inspector"
            aria-expanded={inspectorExpanded}
            onClick={onInspector}
          >
            Inspector
          </button>
        </div>
      </div>
      <div className="viewport">
        <canvas
          key={String(compatibility)}
          id="scene"
          data-renderer={mode.startsWith("WebGL") ? "webgl" : "canvas"}
          ref={canvas}
          aria-label="Recorded particle trajectory; drag to orbit, scroll to zoom"
        />
        <div id="empty-scene" className="empty-scene" hidden={!!frame}>
          <div className="atom-symbol" aria-hidden="true">
            &#9671;
          </div>
          <h2>Make the model move.</h2>
          <p>
            Run a simulation or open recorded results
            <br />
            to inspect the actual particle trajectory.
          </p>
          <button
            id="quick-fluid"
            className="primary"
            onClick={onExample}
            disabled={!ready}
          >
            Load model fluid
          </button>
          <button id="quick-open" onClick={onOpen} disabled={!ready}>
            Open saved result
          </button>
        </div>
        <div className="view-label">
          <i />
          <span id="render-mode">{mode}</span>
        </div>
        <div className="view-bottom">
          <span>Drag to orbit &middot; Scroll to zoom</span>
          <span id="particle-count">
            {frame
              ? `${frame.positions.length.toLocaleString()} particles | ${frame.corners.length ? "recorded cell" : "open boundaries"}`
              : "No frame recorded"}
          </span>
        </div>
        <div className="axis-key">
          <span>X</span>
          <span>Y</span>
          <span>Z</span>
        </div>
      </div>
    </>
  );
}
