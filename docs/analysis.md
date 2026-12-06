# Browser scientific analysis

All interactive workflows use the browser workbench. Launch with `make up`
or `matterweave-gui`, then open **Analysis**. Select Experiment summary,
Thermal sampling, Four-state scientific results, or Curvature and cutoff
diagnostics. Enter a workspace-relative report path (a result folder for
sampling) and click **Load**. Select runs with checkboxes and choose the
comparison button. **Export** accepts a new workspace path and reports
completion without blocking the simulation view. Download exports and MP4
source-frame receipts on the same page.

The sections below describe the numerical conventions and recorded evidence.
Earlier screenshots show the interface used to produce that evidence; current
controls are on the browser Analysis page.

## Curvature, cutoff and finite-strain comparisons

![Browser curvature view of the recorded Mishin B copper confirmation](browser-analysis.png)

This browser view reads the existing 864-atom Mishin B confirmation at 600 K
with the 300-K reference volume. It adds no simulations or new independent
parents. The source hash and numerical definitions remain those of the report.

In the browser **Analysis** page, choose **Curvature and cutoff diagnostics**,
enter the report path relative to the workspace and click **Load**. Open the engine's
`benchmarks/results/copper-ensemble/analysis.json` after the complete confirmation
has been published. Each of the eight conditions identifies the potential,
864 atoms, actual temperature and reference-volume preparation temperature.
The common analysis window is [64,160) ps. A/B share cold parents; C/D share warm
parents. These are eight independent parents per condition, not 48 independent
configurations per parent or 480 independent virial samples.

Choose shear, Green shear or the affine term against the dimensionless strain
increment. Energy and potential-virial differences are separate curves. The
shell-width modes use angstroms on their own logarithmic axis: analytic regular
curvature plus the cutoff boundary contribution, or the boundary contribution
alone. The parameter units are never combined. The chart legend identifies curves and reference bands, with exact values
in the scrollable table. Points and solid lines are recorded
increment estimates; dashed lines and shaded bands are independent estimates
at a fixed definition, not additional parameter observations.

All curvature curves use MatterWeave configurations. LAMMPS supplies finite-strain
MD reference bands. The systematic source energy/virial controls do not create a
source fluctuation-trajectory estimate. The Green-shear mode uses the recorded
normal-pressure correction and compares with second Piola response. Cauchy and
second Piola values are distinct at loaded cross-volume states.

The six numerical checks below the estimates retain their paired parent-level
intervals. **Within margin** means the whole interval lies inside the declared
numerical margin. **Not established** is an interpretable scientific result;
the interface retains every point. Pointwise Student intervals have uncalibrated
coverage. A plateau, an interval containing zero, or agreement with a finite
strain calculation does not certify equilibration or a zero-increment limit.

The earlier `benchmarks/results/copper-response/analysis.json` is also supported
when its original `protocol.json` is beside it. It has only one recorded
trajectory-curvature increment and cannot demonstrate convergence. Its cold
shear reference comes from an earlier, explicitly labeled [32,96) ps window;
the later uniaxial C11/C12 results are not relabeled as C44. No Green-shear strain
reference is invented for that cold case.

![Actual fresh Mishin curvature increments at the minimum window size](curvature.png)

This fresh-cohort example selects Mishin EAM1 at 600 K in cells prepared
at 300 K (corner B). The two curves retain all five recorded increments.
The finite-strain bands and all six numerical decision rows come from the
complete verified analysis. 6 of the six checks meet the declared margin
for this state; 8 of eight states meet the full six-check diagnostic.
Every outcome remains visible. All 40 fresh-data views have been rendered
at 980 by 680 pixels and compared with the saved intervals. Forty CSV
exports agree across Python 3.10 and 3.14; optional PNG/PDF/SVG exports
execute on both versions. `curvature.json` retains source, definition,
module and artifact hashes. These checks verify display and export behavior.

![Actual archived Mishin one-increment response at the minimum window size](curvature-earlier.png)

This example reads the three earlier-study conditions and selects the
864-atom Mishin 600-K response. The single point and both finite-strain
bands come directly from the saved intervals; a line between invented
increments is not drawn. The table scrolls while the uncertainty explanation
remains visible at 980 by 680 pixels.

**Export** with a `.csv` destination writes the selected mode's complete mean and interval bounds,
parameter units, condition, source analysis SHA256 and uncertainty qualifications.
The definition hash identifies the adjacent earlier protocol bytes, or the
fresh report's embedded analysis protocol serialized as sorted compact JSON.
Changing an earlier protocol therefore changes export provenance even if
the analysis file itself stays identical.
Reference bands have an empty parameter field. The CSV also retains every paired
numerical diagnostic, its declared margin and its saved decision, with empty
increment fields. **Export** with a `.png`, `.pdf` or `.svg` destination writes a PNG, PDF or SVG with the source
hash in its metadata and caption, using the optional
`plots` extra described in the README. Exporting a figure runs in the background;
keep the server running until the export status is completed. Export uses the selected saved estimates,
without fitting, extrapolating, filtering failed numerical checks or treating
frames as additional parents.

