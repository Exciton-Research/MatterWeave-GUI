#!/usr/bin/env python3
"""Publish measured curves, scientific figures and movies from completed runs."""

import argparse
import csv
import gzip
import json
from pathlib import Path
import shutil
import tarfile

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from run import PROTOCOL, cases, measurements, sha
from matterweave_gui.media import export_movie, render_frame, selected_indices
from matterweave_gui.trajectory import Trajectory

SELECTED = ("temperature-r0-from3.0-to0.8", "temperature-r0-from0.2-to1.6",
            "structure-r0-lambda0.2", "structure-r0-lambda1.0")


def archive(folder, destination, name):
    def normalize(info):
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        info.mtime = 0
        return info
    with destination.open("xb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as zipped:
        with tarfile.open(fileobj=zipped, mode="w") as tar:
            tar.add(folder, arcname="raw/"+name, filter=normalize)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    source, out = args.data.resolve(), args.out.resolve()
    summary = json.loads((source/"summary.json").read_text())
    protocol = json.loads(PROTOCOL.read_text())
    if summary["protocol_sha256"] != sha(PROTOCOL):
        raise ValueError("source protocol differs")
    if {r["name"] for r in summary["cases"]} != {c["name"] for c in cases(protocol)}:
        raise ValueError("source does not retain all planned cases")
    out.mkdir(parents=True, exist_ok=False)
    for name in ("environment.json", "protocol.json", "summary.json", "recovery.json"):
        if (source/name).exists():
            shutil.copyfile(source/name, out/name)
    records = summary["cases"]
    curves = {}
    with (out/"curves.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("case", "step", "time", "temperature", "pressure", "total", "potential"))
        for record in records:
            if record["status"] != "completed":
                continue
            folder = source/record["result_directory"]
            for name, digest in record["output_sha256"].items():
                if sha(folder/name) != digest:
                    raise ValueError("source data changed: "+str(folder/name))
            rows = measurements(folder)
            indices = selected_indices(len(rows["step"]), 501)
            curves[record["name"]] = {key: value[indices] for key, value in rows.items()}
            for i in indices:
                writer.writerow((record["name"], int(rows["step"][i]), rows["step"][i]*record["dt"],
                                 *(rows[key][i] for key in ("temperature", "pressure", "total", "potential"))))
    fig, axes = plt.subplots(2, 2, figsize=(11.8, 8.5), layout="constrained")
    ax = axes[0, 0]
    nve_means = {}
    for dt in protocol["nve"]["timesteps"]:
        values = [r["metrics"]["rms_energy_displacement_per_particle"] for r in records
                  if r["family"] == "nve" and r["status"] == "completed" and r["dt"] == dt]
        if values:
            nve_means[dt] = float(np.mean(values))
            ax.scatter([dt]*len(values), values, s=24, color="#117c78", alpha=.65)
    ax.loglog(list(nve_means), list(nve_means.values()), "o-", color="#117c78", label="Mean of four replicas")
    if nve_means:
        dts = np.array(list(nve_means))
        ax.loglog(dts, list(nve_means.values())[0]*(dts/dts[0])**2, "--", color="gray", label="Slope 2 guide")
    ax.set(xlabel="Timestep", ylabel="RMS [E(t)-E(0)] / N", title="A. Equal-duration NVE (4 time units)")
    ax.legend(fontsize=8)
    ax = axes[0, 1]
    temperature_means = {}
    for index, (initial, target) in enumerate((a, b) for a in (.2, 3.) for b in (.8, 1.6)):
        group = [r for r in records if r["family"] == "temperature" and r["status"] == "completed"
                 and r["initial_temperature"] == initial and r["target"] == target]
        if not group:
            continue
        values = [r["metrics"]["mean_temperature"] for r in group]
        temperature_means[f"{initial}->{target}"] = values
        arrays = [curves[r["name"]] for r in group]
        time = arrays[0]["step"]*group[0]["dt"]
        color = plt.get_cmap("tab10")(index)
        ax.plot(time, np.mean([a["temperature"] for a in arrays], axis=0), color=color,
                label=f"{initial} -> {target} (3 replicas)", linewidth=1)
    for target in (.8, 1.6):
        ax.axhline(target, color="gray", linestyle="--", linewidth=.8)
    ax.axvspan(0, 5, color="gray", alpha=.1)
    ax.set(xlabel="Time", ylabel="Temperature", title="B. Langevin heating and cooling")
    ax.legend(fontsize=8)
    ax = axes[1, 0]
    coordination = {}
    for index, activation in enumerate(protocol["structure"]["activations"]):
        group = [r for r in records if r["family"] == "structure" and r["status"] == "completed"
                 and r["activation"] == activation]
        if not group:
            continue
        color = plt.get_cmap("tab10")(index)
        rdf = np.array([r["metrics"]["rdf"] for r in group])
        radii = group[0]["metrics"]["rdf_radius"]
        ax.plot(radii, rdf.mean(axis=0), label=f"lambda={activation}", color=color)
        ax.fill_between(radii, rdf.min(axis=0), rdf.max(axis=0), color=color, alpha=.13)
        values = [r["metrics"]["mean_coordination"] for r in group]
        coordination[activation] = values
        axes[1, 1].scatter([activation]*len(values), values, color=color, s=28)
    ax.axhline(1, color="gray", linestyle="--", linewidth=.8)
    ax.set(xlabel="Pair separation / sigma", ylabel="g(r), finite-N normalization",
           title="C. Soft-core structure (replica range shaded)")
    ax.legend(fontsize=8)
    axes[1, 1].plot(list(coordination), [np.mean(v) for v in coordination.values()], color="#117c78", alpha=.6)
    axes[1, 1].set(xlabel="Activation lambda", ylabel="Mean neighbors within 1 sigma",
                   title="D. Independent-replica coordination")
    for ax in axes.flat:
        ax.grid(alpha=.18)
    fig.savefig(out/"experiments.png", dpi=180)
    fig.savefig(out/"experiments.pdf", metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)
    restart = [r for r in records if r["family"] == "restart" and r["status"] == "completed"]
    exact = sum(r["metrics"]["exact_continuation"] for r in restart)
    lines = ["# Desktop model-fluid experiments", "",
             f"All {summary['count']} planned cases are retained; {summary['failed']} failed final runs.", "",
             "The four-panel figure reports actual measurements. Points in A and D are independent replicas.",
             "The RDF shading is the range across three replicas, not a confidence interval.",
             "Temperature means use steps at or after time 5; NVE runs share a warmed state within each replica.", "",
             "| Timestep | Mean RMS energy displacement / particle |", "| --- | ---: |"]
    lines += [f"| {dt} | {value:.8g} |" for dt, value in nve_means.items()]
    lines += ["", "| Initial -> target T | Individual replica means after discard |", "| --- | --- |"]
    lines += [f"| {name} | "+", ".join(f"{v:.6f}" for v in values)+" |" for name, values in temperature_means.items()]
    lines += ["", f"Exact same-environment continuation: {exact}/{len(restart)} completed restart cases.",
              "Both NVE and Langevin compare every archived array and metadata block byte for byte.", "",
              "| Activation | Individual mean coordination values |", "| --- | --- |"]
    lines += [f"| {activation} | "+", ".join(f"{v:.6f}" for v in values)+" |" for activation, values in coordination.items()]
    lines += ["", "## Files and reproduction", "",
              "`summary.json` retains all case metrics, input hashes and hashes of complete raw outputs.",
              "`curves.csv` samples at most 501 measurement rows per case, retaining both endpoints.",
              "Metrics use complete measurements; RDF/coordination use post-discard saved coordinates.",
              "`environment.json` records the original collector, protocol and engine/desktop source hashes.",
              "The collector/protocol commit predates collection. `report.json` records this report's versions and digests.", "",
              "Four `.tar.gz` archives retain selected complete run directories, including input, full CSV,",
              "coordinates, checkpoint and logs. Extract them here with `tar -xzf CASE.tar.gz`.",
              "Then open this `summary.json` in the browser Analysis page as an Experiment summary and open a selected case.",
              "Other raw outputs remain in the local ignored collection directory; regenerate them with the fixed collector.", "",
              "Each MP4 shows only actual saved frames at 12 display frames/s. Its JSON receipt lists every source step",
              "and hashes the uncompressed trajectory found inside its run archive. Display radii are arbitrary.", "",
              "A scratch-space quota interrupted seven structure runs in the first attempt. `recovery.json` records",
              "the repeated cases and unchanged input hashes. Original partial outputs and the failure log remain",
              "under `infrastructure-failure/` in the local collection. Recovery changed no physical settings or seeds.", "",
              "Run `python experiments/report.py --data COLLECTION --out NEW_DIRECTORY` to reproduce this report.", "",
              "## Interpretation limits", "", protocol["limitations"], "",
              "These are classical simulation experiments, not laboratory measurements. The paper's free-energy",
              "study has its own sampling evidence and independent-analysis limitations."]
    (out/"README.md").write_text("\n".join(lines)+"\n", encoding="ascii")
    for name in SELECTED:
        folder = source/"raw"/name
        archive(folder, out/(name+".tar.gz"), name)
        dt = next(r["dt"] for r in records if r["name"] == name)
        export_movie(folder/"trajectory.dump", out/(name+".mp4"), fps=12, dt=dt, title=name+" | N=108")
        render_frame(Trajectory(folder/"trajectory.dump")[-1], dt=dt, title=name).save(out/(name+".png"))
    import PIL
    import imageio_ffmpeg
    receipt = dict(report_sha256=sha(__file__), protocol_sha256=sha(PROTOCOL),
                   matplotlib=matplotlib.__version__, numpy=np.__version__, pillow=PIL.__version__,
                   ffmpeg=imageio_ffmpeg.get_ffmpeg_version(), selected_cases=list(SELECTED),
                   artifacts={p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()})
    (out/"report.json").write_text(json.dumps(receipt, indent=2)+"\n")


if __name__ == "__main__":
    main()
