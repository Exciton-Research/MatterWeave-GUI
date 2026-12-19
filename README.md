# MatterWeave workbench

Build a crystal, run a fluid simulation or measure how a stretched bond
oscillates. The workbench runs the [MatterWeave Python engine](https://github.com/Exciton-Research/MatterWeave)
on your machine. Your browser shows the particle positions, measurements
and saved results from that workspace.

[Launch](#install-and-launch) · [First run](#build-run-and-inspect) ·
[Example movies](#try-the-worked-examples) ·
[Copper analysis](#compare-copper-simulations) · [Exports](#analyze-and-export-results)

![Particle playback and measurements in the browser workbench](docs/browser-workbench/fluid.png)

The timeline selects step 890 of a 1,500-step fluid run. The marker on the
temperature plot follows the selected frame, so you can relate motion in the
cell to a measurement at the same step. [Watch the walkthrough](docs/browser-workbench/walkthrough.mp4).

## Install and launch

Start with Git, Make and Python 3.10 or newer with venv and pip.
If you already have the GUI checkout, run `make launch` from its root.

```sh
git clone https://github.com/Exciton-Research/MatterWeave-GUI.git matterweave-gui
cd matterweave-gui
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

### Replay the 64-particle fluid

1. In **Library**, load the bundled Lennard-Jones fluid. The workbench saves
   the input as `inputs/model-fluid.json`. This model uses reduced units.
2. In **Simulate**, validate the input. Choose a new output directory,
   set **Steps** to 1500 and **Record every** to 10. Select **Run simulation**.
3. Choose temperature below the viewport. Drag to orbit, scroll to zoom
   and move the timeline to inspect earlier frames. With the initial frame
   and every tenth step recorded, the completed run has 151 frames.
4. In **Runs**, reopen the result to inspect the saved input, measurements
   and trajectory. To continue from an available checkpoint, enter the
   number of additional steps and choose another output directory.

[![Browser walkthrough: run, playback, builder and analysis](docs/browser-workbench/walkthrough.gif)](docs/browser-workbench/walkthrough.mp4)

### Build a system of your own

![Lattice editor with the generated particle positions and input preview](docs/browser-workbench/builder.png)

Open **Builder** and choose a simple cubic, body-centered cubic or
face-centered cubic lattice. The default face-centered cubic draft has
108 particles. Set the lattice constant, mass, temperature and velocity
seed, then choose **Generate lattice draft**. The lattice constant is the
edge length of the unit cell.

| Task | Controls and checks |
| --- | --- |
| Import coordinates | Load XYZ, PDB, GRO or LAMMPS data from the workspace. Choose units and supply the force field. Unit labels leave the numerical values unchanged. |
| Edit a structure | Select atoms, change types or charges, create vacancies, replicate a cell or add vacuum along a surface normal. Check the preview after each edit. |
| Define interactions | Edit Lennard-Jones or embedded-atom parameters, harmonic bonds and angles, or Fourier dihedrals. The JSON editor exposes additional engine settings. |
| Prepare a run | Set up minimization, constant-energy dynamics, a thermostat or pressure control. Combine stages to warm a system before sampling it. |

![Guided editor for a warm-up stage followed by a sampling stage](docs/browser-workbench/guided-stages.png)

Review the preflight warnings for close contacts, missing coefficients and
incompatible cell or pressure settings. Choose **Validate and save new input**
and **Use in simulation**. The [builder guide](docs/system-builder.md)
explains supported imports and the limits of these checks.

JSON inputs can be up to 2 MiB. Each run saves the input and records
dependency hashes. Keep imported coordinates and parameter files inside
the workspace. Archive external parameter files with the run because the
workbench records their hashes without copying the files. See the
[workbench guide](docs/workbench.md) for checkpoint and file handling.

## Try the worked examples

Open **Builder**, expand **Worked examples**, and select a model fluid,
copper crystal or harmonic bonded dimer. Each example includes a recorded
trajectory, a half-timestep control and a matched LAMMPS comparison.

| Model fluid | Copper crystal | Bonded dimer |
| --- | --- | --- |
| [![Recorded fluid](docs/builder-examples/fluid.gif)](docs/builder-examples/fluid.mp4) | [![Recorded copper](docs/builder-examples/copper.gif)](docs/builder-examples/copper.mp4) | [![Recorded dimer](docs/builder-examples/bonded.gif)](docs/builder-examples/bonded.mp4) |

Each example runs for 1,000 steps without a thermostat or barostat (NVE).
The control uses 2,000 half-sized steps from the same initial state.
The numbers below give the largest absolute change in total energy divided
by the magnitude of the initial total energy.

| System | Simulated duration | Original step | Half step |
| --- | ---: | ---: | ---: |
| 64-particle fluid | 2 reduced time units | 2.24e-3 | 6.61e-4 |
| 108-atom copper crystal | 1 ps | 2.83e-6 | 7.28e-7 |
| Harmonic dimer | 5 reduced time units | 2.50e-5 | 6.25e-6 |

**Why does the copper temperature drop?** The crystal starts with a kinetic
temperature of 300 K. As the atoms move away from their lattice sites,
some kinetic energy becomes potential energy. The run has no thermostat
holding it at 300 K.

**How accurate is the bond motion?** The two unit masses start 1.2 units
apart at rest. The exact separation is `r(t) = 1 + 0.2 cos(2t)`.
Halving the timestep reduces the largest recorded separation error from
6.60e-6 to 1.65e-6, a factor of four.

![Energy changes, copper temperature and the dimer trajectory against its exact solution](docs/builder-examples/summary.png)

The [example guide](docs/builder-examples.md) includes the matched LAMMPS
settings and reproduction commands. In the copper run the largest difference
between the programs’ total energies was 4.63e-12 eV per atom at the sampled
steps. This checks the chosen numerical setup over one picosecond.

## Compare copper simulations

Open **Studies** to browse available protocols and results. For the
following example, use a workspace containing both source checkouts.
In **Analysis**, choose **Curvature and cutoff diagnostics** and load
[the copper ensemble report](https://github.com/Exciton-Research/MatterWeave/blob/main/benchmarks/results/copper-ensemble/analysis.json)
from `matterweave/benchmarks/results/copper-ensemble/analysis.json`.

![Copper curvature measurements and reference intervals in the browser](docs/browser-workbench/curvature.png)

This view shows 864 copper atoms at 600 K in cells prepared at 300 K
with the Mishin EAM1 model. Follow the curve across strain increments
to see how the response estimate varies. The plotted points come from MatterWeave
configurations. The horizontal bands show finite-strain LAMMPS estimates.
The uncertainty calculation uses eight independent starting systems.
Repeated measurements from each system share the same history.

| [Compare paired conditions](docs/analysis.md#replica-and-paired-comparisons) | [Inspect thermal sampling](docs/analysis.md#thermal-sampling-and-recorded-movies) |
| --- | --- |
| ![Copper pressure differences for eight matched starting systems](docs/browser-workbench/paired-conditions.png) | ![Temperature and momentum checks for a copper trajectory](docs/browser-workbench/sampling.png) |
| Compare pressure at 600 K and 300 K using the same starting volumes. Each point represents one matched pair. | Select a time window to check the temperature definition, thermal degrees of freedom and center-of-mass motion. |

## Explore 48 recorded fluid runs

The [model-fluid collection](experiments/results/model-fluid-48/README.md)
compares timestep, temperature control, restart behavior and local structure.
The [protocol](experiments/results/model-fluid-48/protocol.json) uses four
replicas per timestep or restart condition and three per temperature or
structure condition. All runs use 108 particles.

![Recorded energy, temperature and structure results from the model-fluid runs](experiments/results/model-fluid-48/experiments.png)

- Doubling the timestep from 0.001 to 0.002 increased the mean RMS energy
  displacement per particle from 6.99e-6 to 2.84e-5 in reduced units.
- All eight restart cases reproduced the uninterrupted arrays and metadata
  byte for byte in the same software environment.
- The mean number of neighbors within one Lennard-Jones length σ
  fell from about 0.678 to 0.082 as the activation parameter increased
  from 0.2 to 1.0.
  Compare [low activation](experiments/results/model-fluid-48/structure-r0-lambda0.2.mp4)
  with [full activation](experiments/results/model-fluid-48/structure-r0-lambda1.0.mp4).

[Per-run measurements](experiments/results/model-fluid-48/summary.json) ·
[Plot data](experiments/results/model-fluid-48/curves.csv) ·
[Recorded checks](experiments/results/model-fluid-48/verification.json)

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

The particle view shows centers colored by type or XYZ label. Display radii
are arbitrary. Bonds, body orientation and reactions are absent from this
view. Playback supports the engine’s unwrapped custom dumps, timestep-tagged
plain XYZ and, with NumPy, recorded copper configuration arrays. The viewer
supports up to 10,000 particles per frame and 100,000 saved frames. See [playback details](docs/workbench.md#inspect-recorded-dynamics).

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
