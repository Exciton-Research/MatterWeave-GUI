"""Run the public CLI in an isolated process and stream bounded plot samples."""

from collections import deque
import csv
from dataclasses import dataclass
import importlib.util
import hashlib
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
from time import monotonic
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Thread
from zipfile import BadZipFile


@dataclass(frozen=True)
class InputInfo:
    particles: int
    steps: int
    periodic: bool
    needs_arrays: bool
    stages: tuple


def inspect_input(path):
    from matterweave.runfile import read_run
    run = read_run(path)
    stages = ()
    steps = run.steps
    if run.protocol:
        from matterweave.protocol import parse_stages
        parsed = parse_stages(run.protocol)
        stages = tuple((name, stage.steps) for name, stage in parsed)
        steps = sum(stage.steps for _, stage in parsed)
    return InputInfo(len(run.state.positions), steps, run.state.cell is not None,
                     bool(run.npt or run.nvt or run.protocol), stages)


def has_arrays():
    return importlib.util.find_spec("numpy") is not None


class Samples:
    """Bounded display history; the complete output remains in the CSV log."""

    def __init__(self, limit=1200):
        self.rows = deque(maxlen=limit)

    def add(self, row):
        numeric = {key: float(value) for key, value in row.items() if key != "stage" and value not in (None, "")}
        if "step" not in numeric or "total" not in numeric:
            raise ValueError("simulation output lacks step or total energy")
        self.rows.append(numeric)


