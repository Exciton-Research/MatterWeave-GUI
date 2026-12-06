# Create your own system

Open **Builder** in the browser workbench, or choose **Create or edit a
system** in Simulate. Builder prepares an engine JSON run file and previews
its initial particle centers. It does not start a simulation until you save
the input, choose **Use in simulation**, and press **Run simulation**.

![A model-fluid draft and initial-coordinate preview in the current browser](browser-workbench/builder.png)

## Generate a model lattice

1. Choose simple cubic, BCC, or FCC and the number of unit cells along X, Y
   and Z. A unit cell contains one, two, or four particles respectively.
2. Set the lattice constant, mass, initial temperature and velocity seed.
   The lattice constant is the unit-cell edge, not the nearest-neighbor
   distance. The default FCC draft contains 108 particles in a cubic cell
   of side 5.1.
3. Choose Lennard-Jones or free particles and NVE, NVT or isotropic NPT.
   NVT/NPT require the arrays extra installed by `make launch`.
4. Set the timestep and run length, then choose **Generate lattice draft**.
   Review the initial structure and the complete JSON in the editor.
5. Choose a new save path, then **Validate and save new input**. Use
   **Use in simulation** to select it in Simulate. Choose a new output
   directory, recording interval and optional run-length override, then run.

The lattice defaults use reduced units with Boltzmann constant one. They do not
assign an element, material, experimental temperature, or calibrated force
field. The initial velocities are seeded Gaussian samples with their mean
removed and rescaled so that `sum(m*v*v)/(3*N)` equals the requested
temperature, matching the public engine's default temperature convention.
Their total momentum is zero; the reported temperature still uses `3*N`
degrees of freedom. This fixed initial kinetic energy
does not establish a thermal equilibrium distribution. A zero initial
temperature is allowed for NVE; the NVT/NPT bath temperature must be positive.

Generating another lattice replaces the editor draft. Changing lattice
controls alone leaves the current draft untouched until you generate again.
For a binary mixture, change `types`, particle masses and the corresponding
potential coefficients with the guided atom and interaction panels, or use
the full JSON editor.

## Guided parameters and atom selection

After validating a draft, use **Guided parameters and structure tools** below
the preview. Click a particle, select table checkboxes, or enter atom rows
such as `1, 3-8`. The preview highlights selected atoms. Atom rows in the
forms start at one; the saved engine JSON uses zero-based rows. The atom
table displays 50 rows per page. **Select all** applies across all pages.

Set a type, mass or charge and choose **Apply to selected atoms**. Empty
fields keep existing values. Coordinates and velocities are retained;
changing masses does not reinitialize thermal velocities. Typed Lennard-Jones
models require a diagonal coefficient row for every used type; preflight
reports missing coefficients before saving.

The interaction form adds, changes or removes uniform/typed Lennard-Jones,
EAM, harmonic bonds, harmonic angles and Fourier dihedrals. Bond, angle and
dihedral topology has numerical row tables; no JSON is needed for these
models. Angles and phases are in radians. EAM filenames are relative to
the input save directory. Editing a supported model keeps fields not exposed
by its form. Other engine models remain in the input and in the full editor.

The dynamics form supports NVE, NVT, isotropic NPT and Langevin, with
temperature, pressure, timestep, damping and run-length settings. A separate
form configures minimization. Add, remove or reorder named dynamics and
minimization stages, then choose **Apply stage sequence**. Switching a staged
run to single-stage dynamics requires the explicitly labeled replacement
button. Other settings are preserved and the candidate is validated before
replacing the draft.

![Guided controls for the warm and sample stages in the browser editor](browser-workbench/guided-stages.png)

## Vacancies, replication and surfaces

**Delete selected atoms / create vacancies** removes their coordinates and
properties, drops touching supported topology/constraint rows, and renumbers
surviving atom references. The operation reports how much topology was
removed. It never edits the original input file.

**Replicate cell and topology** makes independent cell copies, including
velocities and properties, and scales orthogonal or restricted triclinic
lattice vectors. Finite connected molecules crossing a periodic boundary
are made whole before replication. A network winding through the periodic
cell is rejected rather than assigned incorrect bonds. Custom selection
models and unsupported per-atom controls require explicit remapping in the
full editor. Copies retain their velocities; replication is not an
independent thermal initialization.

**Add vacuum and open boundary** accepts an orthogonal cell, a surface
normal and total added vacuum. It adds half on each side and opens the
normal direction, leaving in-plane cell directions unchanged. Atomic centers
are wrapped along the former periodic normal before opening it; finite
molecules are kept whole. Check pressure controls before running a slab:
isotropic NPT is not compatible with this open boundary. The cell supplies
no confining wall. Tilted surfaces and periodic molecular networks require
the full editor.

