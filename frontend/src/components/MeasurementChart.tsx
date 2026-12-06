"use client";

import { useEffect, useRef } from "react";
import { Chart, registerables, type Plugin } from "chart.js";
import { fmt } from "../format";
import type { RecordedFrame, RunState } from "../types";

Chart.register(...registerables);

export function MeasurementChart({
  current,
  frame,
  observable,
  visible,
  onStep,
  windowStart = 0,
  windowEnd,
}: {
  current: RunState | null;
  frame: RecordedFrame | null;
  observable: string;
  visible: boolean;
  onStep?: (step: number) => void;
  windowStart?: number;
  windowEnd?: number;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const instance = useRef<Chart<"line"> | null>(null);
  const cursor = useRef<number | null>(null);
  const pick = useRef<(x: number) => void>(() => {});
  const scaleX = useRef<(step: number) => number>((step) => step);
  const bounds = useRef<[number, number | undefined]>([0, undefined]);
  bounds.current = [windowStart, windowEnd];
  const rows = (current?.samples ?? []).filter((row) =>
    Number.isFinite(row[observable]),
  );
  const physical = current?.metadata.dt != null;
  const elapsed = rows[0]?.elapsed_ps != null;
  const x = (step: number, time?: number) =>
    time ?? (physical ? step * current!.metadata.dt! : step);
  scaleX.current = (step) => x(step);
  pick.current = (value) => {
    if (!rows.length || !onStep) return;
    const nearest = rows.reduce((a, b) =>
      Math.abs(x(b.step, b.elapsed_ps) - value) <
      Math.abs(x(a.step, a.elapsed_ps) - value)
        ? b
        : a,
    );
    onStep(
      physical && !elapsed
        ? value / current!.metadata.dt!
        : !elapsed
          ? value
          : nearest.step,
    );
  };
  cursor.current = frame
    ? x(frame.step, elapsed ? frame.elapsed_ps : undefined)
    : null;

  useEffect(() => {
    if (!canvas.current) return;
    // Avoid Chart.js briefly allocating its default 2:1 surface before
    // resizing to this workbench's fixed-height measurement panel.
    const surface = canvas.current.parentElement!.getBoundingClientRect();
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.current.style.width = `${surface.width}px`;
    canvas.current.style.height = `${surface.height}px`;
    canvas.current.width = Math.max(1, Math.round(surface.width * ratio));
    canvas.current.height = Math.max(1, Math.round(surface.height * ratio));
    const marker: Plugin<"line"> = {
      id: "recordedFrame",
      beforeDatasetsDraw(chart) {
        const ctx = chart.ctx,
          axis = chart.scales.x,
          area = chart.chartArea;
        const start = axis.getPixelForValue(scaleX.current(bounds.current[0]));
        const end =
          bounds.current[1] == null
            ? area.right
            : axis.getPixelForValue(scaleX.current(bounds.current[1]));
        ctx.save();
        ctx.fillStyle = "rgba(8, 12, 20, .45)";
        ctx.fillRect(
          area.left,
          area.top,
          Math.max(0, Math.min(area.right, start) - area.left),
          area.height,
        );
        ctx.fillRect(
          Math.max(area.left, end),
          area.top,
          Math.max(0, area.right - Math.max(area.left, end)),
          area.height,
        );
        ctx.restore();
      },
      afterDraw(chart) {
        if (cursor.current === null) return;
        const axis = chart.scales.x,
          px = axis.getPixelForValue(cursor.current);
        if (px < chart.chartArea.left || px > chart.chartArea.right) return;
        const ctx = chart.ctx;
        ctx.save();
        ctx.strokeStyle = "#d0aa75";
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(px, chart.chartArea.top);
        ctx.lineTo(px, chart.chartArea.bottom);
        ctx.stroke();
        ctx.restore();
      },
    };
    const chart = new Chart(canvas.current, {
      type: "line",
      data: {
        datasets: [
          {
            data: [],
            borderColor: "#709fff",
            borderWidth: 1.5,
            pointRadius: 0,
          },
        ],
      },
      options: {
        animation: false,
        responsive: true,
        maintainAspectRatio: false,
        parsing: false,
        plugins: { legend: { display: false }, tooltip: { enabled: true } },
        scales: {
          x: {
            type: "linear",
            ticks: { color: "#91a7c5", maxTicksLimit: 6 },
            grid: { color: "#283448" },
          },
          y: {
            ticks: {
              color: "#91a7c5",
              maxTicksLimit: 4,
              callback: (value) => fmt(Number(value), 4),
            },
            grid: { color: "#283448" },
          },
        },
      },
      plugins: [marker],
    });
    instance.current = chart;
    return () => {
      chart.destroy();
      instance.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = instance.current;
    if (!chart) return;
    chart.data.datasets[0].data = rows.map((row) => ({
      x: x(row.step, row.elapsed_ps),
      y: row[observable],
    }));
    chart.update("none");
    if (visible) chart.resize();
  });

  return (
    <>
      <div className="plot-container">
        <canvas
          id="plot"
          ref={canvas}
          onClick={(event) => {
            const chart = instance.current;
            if (!chart) return;
            const pixel =
              ((event.clientX -
                event.currentTarget.getBoundingClientRect().left) *
                chart.width) /
              event.currentTarget.getBoundingClientRect().width;
            const value = chart.scales.x.getValueForPixel(pixel);
            if (value != null) pick.current(value);
          }}
          aria-label="Recorded measurements over integration steps"
        />
      </div>
      <div className="chart-caption">
        <span id="plot-caption">
          {rows.length
            ? `${current?.metadata.units?.[observable] || "input units"} | ${elapsed ? "elapsed ps" : physical ? `simulation time (${current?.metadata.time_unit || "input units"})` : "integration step"} | display sample; full data retained`
            : "Measurements appear as the engine reports completed steps."}
        </span>
        <span id="plot-range">
          {rows.length ? `${rows.length.toLocaleString()} display points` : ""}
        </span>
      </div>
    </>
  );
}
