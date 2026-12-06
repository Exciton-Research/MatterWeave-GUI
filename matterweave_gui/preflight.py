"""Bounded geometric and numerical checks, without certifying a simulation."""

from itertools import product
from math import floor, isfinite, sqrt


def close_pairs(state, distance, limit=200000):
    """Find close centers with cell bins, including exact triclinic images."""
    cell = state.cell
    if cell:
        widths = [distance/h for h in cell.face_heights]
        counts = [max(1, floor(1/w)) for w in widths]
        coords = [cell.fractional(p) for p in state.positions]
        periodic = cell.periodic
        keys = [tuple(floor(v*n) % n if periodic[a] else floor(v*n)
                      for a, (v, n) in enumerate(zip(p, counts))) for p in coords]
    else:
        counts, periodic = [1, 1, 1], [False]*3
        keys = [tuple(floor(v/distance) for v in p) for p in state.positions]
    bins, found, tested = {}, [], 0
    for i, key in enumerate(keys):
        neighbors = {tuple((key[a]+offset[a]) % counts[a] if periodic[a] else key[a]+offset[a]
                           for a in range(3)) for offset in product((-1, 0, 1), repeat=3)}
        for neighbor in sorted(neighbors):
            for j in bins.get(neighbor, ()):
                tested += 1
                if tested > limit:
                    return found, tested-1, True
                delta = tuple(a-b for a, b in zip(state.positions[i], state.positions[j]))
                if cell:
                    delta = cell.minimum_image(delta)
                d = sqrt(sum(v*v for v in delta))
                if d < distance:
                    item = dict(rows=[j, i], distance=d)
                    if len(found) < 20:
                        found.append(item)
                    elif d < 1e-10:
                        # Keep a later exact overlap even if the display list
                        # was already filled by merely close contacts.
                        replace = next((k for k, row in enumerate(found) if row['distance'] >= 1e-10), None)
                        if replace is not None:
                            found[replace] = item
        bins.setdefault(key, []).append(i)
    return found, tested, False


def inspect_run(run, convention=None):
    from .session import has_arrays
    from .units import annotation
    from matterweave.protocol import parse_stages
    annotation(convention)
    issues = []
    def issue(code, level, message, **extra):
        issues.append(dict(code=code, level=level, message=message, **extra))
    if convention in (None, '', 'unspecified'):
        issue('units_unspecified', 'warning', 'Units are unspecified. Verify that coordinates, masses, coefficients and timestep use one consistent unit convention.')
    elif convention == 'ev_angstrom_ps':
        issue('units_physical', 'info', 'No values are converted: masses must be in eV*ps^2/angstrom^2, bath temperatures in k_B*T (eV), and pressures in eV/angstrom^3.')
    else:
        issue('units_reduced', 'info', 'Reduced units use k_B = 1. They do not identify a real element or calibrated material.')
    states = parse_stages(run.protocol) if run.protocol else [('run', run)]
    sigmas, singular = [], False
    for name, stage in states:
        if (stage.nvt or stage.npt or run.protocol) and not has_arrays():
            issue('arrays_required', 'error', 'Install matterweave[arrays] before running this temperature/pressure control.', stage=name)
        if not stage.potentials:
            issue('no_interactions', 'warning', 'No interactions are assigned; the particles move freely.', stage=name)
        if stage.npt and type(stage.npt).__name__ == 'IsotropicNPT' and (stage.state.cell is None or not all(stage.state.cell.periodic)):
            issue('npt_boundaries', 'error', 'NPT requires periodic cell directions compatible with the chosen pressure control.', stage=name)
        for control in (stage.nvt, stage.npt, stage.thermostat):
            if control is None:
                continue
            for field in ('tdamp', 'pdamp', 'damp'):
                damp = getattr(control, field, None)
                if damp is not None and damp < 10*stage.dt:
                    issue('fast_control', 'warning', field+' is less than ten timesteps; inspect integration stability and temperature/pressure response.', stage=name)
        for model in stage.potentials:
            kind = type(model).__name__
            if kind == 'LennardJones':
                sigmas.append(model.sigma)
                singular = singular or model.epsilon > 0
            if kind == 'LennardJonesMixture':
                sigmas.extend(row[3] for row in model.coefficients)
                singular = singular or any(row[2] > 0 for row in model.coefficients)
                types = sorted(set(stage.state.types))
                coefficients = {(min(row[0], row[1]), max(row[0], row[1])) for row in model.coefficients}
                missing = [a for a in types if (a, a) not in coefficients]
                if missing:
                    issue('missing_pair_coefficients', 'error', 'Supply diagonal Lennard-Jones coefficients for every particle type; cross pairs then follow the selected mixing rule.', types=missing[:20], stage=name)
            cutoff = getattr(model, 'cutoff', None)
            cell = stage.state.cell
            if cutoff is not None and isfinite(cutoff) and cell:
                small = [h for h, p in zip(cell.face_heights, cell.periodic) if p and cutoff > .5*h]
                if small:
                    strict = kind == 'EAM' and getattr(model, 'array_backend', '') == 'numpy'
                    issue('cutoff_cell', 'error' if strict else 'warning',
                          'Cutoff exceeds half a periodic face spacing. '+('The NumPy EAM path requires a larger cell.' if strict else 'Confirm the model\'s periodic image convention or enlarge the cell.'), stage=name)
            if kind == 'HarmonicBonds' and model.stiffness > 0:
                index = {pid: i for i, pid in enumerate(stage.state.ids)}
                fastest = max((sqrt(model.stiffness*(1/stage.state.masses[index[a]]+1/stage.state.masses[index[b]]))
                               for a, b in model.bonds), default=0)
                if fastest*stage.dt >= 2:
                    issue('harmonic_timestep', 'error', 'Timestep reaches the harmonic Verlet stability bound (dt*omega >= 2). Reduce the timestep.', stage=name)
                elif fastest*stage.dt > .2:
                    issue('harmonic_accuracy', 'warning', 'Timestep resolves the fastest harmonic bond coarsely (dt*omega > 0.2). Run a timestep refinement.', stage=name)
    threshold = max(1e-8, .5*min(sigmas)) if sigmas else 1e-8
    if run.state.cell:
        cell = run.state.cell
        outside = [i for i, p in enumerate(run.state.positions) if any(
            not periodic and (v < -1e-8 or v > 1+1e-8) for v, periodic in zip(cell.fractional(p), cell.periodic))]
        if outside:
            issue('outside_open_cell', 'warning', 'Some atoms lie outside an open cell face; the cell supplies no confining wall. Inspect their unwrapped coordinates.', rows=outside[:20])
    pairs, tested, limited = close_pairs(run.state, threshold)
    overlaps = [p for p in pairs if p['distance'] < 1e-10]
    if overlaps:
        issue('overlap', 'error' if singular else 'warning', 'Coincident particle centers detected, including periodic images. Separate these atoms before using singular pair interactions.', pairs=overlaps)
    elif pairs:
        issue('close_contacts', 'warning', 'Some centers are closer than half the smallest Lennard-Jones sigma. Review the geometry and bonded exclusions.', pairs=pairs)
    if limited:
        issue('geometry_limit', 'warning', 'The close-contact scan reached its comparison limit. Resolve dense clusters and recheck; unscanned pairs may remain.')
    return dict(issues=issues, blocking=any(row['level'] == 'error' for row in issues),
                tested_pairs=tested, pair_check_complete=not limited, contact_threshold=threshold,
                scope='Initial geometry and selected numerical checks only; no equilibration, force-field calibration or general stability guarantee.')
