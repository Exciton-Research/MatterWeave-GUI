# MatterWeave workbench

A browser workbench for MatterWeave particle simulations. Build or import a
system, configure a run, inspect particle trajectories and measurements, and
analyze saved results. Inputs, results and simulation processes stay in the
workspace served by Python.

![Particle playback and measurements in the browser workbench](docs/browser-workbench/fluid.png)

[Workbench guide](docs/workbench.md) · [System builder](docs/system-builder.md) ·
[Analysis guide](docs/analysis.md) · [Worked examples](docs/builder-examples.md)

## Install and launch

From this GUI checkout, use Python 3.10 or newer with venv/pip and Make:

```sh
make launch
```

This creates `.venv`, installs the GUI and the engine with its arrays extra,
and opens the bundled interface. It uses the sibling `../matterweave` engine
checkout; if missing, it clones the official engine repository there using
Git. Use `make up` for subsequent launches. Node is required only to develop
or rebuild the frontend.

Override the engine path or workspace as needed:

```sh
make launch ENGINE=/path/to/matterweave WORKSPACE=/path/to/workspace
```

To install into an existing Python environment with the engine checked out
beside the GUI:

```sh
python -m pip install '../matterweave[arrays]' .
matterweave-gui --workspace ..
```

Use `../matterweave` without the arrays extra for standard-library reference
runs. NumPy is required for array dynamics, checkpoints, NVT/NPT and staged
protocols. The engine and GUI are separate Python packages.

The terminal prints the loopback address, normally `http://127.0.0.1:8765`.
Close the browser tab normally. Press Ctrl+C in the server terminal to stop
the server and request a cooperative stop for a running calculation.

## Build, run and inspect

- **Builder:** generate a lattice, import coordinates or edit a JSON run file.
  Set particle properties and interactions, validate the preview, and save a
  new input. Coordinate import does not assign a force field.
- **Library:** load a JSON input or the bundled 64-particle model fluid.
- **Simulate:** start or stop a calculation, view particles and measurements,
  select analysis windows, and play recorded trajectory frames.
- **Runs:** open saved inputs, measurements, trajectories and available checkpoints.
- **Analysis:** compare runs, inspect thermal sampling and supported study reports,
  and export measurements, figures or movies.
- **Studies:** browse study protocols and available results in the workspace.

[![Browser walkthrough: run, playback, builder and analysis](docs/browser-workbench/walkthrough.gif)](docs/browser-workbench/walkthrough.mp4)

The [workbench guide](docs/workbench.md) explains recording, continuation,
file handling and playback. The [builder guide](docs/system-builder.md)
describes parameter editing, structure operations, units and preview limits.
JSON run inputs are limited to 2 MiB. Runs use saved input copies; imported
coordinates and parameter files must stay inside the workspace.

## Try the worked examples

Open **Builder**, expand **Worked examples**, and select a model fluid,
copper crystal or harmonic bonded dimer. Each example includes a recorded
trajectory, a half-timestep control and a matched LAMMPS comparison.

| Model fluid | Copper crystal | Bonded dimer |
| --- | --- | --- |
| [![Recorded fluid](docs/builder-examples/fluid.gif)](docs/builder-examples/fluid.mp4) | [![Recorded copper](docs/builder-examples/copper.gif)](docs/builder-examples/copper.mp4) | [![Recorded dimer](docs/builder-examples/bonded.gif)](docs/builder-examples/bonded.mp4) |

The [example guide](docs/builder-examples.md) gives conditions, measurements
and reproduction commands. These short runs illustrate the workflow and
numerical controls; they do not establish equilibrium material properties.

## Analyze and export results

Open **Analysis** and select a saved result or supported report. Analysis
windows use completed integration steps with an exclusive end. Block-mean
errors and uncertainty across independent runs have separate interpretations;
see the [analysis conventions](docs/analysis.md).

CSV export uses the Python standard library. Install optional dependencies
for PNG/PDF/SVG figures and MP4 movies:

```sh
python -m pip install '.[plots,media]'
```

Exports use a new filename inside an existing workspace folder. Movie exports
use recorded trajectory frames and include a source-frame receipt.

The particle view shows centers colored by type or XYZ label with display
radii. It does not infer bonds or depict body orientation or reactions.
Supported trajectories are the engine's unwrapped custom dumps and
timestep-tagged plain XYZ. Limits are 10,000 particles per frame and 100,000
saved frames. See [playback details](docs/workbench.md#inspect-recorded-dynamics).

## Connect to a remote machine

Start `make up BROWSER=0` on the remote machine. Forward its port from your
computer:

```sh
ssh -N -L 8765:127.0.0.1:8765 user@server
```

Open `http://127.0.0.1:8765` locally. Keep the forwarded local and remote ports
equal. Files and simulation processes remain on the remote machine. This is
a single-workspace application; it does not provide shared public accounts
or isolated user workspaces.

## Frontend development and local checks

The frontend uses React, Next.js and TypeScript, with Chart.js plots and
Lucide icons. It exports static assets bundled with the Python package.
Use Node 22.6 or newer to install frontend dependencies and rebuild:

```sh
make install
make build
make up
```

For hot reload, run `make api-dev` and `make dev` in separate terminals, then
open `http://127.0.0.1:3000`. Run `make build` after frontend edits before
distributing the Python package. Third-party notices remain with the assets.

```sh
make check
```

This runs TypeScript checks, frontend regressions and Python tests. The
[workbench guide](docs/workbench.md) documents optional browser checks.
Recorded [browser validation](validation/browser-analysis/README.md) and
[capture provenance](validation/browser-documentation/README.md) identify
the conditions and files used in published examples and screenshots.
