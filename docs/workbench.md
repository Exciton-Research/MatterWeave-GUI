# Browser workbench

`matterweave-gui` opens a browser interface backed by a local Python process.
The layout follows a persistent workbench: navigation across the top, run
settings on the left, an orbitable particle view in the center, measurements
below, and a run inspector on the right. RoboGoGoGo provided the layout
reference; the implementation uses the existing MatterWeave runner and data
readers. It adds no Node, React, account, remote service or runtime download.

![A real local model-fluid run in the browser workbench](workbench.png)

## Launch and close

Use the common parent of the engine and GUI checkouts to browse both their
inputs and recorded scientific results:

```sh
matterweave-gui --workspace /path/to/workspace
```

The terminal prints the exact `http://127.0.0.1:PORT` address. To choose a port
or open the address yourself, use `--port 8765 --no-browser`. The server binds
only to the loopback interface. A tab in your ordinary browser displays the
interface; no in-chat preview is required. Close the browser tab normally.
Press Ctrl+C in the launching terminal to close the server and request a
cooperative stop for an active simulation. Closing just the tab leaves the
local process running so that a simulation can continue.

Use `matterweave-gui --desktop` for the Tk interface. Its detailed replica,
paired-strain, curvature, scientific export and MP4 tools remain available.
Those advanced tools have not all moved into the browser interface.

## Simulate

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

Stop requests a completed integration step and the array backend's final
checkpoint. To continue, enable checkpoint mode, select `checkpoint.npz`,
enter the additional step count and choose a different output directory.
Checkpoint progress counts advanced steps while retaining absolute source
step labels. Previous checkpoints are not modified.

## Inspect recorded dynamics

The viewport displays actual recorded particle centers, colored by type or
label, with arbitrary display radii. It infers no bonds. Drag to orbit,
scroll to zoom, and use Reset view to restore the camera. WebGL renders the
particle centers; Canvas provides a fallback when WebGL is unavailable.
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
Use the Tk tools for the additional parent-level analyses and exports.

![Recorded 2048-atom warm copper state at 640 ps elapsed](workbench-copper.png)

## Studies

The Studies page reads registered protocols and available published analysis
files from a MatterWeave checkout inside the workspace. It distinguishes
completed local cases from published evidence. A running registered campaign
does not acquire a successful result merely because its case count increases.
The recorded-comparison table retains full reported bounds and classifies
intervals against the original +/-0.2 GPa margin: within margin, resolved
difference, or inconclusive. Containment of zero alone does not establish
agreement. The precision campaign's new independent parent counts remain
separate from the earlier follow-up's reused parents.

## Local boundaries and checks

File selection and downloads stay inside the chosen workspace after resolving
symlinks. Requests validate the loopback Host and Origin. API requests require
a per-server token; mutations require a JSON POST. No external page can submit
an unauthenticated run request. This is a local user interface, not a shared
network service or an isolated execution environment for untrusted run files.

Run the Python suite locally with the arrays extra installed:

```sh
python -m unittest discover -s tests -v
```

The new tests exercise an actual loopback server, real engine runs, cooperative
stop, checkpoint continuation with input preservation, saved indexing,
statistical windows, incomplete-frame recovery, path confinement and request
boundaries. A real Chromium flow additionally checks recorded WebGL playback,
seeking, analysis, navigation, dialogs and desktop/narrow layouts. Tk tests
require a desktop display or Xvfb. The historical trajectory and media
renderers remain byte-for-byte unchanged.

With Playwright installed in a separate development environment, the optional
browser driver operates a real, idle workbench in a test workspace:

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
Browser testing is optional development tooling; the installed workbench does
not depend on Node or Playwright.
