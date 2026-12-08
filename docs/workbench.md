# Browser workbench

`matterweave-gui` opens a browser interface backed by a local Python process.
The layout follows a persistent workbench: navigation across the top, run
settings on the left, an orbitable particle view in the center, measurements
below, and a run inspector on the right. It runs the MatterWeave engine and
reads saved measurements and recorded coordinates. The Python package includes
the browser interface. Node is needed only to develop or rebuild the frontend.

![A model-fluid run in the browser workbench](browser-workbench/fluid.png)

[![Browser workflow screen recording](browser-workbench/walkthrough.gif)](browser-workbench/walkthrough.mp4)

The walkthrough records a 1,500-step fluid run and browser
controls. [Capture provenance](../validation/browser-documentation/README.md)
identifies its sources and media checks.

## Launch and close

Run `make launch` from the GUI checkout to install both Python packages and
open the prebuilt interface. A missing sibling engine checkout is fetched
from the official repository. Later, `make up` opens the installed application.
This launch path needs Python with venv/pip and Git for a missing checkout;
the bundled frontend runs without Node.

From the GUI checkout, `make install`, `make build`, then `make up` provide
the complete source setup and startup flow. `make up` uses the bundled assets
without installing dependencies. See the README for overrides, the two-terminal
hot-reload workflow and access to a remote server through SSH port forwarding.

Use the common parent of the engine and GUI checkouts to browse both their
inputs and recorded scientific results:

```sh
matterweave-gui --workspace /path/to/workspace
```

The terminal prints the exact `http://127.0.0.1:PORT` address. To choose a port
or open the address yourself, use `--port 8765 --no-browser`. The server binds
only to the loopback interface. A tab in your ordinary browser displays the
interface. Close the browser tab normally.
Press Ctrl+C in the launching terminal to close the server and request a
cooperative stop for an active simulation. Closing just the tab leaves the
local process running so that a simulation can continue.

Use **Analysis** for replica and paired
comparisons, thermal diagnostics, scientific results, curvature and exports.

## Simulate

Choose **Builder** to generate a reduced-unit lattice, import a structure,
or edit your own complete JSON run file. Validate its initial-coordinate
preview, save a new input, then choose **Use in simulation**. The
[system-builder guide](system-builder.md) covers parameters, uploads, advanced
editing, units and limits. The browser provides no automatic force-field
assignment or interactive bond drawing.

Guided panels provide atom selection and property assignment, common
pair/bonded models, minimization and staged dynamics. Structure tools delete
atoms, replicate cells/topology and add orthogonal surface vacuum. Scientific
preflight reports geometry, coefficient, unit and numerical-control concerns.
The [three worked examples](builder-examples.md) have recorded videos and
matched source comparisons.

Choose a JSON input inside the workspace, then validate it to inspect particle
count, run length and stages. Alternatively, load the included 64-particle
Lennard-Jones fluid. The example is written to `inputs/model-fluid.json`; an
existing different file is never replaced. It uses reduced input units and
fixed initial conditions, without implying a real-material calibration.

Choose a new output directory, optional step count, worker count and recording
interval. Existing output directories are rejected. The installed public
engine CLI runs in a separate process and retains the input snapshot,
dependency hashes, measurements, recorded coordinates and available array
checkpoints. NumPy remains optional for reference-backend runs and required
for NVT/NPT, checkpoints and multiple workers. No dependency is installed
automatically.

JSON inputs are limited to 2 MiB. Imported coordinates and parameter files
must remain inside the workspace, including files reached through symlinks.
Each run preserves the original JSON as `input.json` and runs a saved
`execution.json` with absolute file references. Checkpoint continuations run
the saved `input.npz` copy. Editing the original input after startup does not
change that run. External parameter files are hashed but are not copied;
retain them when archiving results and keep them unchanged during a run.

Stop requests a completed integration step and the array backend's final
checkpoint. To continue, enable checkpoint mode, select `checkpoint.npz`,
enter the additional step count and choose a different output directory.
Checkpoint progress counts advanced steps while retaining absolute source
step labels. Previous checkpoints are not modified.

Staged runs retain the CLI's complete `trajectory-stages.dump`, including
both records at a stage boundary. The playback `trajectory.dump` keeps the
last recorded state at each step, so a boundary after minimization shows the
new state. Measurements retain all original rows. Live staged playback can
lag by one recording interval while a boundary record is pending. Saved
playback and checkpoint continuation use the same policy; no coordinates
are interpolated or simulated by the adapter. Protocols with changing
timesteps keep step labels instead of inventing a constant physical time.

## Inspect recorded dynamics

The viewport displays actual recorded particle centers, colored by type or
label, with arbitrary display radii. It infers no bonds. Drag to orbit,
scroll to zoom, and use Reset view to restore the camera. WebGL renders the
particle centers when available. An unavailable or lost graphics context
falls back to Canvas while keeping the selected recorded frame. Add
`?renderer=canvas` to the browser address to choose compatibility rendering.
Periodic positions wrap into the recorded orthogonal or restricted triclinic
cell. The interface does not interpolate missing simulation frames.

Live playback indexes only complete frames in appended dump/XYZ files. An
incomplete final frame waits for the remaining bytes; the previous complete
frame stays visible. Malformed complete frames produce an error. Turning
off Live or moving the slider lets you inspect earlier frames. Playback
uses the selected display frame rate, independent of physical time. At most
10,000 particles per frame and 100,000 saved frames are supported.