## Filtering experiments and reading elastic responses

The Experiment summary view in Analysis filters saved records by **Model**, **Target** and
**Particles**. Targets retain the recorded units; the copper targets are in
kelvin. Filters can be combined and reset to **All**. Missing metadata is
shown as **Not recorded**. Filtering changes the visible selection without
discarding cases, failures, parent identities or recorded analysis windows.
Changing a filter clears the selected runs so a hidden run cannot enter a
comparison accidentally.
Select runs with checkboxes; use **Open run** for recorded playback.
The main navigation keeps analysis separate from the simulation viewer.
Tables scroll horizontally on narrow screens.

![Actual Mishin 600-K, 864-atom study filter](experiment-filters.png)

The Four-state scientific results view opens the engine's published
`benchmarks/results/copper-path/analysis.json` or
`benchmarks/results/copper-response/stress-conventions.json`.
The complete `benchmarks/results/copper-ensemble/analysis.json` uses the same
four-corner view for the fresh common-window finite-strain results.
Choose the model, atom count, engine, response component and stress convention
from the selector. The table shows all four states, both temperature-volume
paths, their total and interaction, and both volume fractions with saved
parent-level intervals. It reads the scientific analysis rather than
estimating stiffness from a single pressure trace. The original path report
contains C11, C12, C44 and B; the transformed report contains C44 for Cauchy
and second Piola stress. These are different stress measures at the same
loaded states, not an unloading procedure.

![Actual Mishin four-corner second Piola response](elastic-response.png)

The example loads all 544 earlier follow-up records and selects 56 Mishin
600-K records, including eight NPT preparations and 48 NVT branches.
The four-corner values are checked against the original analysis JSON.
`elastic-response.json` records the input and image hashes and displayed
values. Fractions are not clipped to [0,1]; an unresolved total withholds its
fraction. Pointwise intervals have uncalibrated coverage, and recorded rows
are not extra independent replicas. Eight parents supply each temperature
group; A/B share cold parents and C/D share warm parents.

The plot and particle view share a selected step. Clicking a plot chooses the
nearest recorded trajectory frame; scrubbing the trajectory moves the plot
cursors. The measurement caption reports the actual scalar-observation step.
When a scalar observation and a coordinate frame have different recording
intervals, the closest recorded observation is used, with ties choosing the
earlier step. No physical values are interpolated. Repeated CSV steps use the
last reported observation at that step.

Plots retain at most 1,200 uniformly selected rows, including both endpoints.
Cursor values use the complete CSV. Its index stores one file position per
256 records, so cursor lookup does not retain every measurement in memory.
Quoted stage names and multiline CSV fields are supported. Loading a large
file still requires a complete scan and can briefly block the window.

Compressed `energies.csv.gz`, `trajectory.dump.gz` and `trajectory.xyz.gz`
files can be opened directly. Gzip seeks decompress the preceding stream,
so interactive seeking can be slower for a large compressed file. Decompress
a working copy when repeated long-range seeking is needed.

## Excluding equilibration and examining time blocks

Choose temperature, pressure, total energy or potential energy. **Start step** includes observations at that step or later. **End** is exclusive;
leaving it blank includes the final observation. The default includes the
whole run and is descriptive, rather than an equilibration decision. Study
records can supply their declared analysis interval when opened through the
Experiment summary view.

Means weight each recorded observation equally. Irregular recording intervals
therefore do not imply a physical-time-weighted mean. The block length is in
integration steps; blocks begin at the discard step. Incomplete final blocks
are excluded from the block analysis but their observations still contribute
to the selected-interval mean. At most 10,000 blocks can be requested.

The block standard error is the sample standard deviation of complete block
means divided by the square root of their count. It is available only with
a declared positive constant timestep, regular observations and at least two
complete blocks. Static series and records without constant-timestep metadata
retain descriptive means without block uncertainty. It assumes independent
blocks; that assumption is explicitly untested. Vary the block duration and
inspect slow modes before interpreting it. The application does not certify
equilibration or calculate a confidence interval by treating every frame as
independent.

## Comparing replicas

Select 2-8 entries in the Experiment summary table and choose **Overlay / replica interval**. The Observable field in Analysis
determines the displayed curves. Each run's mean uses its study-specified analysis window, when provided,
or the current analysis controls. Displayed curves include the complete run
range so that early behavior remains visible.

An aggregated interval requires an identified protocol, matching model,
ensemble, timestep, initial temperature, target, activation, particle count
and actual analysis bounds, regular recording cadence and observation count,
plus distinct replica identifiers. Mixed conditions
or repeated identifiers produce individual curves and means without an
aggregated interval. Protocol and replica labels describe the study design;
they cannot prove that random streams or physical samples are independent.

The reported pointwise interval is the mean of independent run means plus or
minus the 97.5th-percentile Student critical value times their sample standard
error. Up to 30 degrees of freedom use tabulated critical values; larger groups
use the conservative 30-degree value. The independent-replica comparison accepts at most
eight runs. Correlated frames, time blocks and replayed trajectories are not
additional independent replicas. Interval coverage and absence of sampling
bias remain unverified.

