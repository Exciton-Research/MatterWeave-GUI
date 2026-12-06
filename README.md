# MatterWeave workbench

A local simulation workspace with a large particle view, persistent navigation,
run controls, recorded measurements, playback and a scientific run inspector.
Run the installed MatterWeave engine, open saved evidence and keep results
connected to their inputs.

![Recorded model-fluid dynamics in the browser workbench](docs/workbench.png)

The default interface uses React, Next.js, TypeScript, Chart.js and Lucide,
the same frontend foundation as RoboGoGoGo Studio. Its prebuilt interface
opens in your browser and is served by Python. Running an installed package
needs no Node, account, external service or GPU. The existing Tk
interface remains available with `matterweave-gui --desktop`, including its
advanced replica, paired-strain, curvature and movie-export tools.

See [the workbench guide](docs/workbench.md) for browser controls, launch/close
instructions, scientific conventions and current coverage.
Use [the system builder](docs/system-builder.md) to generate a lattice, import
your structure, or edit a complete JSON input, then validate, preview and save
it before running. New inputs and uploaded structures preserve existing files.
Guided panels cover atom properties, common pair/bonded models, minimization
and stages. Select/delete atoms, create vacancies, replicate a cell or add
surface vacuum. Preflight flags overlaps, missing coefficients and selected
numerical concerns; explicit unit annotations never convert values.

![Custom-system builder with initial coordinates and run-file editor](docs/system-builder.png)

The [worked examples](docs/builder-examples.md) include real trajectories,
half-timestep controls and matched LAMMPS results:

| Model fluid | Copper crystal | Bonded dimer |
| --- | --- | --- |
| [![Recorded fluid](docs/builder-examples/fluid.gif)](docs/builder-examples/fluid.mp4) | [![Recorded copper](docs/builder-examples/copper.gif)](docs/builder-examples/copper.mp4) | [![Recorded dimer](docs/builder-examples/bonded.gif)](docs/builder-examples/bonded.mp4) |

Click a preview for the recorded MP4. These short demonstrations do not imply
equilibrium sampling or real-material validation.

The [React migration validation](validation/react-workbench/README.md) records
the real simulation, rendering, comparison and installed-package checks.

## Install from the two source checkouts

For one-command installation and launch from this GUI checkout:

```sh
make launch
```

This uses the bundled React interface, installs the engine with its arrays
extra and the GUI into `.venv`, and opens the workbench. It uses the sibling
`../matterweave` checkout or clones the official engine repository there when
missing. Python 3.10+ with venv/pip and Git for cloning are required; Node is
only needed when developing or rebuilding the frontend. Existing checkouts
are used as-is. Use `make up` for later launches without installation.
Choose a different location with `ENGINE=/path/to/matterweave`, or start on a
remote server with `make launch BROWSER=0`.

With Python 3.10+, Node 22.6+ and Make available, the source workflow is:

```sh
make install
make build
make up
```

`make install` creates `.venv`, installs both Python checkouts with the arrays
extra, and installs the pinned frontend build dependencies. `make build`
exports Next.js and bundles its assets with Python. `make up` starts the
workbench at `http://127.0.0.1:8765`; Ctrl+C stops it. No dependency is fetched
by `make up`. Override settings with, for example,
`make up PORT=8766 WORKSPACE=/path/to/workspace BROWSER=0`.
Temporary files use `build/tmp` unless `TMPDIR` is explicitly set.
On Debian/Ubuntu, creating an environment requires the matching `python3-venv`
system package. Node is needed to develop or rebuild the frontend, not to use
the prebuilt GUI or connect to a running server.

To install only the prebuilt Python application without Node, use the commands
below. They also work when preparing an existing Python environment.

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

The optional `--desktop` interface needs Tk, which is included in many Python distributions. On Debian/Ubuntu, install
`python3-tk` for your Python version through the system package manager. On
other systems, use a Python distribution that includes Tk. The GUI explains
how to proceed if Tk is missing. Users of the engine CLI do not need Tk.

No package is installed or downloaded automatically at runtime. The GUI and
its requirements are separate from the engine package. See the engine's
`docs/installation.md` for optional features and offline wheel preparation.
The GUI source archive includes the analysis guide, screenshots, experiment
drivers and tests. Recorded benchmark trajectories remain checkout evidence.

The **Curvature** tab reads complete saved copper ensemble or response analyses,
plots recorded derivative increments and cutoff shell widths with parent-level
intervals, and compares them with finite-strain results. CSV export uses the
standard library. For PNG, PDF and SVG figure export, install the optional extra:

```sh
python -m pip install '.[plots]'
```

The local canvas plot remains available without this extra. See `docs/analysis.md`
for estimator definitions, numerical diagnostics and uncertainty qualifications.

## Browser workbench

```sh
matterweave-gui --workspace /path/to/common/checkout/parent
```

Use **Library** to load a real 64-particle model-fluid example or choose an
engine input. **Simulate** keeps the particle view, playback, measurements and
inspector together. **Runs** opens saved results; **Studies** shows registered
science and recorded interval decisions. Close the browser tab normally and
press Ctrl+C in the launching terminal to close the server.

For a server on another machine, start `make up BROWSER=0` there and forward
its port from your own computer:

```sh
ssh -N -L 8765:127.0.0.1:8765 user@server
```