Opening a saved result indexes its full trajectory in the background, so
navigation and health requests remain available. Saved indexing is strict:
a permanently incomplete frame is reported rather than silently omitted.
Recorded copper `configurations.npz` arrays are also supported with NumPy.
Their recorded `elapsed_ps` values retain the correct time origin even when
absolute step numbers start at a checkpoint. The NPZ viewer accepts at most
512 MiB of uncompressed arrays. Compressed trajectories are supported; repeated seeks in large compressed
files can be slower. Results without coordinates still display measurements.

Live plots keep the latest 1200 observations; saved plots sample the full run
with at most approximately 1200 points. The observation counter records the
complete count. Downloads retain every CSV row. Units come from saved metadata
when present and otherwise remain input units. Physical time is displayed
when a constant timestep or an explicit elapsed-time array is recorded.
Copper source units are read from the recorded protocol after checking the
measurement file against its completion receipt. Protocols and checkpoints with no
recorded constant timestep retain step labels.

Analysis uses completed integration steps, an exclusive end, and optional
complete blocks. The browser reports the mean, sample standard deviation and
available block standard error. Independence between complete blocks remains
an untested assumption. Individual observations are not independent replicas.
Use **Analysis** for parent-level comparisons and scientific exports; see
[the analysis guide](analysis.md).

![Browser workbench showing recorded precision-study copper at 1200 ps elapsed](browser-workbench/copper.png)

This screenshot uses the completed 864-atom, 600-K source precision branch,
at recorded frame 240 and 1200 ps elapsed. The interface does not infer
sampling convergence from the animation.

## Studies

The Studies page reads registered protocols and available published analysis
files from a MatterWeave checkout inside the workspace. It distinguishes
completed local cases from published evidence. A running registered campaign
does not acquire a successful result merely because its case count increases.
The recorded-comparison table retains full reported bounds and classifies
intervals against the original +/-0.2 GPa margin: within margin, resolved
difference, or inconclusive. Containment of zero alone does not establish
agreement. The precision campaign's independent parent counts remain
separate from the earlier follow-up's reused parents.

## Local boundaries and checks

File selection and downloads stay inside the chosen workspace after resolving
symlinks. Requests validate the loopback Host and Origin. API requests require
a per-server token; mutations require a JSON POST. No external page can submit
an unauthenticated run request. This is a local user interface, not a shared
network service or an isolated execution environment for untrusted run files.

The packaged frontend uses a same-origin Python API. For Next.js development,
`make api-dev` explicitly accepts the chosen loopback frontend origin, and
`make dev` proxies API requests to it. Other origins remain rejected. Inline
Next.js bootstrap scripts are authorized by their exact SHA-256 content;
the production policy does not permit arbitrary inline JavaScript.

The Studies page accepts both original JSON and byte-preserving gzip report
bundles, including the complete precision outcomes. It retains the original
intervals and classifications rather than deriving success from case counts.

Run the Python suite locally with the arrays extra installed:

```sh
python -m unittest discover -s tests -v
```

`make check` also runs the strict TypeScript check and frontend regressions.
`make build` verifies the pinned dependency notices and writes an asset/source
hash manifest with the bundled frontend. The source archive retains the
original third-party notices; these components keep their upstream licenses.

Tests cover the loopback server, engine runs, cooperative
stop, checkpoint continuation with input preservation, saved indexing,
statistical windows, incomplete-frame recovery, path confinement and request
boundaries. Chromium checks cover recorded WebGL playback,
seeking, analysis, navigation, dialogs and wide/narrow layouts. Scientific
API tests run without a graphical display.

With Playwright installed in a separate development environment, the optional
browser driver operates an idle workbench in a test workspace:

```sh
PLAYWRIGHT_MODULE=/path/to/playwright/index.mjs \
  node tests/browser_workbench.mjs http://127.0.0.1:PORT
```

It creates an example input and a new `runs/browser-check-*` result directory,
then checks actual dynamics, seeking, analysis, navigation, dialogs and narrow
layout. It deliberately delays a previous status response across a new run to
verify that old results cannot replace the current selection. Screenshots and
a receipt are saved under `build/browser-check`. An optional second argument
selects the retained 2048-atom copper result path inside the workspace for
recorded-coordinate, time, source-unit and published-comparison checks.
An optional third archive argument opens the precision raw example and
checks its 481 recorded frames, 1200-ps middle frame, all 132 diagnostics and
five full interactions from the compressed published report. Screenshots use
the actual browser viewport.
Browser testing is optional development tooling; the installed workbench does
not depend on Node or Playwright.

The browser scientific parity check prepares explicitly synthetic control
reports, then tests replica/paired comparisons, thermal diagnostics, withheld
fractions, all eight curvature conditions, CSV/MP4 exports, downloads and
390-pixel layouts. With Playwright, Chromium and the media extra installed:

```sh
python tests/run_browser_analysis.py
```

Use `PLAYWRIGHT_MODULE` for a separate Playwright installation and
`CHROMIUM_EXECUTABLE` / `CHROMIUM_ARGS_JSON` for an existing Chromium binary.
This is a technical regression check; its fixtures are not scientific results
or evidence from a human usability study.
