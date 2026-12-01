#!/usr/bin/env python3
"""Collect the fixed model-fluid experiments using the actual desktop runner."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
import csv
import hashlib
import json
from math import pi
import os
from pathlib import Path
from queue import Empty
import subprocess
import sys
from time import monotonic

import numpy as np

from matterweave_gui.session import Session
from matterweave_gui.trajectory import Trajectory

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT/"experiments/protocol.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def initial(settings, density, temperature, seed):
    count = settings["particles"]
    length = (count/density)**(1/3)
    basis = np.array(((0., 0., 0.), (0., .5, .5), (.5, 0., .5), (.5, .5, 0.)))
    sites = np.array([np.array((x, y, z))+b for x in range(3) for y in range(3)
                      for z in range(3) for b in basis])*length/3
    if len(sites) != count:
        raise ValueError("fixed protocol requires the 108-site FCC configuration")
    rng = np.random.default_rng(seed)
    velocities = rng.normal(size=(count, 3))
    velocities -= velocities.mean(axis=0)
    velocities *= np.sqrt(3*count*temperature/np.sum(velocities**2))
    return dict(version=1, positions=sites.tolist(), velocities=velocities.tolist(),
                box=[length]*3, potentials={"lennard_jones": settings["ordinary_model"]}, dt=.002)


def execute(source, destination, *, resume=False, steps=None, every=100):
    session = Session()
    session.start(source, destination, resume=resume, steps=steps, record_every=every)
    deadline = monotonic()+3600
    while monotonic() < deadline:
        try:
            kind, value = session.events.get(timeout=.2)
        except Empty:
            continue
        if kind in ("error", "done"):
            session.thread.join()
            if kind == "error":
                raise RuntimeError(value)
            return
    session.stop()
    # Continue draining so a bounded event queue cannot prevent cooperative stop.
    while session.active:
        try:
            session.events.get(timeout=.2)
        except Empty:
            pass
    raise RuntimeError("experiment exceeded its one-hour limit")


def write_input(out, name, data):
    path = out/"inputs"/(name+".json")
    path.write_text(json.dumps(data, separators=(",", ":"))+"\n")
    return path


def measurements(folder):
    with (folder/"energies.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    arrays = {key: np.array([float(row[key]) for row in rows]) for key in rows[0] if key != "stage"}
    if not all(np.all(np.isfinite(value)) for value in arrays.values()):
        raise ValueError("nonfinite experimental measurements")
    return arrays


def warmed(out, settings, index):
    cfg = settings["nve"]
    data = initial(settings, cfg["density"], cfg["temperature"], settings["seeds"][index])
    data.update(steps=round(cfg["warmup_time"]/data["dt"]),
                thermostat=dict(style="langevin", temperature=cfg["temperature"], damp=.5,
                                seed=settings["seeds"][index]+1000))
    folder = out/"raw"/f"warmup-{index}"
    execute(write_input(out, f"warmup-{index}", data), folder)
    from matterweave.checkpoint import restart
    with closing(restart(folder/"checkpoint.npz", steps=0)) as frames:
        frame = next(frames)
        data.update(positions=frame.positions.tolist(), velocities=frame.velocities.tolist())
    data.pop("thermostat")
    data.pop("steps")
    return data


def cases(settings):
    result = []
    for replica in range(4):
        for dt in settings["nve"]["timesteps"]:
            result.append(dict(name=f"nve-r{replica}-dt{dt}", family="nve", replica=replica, dt=dt))
        for ensemble in settings["restart"]["ensembles"]:
            result.append(dict(name=f"restart-{ensemble}-r{replica}", family="restart", replica=replica,
                               ensemble=ensemble, dt=settings["restart"]["dt"]))
    for replica in range(3):
        for initial_t in settings["temperature"]["initial_temperatures"]:
            for target in settings["temperature"]["targets"]:
                result.append(dict(name=f"temperature-r{replica}-from{initial_t}-to{target}",
                                   family="temperature", replica=replica, initial_temperature=initial_t,
                                   target=target, dt=settings["temperature"]["dt"]))
        for activation in settings["structure"]["activations"]:
            result.append(dict(name=f"structure-r{replica}-lambda{activation}", family="structure",
                               replica=replica, activation=activation, dt=settings["structure"]["dt"]))
    return result


def collect_case(out, settings, prepared, case):
    family, replica = case["family"], case["replica"]
    cfg = settings[family]
    seed = settings["seeds"][replica]
    data = dict(prepared[replica]) if family == "nve" else initial(
        settings, cfg["density"], case.get("initial_temperature", cfg.get("temperature", 1.)), seed)
    data["dt"] = case["dt"]
    data["steps"] = cfg["steps"] if family == "restart" else round(cfg["duration"]/data["dt"])
    if family in ("temperature", "structure") or case.get("ensemble") == "langevin":
        data["thermostat"] = dict(style="langevin", temperature=case.get("target", cfg.get("temperature", 1.)),
                                  damp=cfg["damp"], seed=seed+2000)
    if family == "structure":
        data["potentials"] = {"softcore_lj_numpy": dict(epsilon=1., sigma=1., activation=case["activation"],
            softness=cfg["softness"], exponent=cfg["exponent"], cutoff=cfg["cutoff"], cutoff_mode=cfg["cutoff_mode"])}
    source = write_input(out, case["name"], data)
    folder = out/"raw"/case["name"]
    record = dict(case, particles=settings["particles"], input_sha256=sha(source),
                  result_directory=str(folder.relative_to(out)))
    try:
        execute(source, folder, every=settings["record_every"])
        arrays = measurements(folder)
        count = settings["particles"]
        metrics = {}
        if arrays["step"][-1] != data["steps"]:
            raise ValueError("experiment stopped before its planned endpoint")
        if family == "nve":
            error = (arrays["total"]-arrays["total"][0])/count
            metrics = dict(max_energy_displacement_per_particle=float(np.max(np.abs(error))),
                           rms_energy_displacement_per_particle=float(np.sqrt(np.mean(error**2))))
        elif family in ("temperature", "structure"):
            selected = arrays["step"]*data["dt"] >= cfg["discard_time"]
            metrics = dict(mean_temperature=float(np.mean(arrays["temperature"][selected])),
                           mean_pressure=float(np.mean(arrays["pressure"][selected])))
        elif family == "restart":
            first, second = out/"raw"/(case["name"]+"-first"), out/"raw"/(case["name"]+"-resumed")
            execute(source, first, steps=cfg["split"])
            execute(first/"checkpoint.npz", second, resume=True, steps=cfg["steps"]-cfg["split"])
            with np.load(folder/"checkpoint.npz", allow_pickle=False) as full, np.load(second/"checkpoint.npz", allow_pickle=False) as split:
                keys = sorted(set(full.files)|set(split.files))
                differences = [key for key in keys if key not in full.files or key not in split.files
                               or full[key].dtype != split[key].dtype or full[key].shape != split[key].shape
                               or full[key].tobytes() != split[key].tobytes()]
                metrics = dict(exact_continuation=not differences, compared_blocks=len(keys), differing_blocks=differences,
                               max_position_difference=float(np.max(np.abs(full["positions"]-split["positions"]))))
        if family == "structure":
            trajectory = Trajectory(folder/"trajectory.dump")
            hist, coordination, frames = np.zeros(cfg["bins"]), [], 0
            edges = np.linspace(0, cfg["cutoff"], cfg["bins"]+1)
            a, b = np.triu_indices(count, 1)
            for index, step in enumerate(trajectory.steps):
                if step*data["dt"] < cfg["discard_time"]:
                    continue
                frame = trajectory[index]
                positions = np.array(frame.positions)
                delta = positions[a]-positions[b]
                box = np.array(data["box"])
                delta -= box*np.rint(delta/box)
                distances = np.linalg.norm(delta, axis=1)
                hist += np.histogram(distances, bins=edges)[0]
                coordination.append(2*float(np.count_nonzero(distances < cfg["coordination_radius"]))/count)
                frames += 1
            normalization = count*(count-1)/2*(4*pi/3)*(edges[1:]**3-edges[:-1]**3)/np.prod(data["box"])
            metrics.update(mean_coordination=float(np.mean(coordination)), structure_frames=frames,
                           rdf_radius=((edges[1:]+edges[:-1])/2).tolist(), rdf=(hist/frames/normalization).tolist())
        record.update(status="completed", metrics=metrics,
                      output_sha256={name: sha(folder/name) for name in ("energies.csv", "trajectory.dump", "checkpoint.npz")})
    except Exception as exc:
        record.update(status="failed", error=str(exc))
    (out/"analysis"/(case["name"]+".json")).write_text(json.dumps(record, indent=2)+"\n")
    print(case["name"], record["status"], flush=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("workers must be positive")
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    for name in ("inputs", "raw", "analysis"):
        (args.out/name).mkdir()
    settings = json.loads(PROTOCOL.read_text())
    import matterweave
    runtime = Path(matterweave.__file__).parent
    environment = dict(python=sys.version, numpy=np.__version__, protocol_sha256=sha(PROTOCOL),
                       runner_sha256=sha(__file__), workers=args.workers,
                       runtime_sha256={str(p.relative_to(runtime)): sha(p) for p in sorted(runtime.glob("*.py"))},
                       gui_sha256={p.name: sha(p) for p in sorted((ROOT/"matterweave_gui").glob("*.py"))},
                       platform=list(os.uname()) if hasattr(os, "uname") else sys.platform,
                       gui_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                       threads={key: os.environ.get(key) for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")})
    (args.out/"environment.json").write_text(json.dumps(environment, indent=2)+"\n")
    (args.out/"protocol.json").write_text(PROTOCOL.read_text())
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        prepared = list(pool.map(lambda index: warmed(args.out, settings, index), range(4)))
        futures = [pool.submit(collect_case, args.out, settings, prepared, case) for case in cases(settings)]
        records = [future.result() for future in as_completed(futures)]
    records.sort(key=lambda row: row["name"])
    summary = dict(protocol_sha256=sha(PROTOCOL), cases=records, count=len(records),
                   failed=sum(record["status"] == "failed" for record in records), limitations=settings["limitations"])
    (args.out/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    if summary["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