class Session:
    def __init__(self):
        self.events = Queue(maxsize=256)
        self.process = None
        self.thread = None
        self._scratch = None
        self.stop_path = None

    @property
    def active(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, source, output, *, resume=False, steps=None, workers=1, record_every=20,
              unit_convention=None, units_source=None):
        if self.active:
            raise ValueError("a simulation is already running")
        source, output = Path(source).resolve(), Path(output).resolve()
        if not source.is_file():
            raise ValueError("select an existing run file or checkpoint")
        info = None if resume else inspect_input(source)
        arrays = has_arrays()
        staged = bool(info and info.stages)
        if resume and arrays:
            import numpy as np
            try:
                with np.load(source, allow_pickle=False) as archive:
                    metadata = json.loads(archive['metadata'].item())
                    if not isinstance(metadata, dict):
                        raise ValueError('Checkpoint metadata must be an object')
                    staged = bool(metadata.get('protocol'))
            except (OSError, ValueError, KeyError, BadZipFile) as error:
                raise ValueError('Could not read the checkpoint metadata: '+str(error)) from error
        if (resume or info.needs_arrays or workers != 1) and not arrays:
            raise ValueError("this run needs NumPy; install matterweave[arrays] in this Python environment")
        if workers < 1 or type(workers) is not int:
            raise ValueError("workers must be a positive integer")
        if steps is not None and (type(steps) is not int or steps < 0):
            raise ValueError("steps must be a nonnegative integer")
        if resume and steps is None:
            raise ValueError("enter the number of steps to advance on restart")
        if type(record_every) is not int or record_every < 1:
            raise ValueError("trajectory interval must be a positive integer")
        if arrays and info is not None and not info.periodic:
            arrays = False  # Open boundaries use the reference engine.
            if workers != 1:
                raise ValueError("open boundaries require one worker")
        # A new directory prevents overwriting existing logs or checkpoints.
        output.mkdir(parents=True, exist_ok=False)
        snapshot = output/("input.npz" if resume else "input.json")
        import shutil
        shutil.copyfile(source, snapshot)
        dependencies = []
        dt = None
        if not resume:
            from matterweave.runfile import read_run
            run = read_run(source)
            dependencies = list(run.source_paths)
            dt = run.dt if not run.protocol else None
        sources = {}
        if units_source is not None:
            dependencies.append(Path(units_source))
        # Keep hashing compatible with Python 3.10 and close every source handle.
        for path in dict.fromkeys([source]+dependencies):
            digest = hashlib.sha256()
            with Path(path).open("rb") as stream:
                for block in iter(lambda: stream.read(1024*1024), b""):
                    digest.update(block)
            sources[str(path)] = digest.hexdigest()
        trajectory = "trajectory.dump" if resume or info.periodic else "trajectory.xyz"
        self.manifest = dict(version=1, source=str(source), source_sha256=sources,
                             python=sys.version, dt=dt, trajectory=trajectory,
                             record_every=record_every, status="running", resumed=resume)
        if staged:
            self.manifest.update(trajectory_source='trajectory-stages.dump',
                                 stage_boundary_frames='Playback keeps the last recorded state at each step; the source retains every boundary frame.')
        if unit_convention:
            from .units import annotation
            note = annotation(unit_convention)
            if note:
                self.manifest.update(units=note['units'], time_unit=note['time_unit'],
                                     unit_convention=note['convention'], unit_conversion=False)
        (output/"run.json").write_text(json.dumps(self.manifest, indent=2)+"\n", encoding="ascii")
        self._scratch = TemporaryDirectory(prefix="matterweave-gui-")
        self.stop_path = Path(self._scratch.name)/"stop"
        command = [sys.executable, "-u", "-m", "matterweave",
                   "--resume" if resume else "--input", str(source),
                   "--backend", "numpy" if arrays else "python", "--temperature",
                   "--workers", str(workers), "--stop-file", str(self.stop_path)]
        command += ["--dump", str(output/self.manifest.get('trajectory_source', trajectory)), "--dump-every", str(record_every),
                    "--dump-format", "lammps" if trajectory.endswith(".dump") else "xyz"]
        if resume or info.periodic:
            command += ["--pressure"]
        if arrays:
            command += ["--checkpoint", str(output/"checkpoint.npz"), "--checkpoint-every", "100"]
        if steps is not None:
            command += ["--steps", str(steps)]
        self.thread = Thread(target=self._run, args=(command, output), daemon=True)
        self.thread.start()

    def _run(self, command, output):
        started = monotonic()
        code = None
        event = ("error", "Simulation did not finish")
        boundaries = None
        try:
            if self.manifest.get('trajectory_source'):
                from .stage_frames import BoundaryFrames
                boundaries = BoundaryFrames(output/self.manifest['trajectory_source'], output/self.manifest['trajectory'])
            with TemporaryFile(mode="w+t") as errors, (output/"energies.csv").open("w", newline="") as log:
                self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors,
                                                text=True, bufsize=1)
                reader = csv.DictReader(self.process.stdout)
                if reader.fieldnames is not None:
                    writer = csv.DictWriter(log, fieldnames=reader.fieldnames, lineterminator="\n")
                    writer.writeheader()
                    for row in reader:
                        if boundaries:
                            boundaries.poll()
                        writer.writerow(row)
                        log.flush()
                        self.events.put(("frame", row))
                self.process.stdout.close()
                code = self.process.wait()
                if boundaries:
                    boundaries.poll(final=True, strict=code == 0)
                errors.seek(0)
                message = errors.read()
                (output/"run.log").write_text(message, encoding="utf-8")
                (output/"command.json").write_text(json.dumps(command, indent=2)+"\n", encoding="ascii")
                event = ("error" if code else "done", message or str(output))
        except (OSError, ValueError, csv.Error) as exc:
            event = ("error", str(exc))
        finally:
            if boundaries:
                boundaries.close()
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
                self.process.wait()
            self.manifest["stop_requested"] = self.stop_path is not None and self.stop_path.exists()
            if self._scratch is not None:
                self._scratch.cleanup()
            self.manifest.update(status="completed" if code == 0 else "failed", exit_code=code,
                                 elapsed_seconds=monotonic()-started)
            try:
                (output/"run.json").write_text(json.dumps(self.manifest, indent=2)+"\n", encoding="ascii")
            except OSError as exc:
                event = ("error", f"Could not save the run record: {exc}")
            self.events.put(event)

    def stop(self):
        if self.active and self.stop_path is not None:
            self.stop_path.touch()