Open `http://127.0.0.1:8765` in your browser. Keep the same local and remote
port; files and simulation processes live on the server. The SSH connection
provides remote access to this single-workspace application. A shared public
service with user accounts and isolated workspaces is a separate deployment.

## Frontend development

After `make install`, use two terminals:

```sh
make api-dev
make dev
```

Open `http://127.0.0.1:3000` for Next.js hot reload. The development server
proxies the existing Python API. The extra development origin is enabled
explicitly by `make api-dev`; normal startup accepts its own origin only.
Run `make check` for TypeScript, frontend regressions and Python tests.
After editing frontend sources, use `make build` before distributing the
Python package. The wheel and source archive include the built assets;
the source archive also includes the TypeScript sources and npm lockfile.

## Tk analysis interface

Launch `matterweave-gui --desktop` for these existing detailed analysis tools:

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
Click a plot or scrub the trajectory to synchronize its cursor with the
nearest saved frame and recorded scalar measurements. Values come from the
complete CSV through a sparse file index, rather than from the plotted sample.
The caption states the observed step when it differs from the selected frame.
Compressed CSV and native dump/XYZ files can be opened directly. Decompress
a working copy when seeking repeatedly through a large compressed trajectory.
The analysis selector also exposes material quantities such as lattice,
volume and stress components. Saved-run metadata supplies units and physical
time axes; analysis intervals retain integration-step bounds. See
`docs/analysis.md` for replica and paired-strain conventions.

![Four recorded copper replicas with physical units and selected analysis bounds](docs/copper-analysis.png)
The **Particle trajectory** tab plays the actual saved frames, lets you scrub
through steps and rotate the view by dragging. New runs record coordinates
every 20 completed steps, including the initial and final frames. Playback
opens after the run finishes, including a cooperative stop.

For optional MP4 export, install `pip install '.[media]'`. **Export trajectory MP4** runs
in a separate thread and writes a receipt beside the video with the trajectory
hash, selected indices, source steps, camera and display frame rate. It samples
at most 600 recorded frames and adds no interpolated dynamics. Videos use a
constant display frame rate; recorded step gaps can differ. A time label is
shown only when the run record supplies a constant timestep. Staged protocols
and restarts display step numbers without assuming a time origin.

The **Experiments** tab opens the `summary.json` produced by
`experiments/run.py`, including failed runs and continuation differences.
Select a case to open its recorded output, when that directory is present.
Use Shift/Ctrl selection to compare 2-8 runs. The comparison plots actual
replica curves and reports separate run means. An approximate Student interval
is shown only for distinct replica identifiers, matching conditions, matching
analysis intervals and an identified study protocol. Mixed conditions remain
plottable without an aggregated replica interval.
The collector uses the same process runner as the desktop. See
`experiments/protocol.json` for its 48-case fixed model-fluid design. With
NumPy installed, run it from this checkout using a new output directory:

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python experiments/run.py --out /tmp/mw-experiments --workers 4
```

The completed collection is in `experiments/results/model-fluid-48/`: all 48
case summaries, sampled measurement curves, a scientific figure in PNG/PDF,
four MP4 videos with source-frame receipts, and four compressed complete runs.
The NVE energy-displacement measurements follow approximately timestep squared;
all eight tested NVE/Langevin continuations preserve every checkpoint block.
Temperature means and replica variation remain explicit, including the cold
starts toward T=1.6 whose group mean is about 1.628 over this finite run.
Coordination within one sigma decreases from about 0.678 to 0.082 as activation
increases from 0.2 to 1.0. These observations apply to the recorded model,
settings and durations.

Install `experiments/requirements.txt` in the development environment to
generate plots and videos. Rebuild and independently verify the published
artifacts using fresh output paths:

```sh
python experiments/report.py --data /tmp/mw-experiments --out build/report
python experiments/verify.py experiments/results/model-fluid-48
```

The verifier checks artifact hashes, decodes every video to count its frames,
and compares archived final coordinates with checkpoints. The result README
explains extraction of the four selected runs for desktop playback. All other
complete raw runs and the quota-interrupted first attempt remain in the ignored
local `build/local-experiments/mw-gui-model-fluid-48/` directory. Seven cases
were repeated with identical inputs after moving away from quota-limited
scratch storage; `recovery.json` preserves the case list and hashes.

![Playback of a recorded model-fluid run](docs/playback.png)

## Scope and limitations

This desktop operates the installed engine's supported models; it does not
assign force fields, infer chemical bonds or interpret LAMMPS input scripts.
Coordinates, model coefficients and consistent units come from the input.
Temperature uses the engine's active degrees of freedom.

The Sampling diagnostics tab shows recorded thermal degrees, momentum policy,
internal and full-3N temperatures, COM kinetic fraction and a canonical variance
diagnostic. Its plots use the selected interval and physical time; missing data
stays unrecorded. These diagnostics do not certify equilibration.

The Measurements tab can exclude initial steps and use an exclusive end step.
Block lengths are in completed integration steps. Complete block means and
their standard error are separate from uncertainty across independent replicas.
The interface states the untested independence assumption; it does not infer
equilibration or assign independence to individual frames. See
[saved-run analysis](docs/analysis.md) for interval and sampling conventions.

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