**Undo last guided edit** restores one of the last twelve guided drafts.
Revalidate after undo to refresh the preview. Saving always uses a new file.

## Scientific preflight and units

Preflight reports coincident centers, very close LJ contacts, missing typed
coefficients, problematic cutoff/cell combinations, incompatible pressure
boundaries, missing arrays support, and selected timestep/damping concerns.
For harmonic bonds it checks the analytic Verlet bound `dt*omega < 2` and
warns when `dt*omega > 0.2`. The close-contact scan uses periodic cell bins
and exact triclinic images, with a reported comparison limit. A limited scan
does not prove the remaining pairs are clear. Bonded exclusions and other
models still need scientific review. Errors block new-input saves; warnings
remain visible. Validation is not an equilibration or accuracy certificate.

Choose **Numerical unit convention** explicitly for an imported/local file.
Reduced units use `k_B=1`. In the eV/angstrom/ps convention, masses must be
in eV*ps^2/angstrom^2, temperatures are **k_B*T in eV**, and pressures are
**eV/angstrom^3**. Labels never convert values. The preset is stored in
`input.json.units.json`, retained in run provenance, and carried through a
GUI checkpoint continuation. The full JSON input remains an engine run file.

## Import a structure

Expand **Import a structure**, choose a server-workspace file and its format,
and supply any required import options. The importer supports LAMMPS data,
XYZ, extended XYZ, PDB, GRO, CFG, YAML, text custom dumps and server-side DCD.
The engine's import guide defines each format's supported fields and limits.

For an XYZ file with `Ar` labels, explicit mass options can be:

```json
{"mass_by_element": [["Ar", 39.948]]}
```

For a LAMMPS data file without an atom-style declaration:

```json
{"atom_style": "atomic"}
```

Choose **Create import draft**. This sets the coordinate source relative to
the selected save directory and deliberately leaves `potentials` empty.
Configure the interactions, units, integration settings and any needed cell
using guided forms or JSON, then validate. An imported structure supplies neither an automatic
force-field assignment nor a guarantee that the entire original model is
supported. Without interactions the particles move freely.

For a remote server, expand **Load or upload a file** to upload a text
structure from your computer to a new workspace path. Choose the matching
format under Import a structure after uploading. Uploads support text files
up to 2 MiB; DCD must already be on the server. A local JSON file can instead
be opened directly into the editor without uploading it first.

## Edit an advanced run

Choose **Edit a workspace JSON file** or **Open JSON from this computer**.
The full editor retains supported engine fields, including coordinates,
types, charges, cell geometry, potential parameters, bonded topology,
minimization, constraints and staged protocols. It does not rebuild the input
from the smaller lattice form. A workspace input is offered a `-copy.json`
save name. Choose another new name if that copy already exists.

**Validate and preview** uses the installed engine's run-file reader.
Duplicate JSON fields, nonfinite values, invalid model settings and missing
dependencies produce errors. **Format JSON** also rejects duplicate fields
instead of silently choosing one. Validation does not calculate a stability
bound, equilibrate a structure, or demonstrate material accuracy. Examine
energies, timestep sensitivity and appropriate scientific controls after
running your system.

Paths in JSON are relative to the directory where the input will be saved,
including potential parameter files. Builder requires these dependencies
to stay inside the server workspace. Changing the save destination clears
the preview and requires validation again. Validation may create the save
directory and a temporary input there; the temporary input is removed without
saving a run file. Saving uses a new file and refuses existing paths.
Download draft saves the editor text to your computer, including unvalidated
drafts. It does not download the structure or potential dependencies.

## Current limits

Builder supports at most 10,000 particles per preview and a 2 MiB JSON input.
It shows initial centers and a cell, with wrapping along periodic directions;
it draws no inferred bonds. Interactive atom placement, bond drawing,
automatic molecular packing and force-field assignment are not provided.
Selection, deletion, cell replication and orthogonal surface construction
are available; interaction-by-interaction bond drawing is not.
The editor exposes supported JSON inputs; Python force callbacks and custom
integration hooks still require the Python API. Some advanced model/backend
combinations can only be rejected when a run starts, so a valid preview is
not a guarantee that every selected runtime combination is supported.

The [workbench guide](workbench.md) covers running and analysis. The
[worked examples](builder-examples.md) include actual simulation movies,
timestep controls and matched LAMMPS results. The
[builder validation record](../validation/system-builder/README.md) describes
the analytic initialization checks and real engine/browser tests.
