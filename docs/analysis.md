# Browser scientific analysis

Launch with `make up` or `matterweave-gui`, then open **Analysis**. Choose an
analysis type, browse to a workspace-relative report (a result folder for
thermal sampling), and click **Load**. All screenshots below show the current
browser. Their real input files, displayed results and image hashes are
recorded in [the documentation capture record](../validation/browser-documentation/README.md).

[![Browser run, playback, builder and analysis walkthrough](browser-workbench/walkthrough.gif)](browser-workbench/walkthrough.mp4)

The walkthrough is a screen recording of a real model-fluid run and browser
controls. It is separate from the scientific movies of recorded coordinates.

## Curvature, cutoff and finite-strain comparisons

Choose **Curvature and cutoff diagnostics** and open the engine's
`benchmarks/results/copper-ensemble/analysis.json`. Select a recorded condition
and diagnostic plot. Both `.json` and `.json.gz` reports are supported.

![Recorded Mishin B curvature in the browser](browser-workbench/curvature.png)

This view selects Mishin EAM1, 864 atoms, 600 K, and cells prepared at 300 K
(corner B). The common analysis window is [64,160) ps. A/B share cold parents;
C/D share warm parents. Eight independent parents supply each condition;
48 curvature configurations and 480 virial observations per parent are not
additional independent replicas.

Shear, Green shear and affine-term modes use dimensionless strain increments
on logarithmic axes. Energy and potential-virial differences remain separate
curves. Shell-width modes use angstroms on their own axis, showing analytic
regular curvature plus the cutoff boundary, or the boundary contribution
alone. Points retain the recorded intervals; dashed lines and shaded reference
bands are fixed-definition estimates, not extra parameter observations.
Exact values remain available in the scrollable table.

All curvature curves use MatterWeave configurations. LAMMPS supplies finite-strain
MD reference bands, not a source fluctuation-trajectory estimate. Green shear
includes the recorded normal-pressure correction and compares with second
Piola response. Cauchy and second Piola values differ at loaded cross-volume
states.

All six numerical checks retain paired parent-level intervals and declared
margins. A **Yes** decision requires the whole interval inside its margin.
An interval containing zero, an apparent plateau or agreement with a strain
calculation does not establish equilibration or a zero-increment limit.
Pointwise Student interval coverage remains uncalibrated.

The earlier `benchmarks/results/copper-response/analysis.json` is also supported
when its original `protocol.json` is beside it:

![Earlier single-increment copper response in the browser](browser-workbench/earlier-curvature.png)

This earlier Mishin response has only one recorded curvature increment; it
cannot demonstrate convergence. Its curvature window is [64,160) ps. A cold
shear reference from [32,96) ps is explicitly labeled; C11/C12 results are not
relabeled C44, and no missing Green-shear reference is invented.

**Export** accepts a new `.csv`, `.png`, `.pdf` or `.svg` path in an existing
workspace folder. CSV retains all means, interval bounds, parameter units,
reference bands and numerical checks. Source and definition SHA256 identify
the original analysis and either its adjacent protocol bytes or its canonical
embedded protocol. Reference bands have no fictitious parameter value.
Figures retain source provenance and need the optional `plots` extra. Keep
the server running until export status is completed, then download the result.
Exports do not fit curves, extrapolate, hide failed checks or add parents.

## Filtering experiments and reading four-state results

Choose **Experiment summary** and load `benchmarks/results/copper-path/summary.json`.
Filters include family, model, particles, target, ensemble and declared condition.
Targets retain recorded units; copper temperatures are in kelvin. Reset a
filter to **All** to restore its cases. Missing fields are **Not recorded**.
Changing a filter clears selected runs; failures remain visible. **Case details**
shows full recorded metadata and **Open run** opens its saved playback.

![Current browser filters showing 56 Mishin 600-K, 864-atom records](browser-workbench/filters.png)

The complete summary has 544 cases. The illustrated filters retain 56 Mishin
600-K, 864-atom cases, including eight NPT preparations and 48 NVT branches.
Filtering neither deletes records nor changes their analysis windows.

For state and contrast estimates, choose **Four-state scientific results**.
Supported reports include `benchmarks/results/copper-path/analysis.json`,
`benchmarks/results/copper-response/stress-conventions.json` and the complete
`benchmarks/results/copper-ensemble/analysis.json`. The selector identifies
model, atom count, engine, response component and stress convention.

![Recorded Mishin second Piola states and contrasts in the browser](browser-workbench/states.png)

The table retains four states, both paths, total and interaction, and volume
fractions with recorded parent-level intervals. Fractions are not clipped to
[0,1]; a total interval containing zero withholds its fraction. The interface
reads saved scientific estimates rather than computing stiffness from a single
pressure trace. Eight parents supply each temperature group; A/B share cold
parents, C/D share warm parents. Recorded rows do not add independent replicas.

The original path report contains C11, C12, C44 and B. The transformed report
contains C44 for Cauchy and second Piola stress. These are distinct stress
measures at the same loaded states, not an unloading procedure.

## Analysis windows, saved observations and time blocks

In **Simulate**, choose any recorded numeric observable, including lattice,
volume or pressure-tensor components. **Start step** includes observations at
that step; **End step** is exclusive. Leaving the end blank includes the final
observation. Whole-run defaults are descriptive, not an equilibration decision.
Experiment comparisons use each case's declared window when present, otherwise
the Analysis page's window. Inspect **Case details** for the declared bounds.

Means weight recorded observations equally; irregular cadence does not create
a physical-time-weighted mean. Block lengths use completed integration steps.
Blocks start at the selected start; incomplete final blocks are excluded from
block uncertainty while their observations still contribute to the mean.
At most 10,000 blocks can be requested.