Units and custom observable titles can be supplied by `run.json`. For static
material scans, a record should explicitly identify configuration indices and
units rather than presenting them as elapsed molecular-dynamics time.

## Material measurements and physical time

For two conditions prepared from the same independent parents, select 4-16
runs and choose **Paired B - A interval**. The tool matches explicit
`root_name` or `baseline_case` identities, calculates B minus A for each
parent, and forms its interval across those paired differences. Matching
replica numbers alone never establishes pairing. Each condition must contain
the same 2-8 distinct parents; repeated, missing or unmatched parents withhold
the interval.

Model, particle count, ensemble, declared thermal count and units must match.
Physical observation windows and cadence must match too. Different integration
timesteps are supported when their recorded physical windows agree. The plot
shows one mean difference per matched parent, with an explicitly stated
direction. These are paired run means; the tool does not calculate elastic
constants from opposite strains. Interval coverage and independence remain
assumptions of the recorded design.

The example uses sixteen native unstrained copper controls: 600 K minus
300 K at each of eight cold-parent reference volumes, over [16,48) ps.
The parent differences are checked independently against every original CSV
observation; `paired-conditions.json` retains their source hashes.

![Eight real paired copper pressure controls](paired-conditions.png)


Every numeric CSV observable is available in the analysis selector, including
lattice parameter, volume and individual pressure-tensor components. Selecting
an additional observable replaces the lower-right potential-energy plot with
that quantity. Declared units appear in its title and in the selected mean.

With a positive constant `dt` and an explicit `time_unit` in `run.json`, plot
axes show physical time. Cursor selection, discard/end bounds and block lengths
still use the original integration steps. Clicking time 4 ps at dt=0.002 ps
therefore selects recorded step 2000 without interpolating measurements.
Playback captions and exported video receipts carry the same declared time
unit. Metadata supplies labels; it does not convert numeric values.
After analysis, observations outside its bounds occupy shaded plot regions.
The unshaded interval identifies the requested selection, not a certified
equilibrated interval. Comparisons show this selection only when their
actual analysis bounds match.

Replica aggregation additionally checks `condition_id`, deformation mode and
strain amount. Opposite strains and different loading modes are paired study
branches rather than independent replicas of one condition. A shared plot
rejects observables with different unit labels, including a missing label
mixed with a declared one. Matching branches from distinct root replicas can
be compared; stiffness uncertainty must be calculated from whole paired
root-replica estimates in the study analysis.

## Timestep comparison in a complete study

The second example loads all 544 saved native results from the engine's
`benchmarks/results/copper-path/summary.json`. In **Analysis**, load it as
an Experiment summary, select `pxy` as Observable and filter to the 256-atom,
300-K positive-shear condition. Select the eight `long2` and eight `fine1`
runs, then choose **Paired B - A interval**.


The two integration timesteps are 2 fs and 1 fs. Their physical observation
windows agree at [32,96) ps, with one observation every 0.05 ps and 1280
observations per run. The tool matches eight explicit parent identities;
these sixteen branches are not sixteen independent parents.

The displayed direction is `fine1` minus `long2`. The paired mean pressure-tensor difference is 0.000367696 [-0.00351384, 0.00424923] GPa. Every plotted parent difference is independently checked against all original CSV observations.

![Eight paired copper parents at two integration timesteps](paired-timesteps.png)

The [recorded example and hashes](paired-timesteps.json) identify the source
observations, the historical interface code and its actual screenshot. This comparison
uses positive-strain pressure means. The scientific study combines both
strain signs to obtain C44 and its parent-level interval. Matching physical
windows or an interval containing zero does not establish equilibration or
a zero-timestep limit.

## Thermal sampling diagnostics

In **Analysis**, choose **Thermal sampling** and apply the start and exclusive
end steps. It shows the declared thermal degrees and momentum policy, means
of reported/internal/full-3N temperatures, the center-of-mass kinetic fraction,
and the maximum absolute recorded momentum component. Choose the Observable
to plot a recorded thermal quantity against physical time. Values are read from the recorded data;
missing quantities are labeled "not recorded".

When internal temperature, target temperature and thermal degrees `g` are
recorded, the view compares its sample variance with the classical canonical
expectation `2*Ttarget^2/g`. A ratio near one does not certify equilibration.
Correlated frames do not become independent replicas, and this diagnostic
supplies no confidence interval or pass/fail status. Unknown degrees are never
inferred from a particle count.

The example below shows the completed 864-atom 300-K copper NPT run over
[16,64) ps, with 2589 declared thermal degrees. The displayed tiny COM
fraction reflects numerical roundoff in the zero-momentum constraint.

![Recorded copper thermal sampling diagnostics](sampling-diagnostics.png)

Movie export visits selected frames in recorded order through one open reader
after indexing. For gzip input this avoids repeatedly decompressing the earlier
trajectory for each selected frame. The receipt retains the exact selected
indices and physical steps; the exporter keeps the existing display frame rate
and does not interpolate coordinates.
