# Worked builder examples and recorded results

Open **Builder**, expand **Worked examples**, and load a fluid, copper
crystal or harmonic bonded dimer. Inspect the preflight report and numerical
unit convention, then save under a new name and choose **Use in simulation**.
Every template is bundled with the installed GUI. The copper template copies
its checksum-verified parameter file into the input directory; it requires
no manual parameter download.

These are short, reproducible demonstrations. The fluid and bonded dimer
are reduced-unit models. Copper uses the Cu_u3.eam tabulation, but its
one-picosecond NVE run is not an equilibrium or experimental validation.
It starts with kinetic temperature 300 K and is not held at 300 K. Its
temperature falls as the initially near-static lattice acquires vibrational
potential energy. The [engine studies](https://github.com/Exciton-Research/MatterWeave/blob/main/docs/studied-systems.md)
provide longer material calculations with independent sampling.

## Recorded dynamics

The animations show actual integration frames, with no generated motion or
interpolation. Display radii are arbitrary and bonds are not inferred.
Click a preview for the MP4. The full movies use 201 recorded frames at a
constant 24 display frames/s; display duration is distinct from physical time.
GIF previews select 60 of those frames at a separate display rate.

| Model fluid | Copper crystal | Harmonic bonded dimer |
| --- | --- | --- |
| [![Recorded model fluid](builder-examples/fluid.gif)](builder-examples/fluid.mp4) | [![Recorded copper crystal](builder-examples/copper.gif)](builder-examples/copper.mp4) | [![Recorded harmonic dimer](builder-examples/bonded.gif)](builder-examples/bonded.mp4) |
| 64 particles; 2 reduced time units | 108 atoms; 1 ps | 2 particles; 5 reduced time units |

## Numerical controls

Each primary run uses 1000 NVE steps. Its half-timestep control uses 2000
steps over the same physical duration, with the same initial state and
recording times. No equilibration discard or independent-replica uncertainty
is implied by either trajectory.

| Example | Primary timestep | Max `abs(E(t)-E(0))/abs(E(0))` | Half-timestep result |
| --- | --- | --- | --- |
| Model fluid | 0.002 reduced | 2.24245e-3 | 6.61235e-4 |
| Copper | 0.001 ps | 2.83400e-6 | 7.28112e-7 |
| Harmonic dimer | 0.005 reduced | 2.50000e-5 | 6.25000e-6 |

The dimer has energy `k*(r-r0)^2/2` with `k=2`, `r0=1`, unit masses and
initial separation 1.2. The exact solution is `r(t)=1+0.2*cos(2*t)`.
The maximum recorded separation error is 6.59578e-6; halving the timestep
reduces it to 1.64893e-6, a factor of 4.00003. Its fixed cell keeps the
animation scale constant, and the molecule does not cross a boundary.

![Recorded energy and temperature controls, and the analytic dimer comparison](builder-examples/summary.png)

## Matched LAMMPS comparison

The same initial coordinates, velocities, masses, interactions, cutoffs and
NVE timesteps were run with the local LAMMPS 13 Nov 2026 executable. The
source revision is `06428256f980b63d014d81b9ad973a6141976a1b`; the executable
hash is retained in the result record. Source temperature uses `extra/dof 0`
to match the native default 3N convention. Source energies are totals, with
`thermo_modify norm no`. LJ energies are shifted at the cutoff in both runs.
Energy differences below use the common recorded source steps, every five
integration steps.

| Example | Largest total-energy difference / atom | Endpoint coordinate RMS difference |
| --- | --- | --- |
| Model fluid | 7.95336e-14 reduced energy | 9.10397e-14 reduced length |
| Copper | 4.63221e-12 eV | 1.08073e-14 angstrom |
| Harmonic dimer | 2.48690e-14 reduced energy | 0 |

The LAMMPS harmonic coefficient includes the usual one-half factor, so the
source bond coefficient is 1 for native stiffness 2. In the metal-unit run,
native masses are source masses multiplied by `1.0364269e-4`. Source
temperature is multiplied by `8.617343e-5` to compare with native `k_B*T`
in eV; source pressure is divided by `1.6021765e6` to compare with native
eV/angstrom^3. The GUI itself performs no numerical unit conversion.

These matched trajectories check the software and chosen model. They do not
establish the accuracy of that model for arbitrary materials or conditions.

## Reproduce and inspect

With the engine arrays extra and GUI installed, reproduce into a new directory:

```sh
python experiments/builder_examples.py --out build/my-builder-examples
```

To include the matched source and movies/figure, install the GUI's `media`
and `plots` extras, then supply your existing LAMMPS executable:

```sh
python experiments/builder_examples.py --out build/my-builder-examples-full --lmp /path/to/lmp --media
```

This retains all raw runs, input snapshots, source inputs, measurements,
coordinates and checkpoints. Movie receipts identify every selected source
step and the uncompressed trajectory hash. The published record keeps the
complete primary/control measurement and coordinate files compressed,
together with portable source inputs and all required model parameters.
Recalculate its reported quantities independently with:

```sh
python experiments/verify_builder_examples.py validation/advanced-builder
```

See the [record and source conventions](../validation/advanced-builder/README.md)
and [full builder guide](system-builder.md). The consulted source definitions
are `doc/src/pair_lj.rst`, `src/pair_lj_cut.cpp`, `doc/src/pair_eam.rst`,
`src/MANYBODY/pair_eam.cpp`, `doc/src/bond_harmonic.rst`,
`src/MOLECULE/bond_harmonic.cpp`, and `src/update.cpp` in the pinned checkout.