Block standard error is the sample standard deviation of complete block means
divided by the square root of their count. It requires regular observations,
at least two complete blocks and a declared positive constant timestep.
Static series retain means while block uncertainty is withheld. Independence
between blocks remains untested; inspect slow modes and vary block duration.
Frames and blocks do not replace independent physical parents.

Plots display at most 1,200 sampled rows. Saved cursor values use the full CSV
through a sparse index, with one file position per 256 records. Clicking the
measurement plot selects a recorded frame; scrubbing playback moves its cursor.
The scalar readout states the observed step. Nearest observations use the earlier
step for ties; repeated CSV steps use the last observation there. Values are not
interpolated. CSV stage names and multiline fields remain supported.

Positive constant `dt` and a recorded time unit supply physical-time axes;
explicit elapsed-time records retain their declared origin. Analysis bounds
still use integration steps. Metadata labels values without converting them.
Shaded regions outside the Simulate window show excluded observations, not a
certified equilibration decision. Large saved files require indexing; compressed
CSV/dump/XYZ can be opened directly, with slower gzip seeking for long files.

## Replica and paired comparisons

Select 2-8 completed cases with checkboxes, enter an **Observable**, and choose
**Overlay / replica interval**. Curves span the recorded run; separate means use
the declared or selected analysis windows. A replica interval requires an
identified protocol, matching conditions, bounds, regular cadence, observation
count and units, plus distinct replica identifiers. Material scans and mixed
conditions keep individual curves and means without a replica interval.

An approximate pointwise Student interval combines independent run means.
Coverage and the independence of the named replicas remain assumptions of the
recorded design. Correlated frames and time blocks are not additional replicas.
Condition identifiers, deformation mode and strain amount prevent opposite
strains from being pooled as independent copies of the same condition.

For two conditions sharing independent parents, select 4-16 runs and choose
**Paired B - A interval**. The tool matches explicit `root_name` or
`baseline_case` identities. Each condition must contain the same 2-8 distinct
parents. Model, particle count, ensemble, thermal degrees, units, physical
window and cadence must match. Different integration timesteps are supported
when physical windows agree. Missing or repeated parents withhold the interval.

![Eight paired copper pressure controls in the current browser](browser-workbench/paired-conditions.png)

This example compares 600 K minus 300 K at eight cold-parent reference volumes
over [16,48) ps. The plot shows one run-mean difference per parent, with an
explicit direction. It does not compute stiffness from opposite strains.

![Eight paired copper parents at two integration timesteps in the browser](browser-workbench/paired-timesteps.png)

The timestep example selects the eight `long2` and eight `fine1` 256-atom,
300-K positive-shear cases from the full summary, with Observable `pxy`.
Their timesteps are 2 fs and 1 fs, and both observation windows are [32,96) ps
with 0.05 ps cadence and 1280 observations per run. These sixteen branches
share eight parents. The fine1-minus-long2 mean is
0.000367696 [-0.00351384, 0.00424923] GPa. The capture checks this value against
the original recorded example. Mean-pressure agreement does not establish a
zero-timestep limit or the convergence of the full stiffness estimator.

## Thermal sampling and recorded movies

Choose **Thermal sampling**, load a result folder, enter start/end steps and
click **Apply sampling window**. The view reports declared thermal degrees,
momentum policy, means of reported/internal/full-3N temperatures, COM kinetic
fraction and maximum absolute recorded momentum. Choose an Observable to plot.
Missing quantities stay unrecorded; degrees are never guessed from atom count.

![Real copper thermal diagnostics in the current browser](browser-workbench/sampling.png)

This 864-atom, 300-K copper NPT record uses [16,64) ps and 2589 declared thermal
degrees. Tiny COM kinetic fractions reflect numerical roundoff under the
zero-momentum constraint. When internal temperature, target and degrees `g`
are recorded, the variance ratio uses the canonical expectation `2*Ttarget^2/g`.
A ratio near one does not certify equilibration or supply a confidence interval.

For MP4 export, enter a **Movie source result folder** and a new `.mp4` output
path. Install the optional `media` extra. Export uses recorded coordinates and
writes a receipt with the trajectory hash, selected indices, source steps,
display frame rate and camera. Frames are visited in recorded order through
one reader, including gzip input. The constant display rate does not assert
constant physical time between frames; coordinates are not interpolated.

### Optional WebGL publication movies

The developer tool `experiments/render_webgl_movies.py` renders saved NPZ
coordinates or LAMMPS dumps with the same shaded WebGL particle scene used
by the browser. It needs the frontend development dependencies,
Playwright/Chromium and FFmpeg. This tool is separate from the workspace's
ordinary MP4 export.

```bash
python experiments/render_webgl_movies.py --workspace /path/to/workspace \
  --plan /path/to/plan.json --out /path/to/workspace/new-movies
```

Each plan entry supplies a distinct `name`, workspace-relative `source`,
`source_sha256`, ordered source `steps`, corresponding `elapsed_ps` numbers,
`fps`, `particles`, `title`, `details` and `cohort`. Set `time_unit` to `ps`
for physical picoseconds, or `tau` for reduced molecular-dynamics time.
The default is `ps`. The array and plan field named `elapsed_ps` is retained
for compatibility; when `time_unit` is `tau`, its numbers are reduced time.
The chosen unit is shown in the movie and checked in the browser capture.
Use that explicit unit when sharing a reduced-unit simulation.

The output retains the source hashes, exact source steps/times, camera,
browser-rendered keyframes and MP4 receipt. Particle radii are arbitrary,
particle centers are wrapped in the recorded cell, and no intermediate
configurations are invented.
