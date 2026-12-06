# Guided builder and scientific examples

This record covers structured atom/model controls, deletion and topology
remapping, cell replication, orthogonal surface vacuum, scientific preflight,
unit annotations, stage-boundary playback, and the three worked examples.
The engine force models and previous copper precision campaign are unchanged.
The earlier `validation/system-builder` record describes its original revision;
its historical hashes are not hashes of this later implementation.

## Recorded examples

`results.json` contains the measured results of six native runs and three
matched LAMMPS runs. Each model has 1000 primary steps and 2000 half-timestep
steps over the same physical duration, with 201 saved frames in each native
trajectory. Initial inputs and parameters are retained under `inputs/`.
`fluid/`, `copper/` and `bonded/` contain the complete compressed scalar and
coordinate files for both native controls and the source comparison. Portable
source inputs and data files are retained beside those source records.
The LAMMPS executable is identified by SHA256. Raw checkpoints, logs and failed
development attempts remain in the ignored local build tree.

Recalculate hashes, relative energy changes, source differences and the
analytic bonded-dimer errors without rerunning dynamics:

```sh
python experiments/verify_builder_examples.py validation/advanced-builder
```

Run fresh demonstrations and media into a new directory with:

```sh
python experiments/builder_examples.py --out build/reproduce-builder --lmp /path/to/lmp --media
```

The guide lists optional arrays, plots and media requirements. The three MP4s
and GIF previews under `docs/builder-examples` come from recorded frames.
Each movie receipt identifies source steps and the uncompressed trajectory
hash, which agrees with the compressed record here. No frames are simulated
or interpolated by the renderer. The summary figure is derived from the same
complete measurements and analytic dimer solution.

The copper file preserves its original Foiles citation and checksum; the
bundled source notice and distribution license are in
`matterweave_gui/example_data/`. Copper starts at 300 K kinetic temperature
with the source 3N convention, then evolves under NVE. No constant 300 K bath,
equilibration discard, independent-replica count, or experimental agreement
is inferred from this short trajectory.

## Interface and regression checks

The local suite runs 69 Python tests, with 61 passing and eight explicit
optional skips (seven need a Tk display and one needs the media environment).
Five frontend tests and strict TypeScript pass. The tests cover property
assignment, missing coefficients, exact and near contacts, triclinic cell-bin
coverage, topology remapping, boundary-crossing molecule replication, surface
construction, stage controls, unit annotations and actual public-engine runs.
They also verify continuation across a stage boundary and preservation of
all duplicate-step source frames while the playback copy has unique steps.

`browser.json` records viewport picking, assignments, a typed LJ mixture,
missing-coefficient and overlap rejection, a vacancy, replication to 126
particles, a surface and undo, an actual 15-step staged run, three loaded
examples, edited harmonic-bond controls, and a 390-pixel layout. The original
builder and 1500-step workbench workflows are checked separately in
`builder-regression.json` and `workbench-regression.json`. Browser runs use
fresh scratch workspaces and the optional Playwright/Chromium installation.

`package.json` records a fresh wheel/source archive and an isolated installed
run without Node or Tk imports, including the bundled potential and example
files, unit labels, staged playback, and checkpoint continuation. Source and
asset hashes in `verification.json` and the frontend manifest identify the
tested runtime. Validation is local and does not publish an external release.

These checks establish the reported software behavior and numerical examples.
They do not establish general dynamical stability, arbitrary model/backend
compatibility, equilibrium sampling or first-time-user usability. See the
[results guide](../../docs/builder-examples.md) and
[builder guide](../../docs/system-builder.md) for the conventions and limits.
