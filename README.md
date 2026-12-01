# MatterWeave desktop workspace

Open a JSON run file, inspect its stages, run it locally, and watch temperature,
pressure, total energy and potential energy. Each run gets a new directory with
CSV measurements, particle trajectories and a diagnostic log. NumPy runs also save periodic and final
checkpoints. Open a checkpoint to continue it. Stopping waits for a completed
step and saves the final NumPy checkpoint.

The GUI uses Python's Tk interface and canvas plots. It does not require a web
server, an account, a plotting library, MPI, LAMMPS or a GPU. Simulations run in a
separate process to keep the window responsive. The plot stores only the most
recent 1,200 measurements; `energies.csv` retains every reported row.

## Install from the two source checkouts

Use Python 3.10 or newer and MatterWeave 0.2.0 or newer in a virtual environment. With `matterweave` and
`matterweave-gui` checked out beside each other:

```sh
python -m pip install ../matterweave .
matterweave-gui
```

The core/reference engine works without NumPy. For checkpoints, NVT/NPT,
protocols and the faster array backend, opt in:

```sh
python -m pip install '../matterweave[arrays]' .
```

Tk is included in many Python distributions. On Debian/Ubuntu, install
`python3-tk` for your Python version through the system package manager. On
other systems, use a Python distribution that includes Tk. The GUI explains
how to proceed if Tk is missing. Users of the engine CLI do not need Tk.

No package is installed or downloaded automatically at runtime. The GUI and
its requirements are separate from the engine package. See the engine's
`docs/installation.md` for optional features and offline wheel preparation.

## Use

1. Open a JSON file, such as the engine's `examples/liquid-protocol.json`.
2. Validate the input. Leave steps blank to complete the configured run, or
   enter a smaller number to stop partway through a protocol.
3. Choose an output parent folder and run. A timestamped subdirectory keeps
   previous results intact.
4. Use **Stop after current step** to stop cooperatively. With NumPy, open the
   resulting `checkpoint.npz` in Checkpoint mode to continue. Protocol restarts
   default to their remaining number of steps; ordinary restarts default to 100.

Use **Open saved result** to reopen a run directory. Saved plots sample the
whole run, including its first and last measurement, with at most 1,200 points.
The **Particle trajectory** tab plays the actual saved frames, lets you scrub
through steps and rotate the view by dragging. New runs record coordinates
every 20 completed steps, including the initial and final frames. Playback
opens after the run finishes, including a cooperative stop.

For optional MP4 export, install `pip install '.[media]'`. **Export MP4** runs
in a separate thread and writes a receipt beside the video with the trajectory
hash, selected indices, source steps, camera and display frame rate. It samples
at most 600 recorded frames and adds no interpolated dynamics. Videos use a
constant display frame rate; recorded step gaps can differ. A time label is
shown only when the run record supplies a constant timestep. Staged protocols
and restarts display step numbers without assuming a time origin.

The **Experiments** tab opens the `summary.json` produced by
`experiments/run.py`, including failed runs and continuation differences.
Select a case to open its recorded output, when that directory is present.
The collector uses the same process runner as the desktop. See
`experiments/protocol.json` for its 48-case fixed model-fluid design. With
NumPy installed, run it from this checkout using a new output directory:

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python experiments/run.py --out /tmp/mw-experiments --workers 4
```

## Scope and limitations

This desktop operates the installed engine's supported models; it does not
assign force fields, infer chemical bonds or interpret LAMMPS input scripts.
Coordinates, model coefficients and consistent units come from the input.
Temperature uses the engine's active degrees of freedom.

Playback shows centers colored by type or XYZ label, with arbitrary display
radii. It does not depict molecular bonds, sphere sizes, rigid-body orientation
or chemical reactions. Periodic axes wrap into the recorded cell, including
restricted triclinic cells; open systems fit their current coordinate bounds.
Only the engine's unwrapped custom dumps and timestep-tagged plain XYZ are
accepted. The view supports at most 10,000 particles per frame and 100,000
saved frames; larger files are rejected with a message. Indexing a large saved
trajectory reads the whole file and can briefly block the window. It retains
offsets rather than every particle array. Incomplete final frames are rejected.

Each run saves an input snapshot, source/dependency hashes, CLI command,
recording interval and completion status in addition to its measurements.
External parameter files are identified by hash and path; they are not copied.
Keep them with the original input when archiving a reproducible calculation.
Model-fluid experiments assess the recorded numerical and sampling behavior;
they do not establish equilibration, bulk properties or real-material accuracy.

Open boundaries use the reference backend. Pressure needs a periodic box.
The source file defines all interactions and numerical parameters; the GUI
uses the engine's existing validation and does not evaluate arbitrary code.

## Development checks

```sh
python -m unittest discover -s tests -v
```

The session tests require only the core engine. Array tests require the arrays
extra. A display smoke test uses Tk and a desktop display; on headless Linux, run it
with `xvfb-run -a python -m unittest discover -s tests -p test_desktop.py -v`.
Xvfb is a testing tool and is not a user dependency.
