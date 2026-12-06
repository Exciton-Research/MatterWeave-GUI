# Bundled example inputs

These are fixed starting coordinates and parameters, not sampled equilibrium
ensembles. `fluid.json` retains the original 64-particle model-fluid input,
with 1000 integration steps. `bonded.json` contains two unit masses joined
by a spring with energy `(k/2)*(r-r0)^2`, `k=2`, `r0=1`, and initial separation
1.2. Its exact separation is `1 + 0.2*cos(2*t)` before any periodic crossing.

`copper.json` contains 108 FCC atoms at lattice constant 3.615 angstrom,
seeded velocities and small coordinate perturbations. The mass is
`63.55*1.0364269e-4` in eV*ps^2/angstrom^2. The initial kinetic temperature
is `k_B*T = 300*8.617343e-5` eV using 3N degrees of freedom. These constants
match the pinned LAMMPS metal-unit definitions. The run is NVE, so the initial
300 K is not maintained by a heat bath.

`Cu_u3.eam` is copied byte-for-byte from the LAMMPS distribution at revision
`06428256f980b63d014d81b9ad973a6141976a1b`, `potentials/Cu_u3.eam`.
Its SHA256 is
`3436c491a4c75ea8b7141adbc6ee382a118f5fdb47f609c2a660fc1eb772599f`.
The original header credits Stephen Foiles and cites Foiles et al.,
Physical Review B 33, 7983 (1986). The accompanying LAMMPS distribution
license is retained as `LICENSE.LAMMPS`. Loading the example checks the
potential hash and copies the file to a new workspace parameter path;
different existing bytes are never replaced.

The GUI guide and `experiments/builder_examples.py` describe reproduction,
timestep controls and the matched source comparisons. None of these inputs
adds independent observations to the earlier copper precision campaign.
