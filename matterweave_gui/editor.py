"""Structured, non-destructive edits of engine run-file drafts."""

from copy import deepcopy
from itertools import product
from math import isclose

from .builder import document, read_draft, inspect, _integer, _number, MAX_PARTICLES, MAX_DOCUMENT

POINT_FIELDS = ('positions', 'velocities', 'masses', 'types', 'charges', 'charge_velocities')
SAFE_STYLES = {'lennard_jones', 'lennard_jones_mixture', 'eam', 'bonds', 'angles', 'dihedrals'}
TOPOLOGY = {'bonds': ('bonds', 2), 'angles': ('angles', 3), 'dihedrals': ('dihedrals', 4)}


def encoded(data):
    import json
    text = json.dumps(data, indent=2, allow_nan=False)
    if len(text.encode('ascii')) > MAX_DOCUMENT:
        text = json.dumps(data, separators=(',', ':'), allow_nan=False)
    if len(text.encode('ascii')) > MAX_DOCUMENT:
        raise ValueError('Edited input exceeds 2 MiB. Reduce the number of particles or parameters.')
    return text


def entries(data):
    value = data.get('potentials', {})
    if isinstance(value, dict):
        return [dict(params, style=style) for style, params in value.items()]
    if isinstance(value, list):
        return deepcopy(value)
    raise ValueError('Interactions must be a potential object or list')


def inline(ws, path, text):
    from matterweave.native import potential_spec
    data, run = read_draft(ws, path, text)
    if any(getattr(run.state, name) is not None for name in ('radii', 'semiaxes')):
        raise ValueError('Structure tools currently support point particles. Keep finite-particle settings in the full editor.')
    if 'system' in data:
        data.pop('system')
        state = run.state
        data.update(positions=state.positions, velocities=state.velocities, masses=state.masses,
                    types=state.types, charges=state.charges)
        if state.cell:
            data.update(box=state.cell.lengths, tilts=state.cell.tilts, periodic=state.cell.periodic)
        data['potentials'] = [potential_spec(p) for p in run.potentials]
    # JSON containers also normalize tuple-valued imported fields.
    return document(encoded(data)), run


def selected(options, count, allow_all=False):
    rows = options.get('rows')
    if rows == 'all' and allow_all:
        return list(range(count))
    if not isinstance(rows, list) or not rows:
        raise ValueError('Select one or more atom rows first')
    if any(type(i) is not int or not 0 <= i < count for i in rows):
        raise ValueError('Selected atom rows are outside this structure')
    return sorted(set(rows))


def controls(spec, previous=None):
    if not isinstance(spec, dict):
        raise ValueError('Dynamics settings must be an object')
    result = deepcopy(previous or {})
    result.update(dt=_number(spec.get('dt', .002), 'Timestep'), steps=_integer(spec.get('steps', 1000), 'Steps', 0))
    ensemble = spec.get('ensemble', 'nve')
    if ensemble not in ('nve', 'nvt', 'npt', 'langevin'):
        raise ValueError('Choose NVE, NVT, NPT or Langevin')
    key = 'thermostat' if ensemble == 'langevin' else ensemble
    old = result.get(key, {})
    for name in ('nvt', 'npt', 'thermostat'):
        result.pop(name, None)
    if ensemble != 'nve':
        settings = dict(old) if isinstance(old, dict) else {}
        settings['temperature'] = _number(spec.get('temperature', .8), 'Bath temperature', strict=ensemble != 'langevin')
        if ensemble == 'langevin':
            settings.update(style='langevin', damp=_number(spec.get('tdamp', .2), 'Damping time'),
                            seed=_integer(spec.get('seed', 2026), 'Seed'))
        else:
            settings['tdamp'] = _number(spec.get('tdamp', .2), 'Temperature damping time')
        if ensemble == 'npt':
            pressure = spec.get('pressure', 1.)
            _number(pressure, 'Pressure', minimum=-float('inf'), strict=False)
            settings.update(pressure=pressure, pdamp=_number(spec.get('pdamp', 2), 'Pressure damping time'))
        result[key] = settings
    return result


def safe_structure(data):
    allowed = {'version', *POINT_FIELDS, 'box', 'tilts', 'periodic', 'potentials', 'dt', 'steps',
               'nvt', 'npt', 'thermostat', 'minimize', 'stages', 'constraints', 'special_bonds'}
    extra = data.keys() - allowed
    if extra:
        raise ValueError('Structure tools cannot remap these settings automatically: ' + ', '.join(sorted(extra)))
    for spec in entries(data):
        if spec.get('style') not in SAFE_STYLES:
            raise ValueError('Structure tools cannot remap '+str(spec.get('style'))+' safely. Use the full editor for its atom selections and topology.')
        if 'topology' in spec:
            raise ValueError('Materialize imported topology before editing this structure')
    for item in [data, *data.get('stages', [])]:
        if item.get('integrator') or (item.get('thermostat') or {}).get('particles'):
            raise ValueError('Structure edits require updating custom integration or selected-bath atom rows in the full editor')


def remap_topology(data, maps):
    removed = 0
    def remap(spec, key, arity):
        nonlocal removed
        if key not in spec:
            return
        rows = []
        for mapping in maps:
            for row in spec[key]:
                if all(i in mapping for i in row[:arity]):
                    rows.append([*(mapping[i] for i in row[:arity]), *row[arity:]])
                else:
                    removed += 1
        spec[key] = rows
    specs = entries(data)
    for spec in specs:
        if spec['style'] in TOPOLOGY:
            key, arity = TOPOLOGY[spec['style']]
            remap(spec, key, arity)
    # Empty supported topology terms are removed rather than creating invalid potentials.
    data['potentials'] = [s for s in specs if s['style'] not in TOPOLOGY or s.get(TOPOLOGY[s['style']][0])]
    for item in [data, *data.get('stages', [])]:
        if item.get('constraints'):
            remap(item['constraints'], 'bonds', 2)
            if not item['constraints']['bonds']:
                item.pop('constraints')
    if data.get('special_bonds'):
        remap(data['special_bonds'], 'bonds', 2)
        remap(data['special_bonds'], 'pairs', 2)
    return removed


def unwrap_molecules(data, state):
    """Keep finite connected molecules whole when enlarging a periodic box."""
    adjacency = {i: set() for i in range(len(state.positions))}
    for spec in entries(data):
        if spec['style'] in TOPOLOGY:
            key, arity = TOPOLOGY[spec['style']]
            for row in spec.get(key, []):
                for a, b in zip(row[:arity-1], row[1:arity]):
                    adjacency[a].add(b); adjacency[b].add(a)
    for item in [data, *data.get('stages', [])]:
        for a, b, *_ in (item.get('constraints') or {}).get('bonds', []):
            adjacency[a].add(b); adjacency[b].add(a)
    positions, seen = [list(p) for p in state.positions], set()
    for root in adjacency:
        if root in seen:
            continue
        seen.add(root); stack = [root]
        while stack:
            a = stack.pop()
            for b in sorted(adjacency[a]):
                delta = state.cell.minimum_image(tuple(y-x for x, y in zip(state.positions[a], state.positions[b])))
                candidate = [x+d for x, d in zip(positions[a], delta)]
                if b in seen:
                    if not all(isclose(x, y, rel_tol=0, abs_tol=1e-9*max(state.cell.lengths)) for x, y in zip(positions[b], candidate)):
                        raise ValueError('This molecule winds through a periodic cell. Replicate its network topology explicitly in the full editor.')
                else:
                    positions[b] = candidate; seen.add(b); stack.append(b)
    return positions


def edit(ws, path, text, operation, options, convention=None):
    if not isinstance(options, dict):
        raise ValueError('Editor options must be an object')
    data = document(text)
    report = ''
    if operation in ('materialize', 'assign', 'delete', 'replicate', 'vacuum'):
        data, run = inline(ws, path, text)
        count = len(run.state.positions)
        if operation == 'materialize':
            report = 'Imported state and supported interactions are now explicit in the draft.'
        elif operation == 'assign':
            rows = selected(options, count, allow_all=True)
            for name, source in [('types', 'type'), ('masses', 'mass'), ('charges', 'charge')]:
                if source not in options:
                    continue
                value = options[source]
                if source == 'type':
                    _integer(value, 'Particle type')
                elif source == 'mass':
                    _number(value, 'Mass')
                else:
                    _number(value, 'Charge', minimum=-float('inf'), strict=False)
                current = list(getattr(run.state, name))
                for row in rows:
                    current[row] = value
                data[name] = current
            report = 'Updated '+str(len(rows))+' atom rows.'
        else:
            safe_structure(data)
            if operation == 'delete':
                removed = set(selected(options, count))
                keep = [i for i in range(count) if i not in removed]
                if not keep:
                    raise ValueError('Keep at least one atom in the structure')
                for name in POINT_FIELDS:
                    if name in data and isinstance(data[name], list):
                        data[name] = [data[name][i] for i in keep]
                dropped = remap_topology(data, [{old: new for new, old in enumerate(keep)}])
                report = 'Deleted '+str(len(removed))+' atoms and '+str(dropped)+' topology rows touching them; surviving rows were renumbered.'
            elif operation == 'replicate':
                cell = run.state.cell
                if cell is None:
                    raise ValueError('Replication requires a simulation cell')
                repeats = options.get('repeats', [])
                if not isinstance(repeats, list) or len(repeats) != 3:
                    raise ValueError('Supply X, Y and Z repeat counts')
                repeats = [_integer(n, 'Repeat count') for n in repeats]
                copies = repeats[0]*repeats[1]*repeats[2]
                if count*copies > MAX_PARTICLES:
                    raise ValueError('Replicated structures support at most 10000 atoms')
                positions = unwrap_molecules(data, run.state)
                shifts = [cell.cartesian(p) for p in product(*(range(n) for n in repeats))]
                data['positions'] = [[x+s for x, s in zip(p, shift)] for shift in shifts for p in positions]
                for name in POINT_FIELDS[1:]:
                    if name in data and isinstance(data[name], list):
                        data[name] = data[name]*copies
                lx, ly, lz = cell.lengths; xy, xz, yz = cell.tilts
                data.update(box=[lx*repeats[0], ly*repeats[1], lz*repeats[2]],
                            tilts=[xy*repeats[1], xz*repeats[2], yz*repeats[2]])
                remap_topology(data, [{i: i+c*count for i in range(count)} for c in range(copies)])
                report = 'Created '+str(copies)+' copies with replicated topology and unchanged per-atom velocities.'
            elif operation == 'vacuum':
                cell = run.state.cell
                if cell is None or any(cell.tilts):
                    raise ValueError('The surface tool requires an orthogonal cell; edit tilted surfaces in the full editor')
                axis = options.get('axis')
                if type(axis) is not int or axis not in (0, 1, 2):
                    raise ValueError('Choose X, Y or Z for the surface normal')
                padding = _number(options.get('padding'), 'Total vacuum thickness')
                molecular = any(s['style'] in TOPOLOGY for s in entries(data)) or any(
                    item.get('constraints') for item in [data, *data.get('stages', [])])
                data['positions'] = unwrap_molecules(data, run.state) if molecular else [list(p) for p in run.state.positions]
                if not molecular and cell.periodic[axis]:
                    for p in data['positions']:
                        p[axis] %= cell.lengths[axis]
                for p in data['positions']:
                    p[axis] += padding/2
                data['box'] = list(cell.lengths); data['box'][axis] += padding
                data['periodic'] = list(cell.periodic); data['periodic'][axis] = False
                report = 'Added half the vacuum on each side and opened the chosen boundary. In-plane cell directions are unchanged.'
    elif operation == 'interaction':
        specs = entries(data)
        action = options.get('action', 'add')
        if action not in ('add', 'replace', 'remove'):
            raise ValueError('Choose add, replace or remove interaction')
        index = options.get('index')
        if action != 'add' and (type(index) is not int or not 0 <= index < len(specs)):
            raise ValueError('Choose an existing interaction row')
        if action == 'remove':
            specs.pop(index)
        else:
            spec = options.get('spec')
            if not isinstance(spec, dict) or spec.get('style') not in SAFE_STYLES:
                raise ValueError('Choose a supported guided interaction; other models remain available in the full editor')
            if action == 'add':
                specs.append(deepcopy(spec))
            else:
                # Preserve fields not exposed by the form when editing the same model.
                specs[index] = dict(specs[index], **spec) if isinstance(specs[index], dict) and specs[index].get('style') == spec['style'] else deepcopy(spec)
        data['potentials'] = specs
        report = 'Interaction list updated. Other interactions and run settings are preserved.'
    elif operation == 'dynamics':
        if data.get('stages'):
            raise ValueError('This run has stages. Edit the stage table or explicitly switch to a single-stage run.')
        data = controls(options, data)
        report = 'Single-stage dynamics updated.'
    elif operation == 'stages':
        rows = options.get('stages')
        if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
            raise ValueError('Supply one to fifty stages')
        if any(not isinstance(row, dict) for row in rows):
            raise ValueError('Each stage must be an object')
        stages = []
        previous_stages = data.get('stages', [])
        if not isinstance(previous_stages, list) or any(not isinstance(s, dict) for s in previous_stages):
            raise ValueError('Existing stage entries must be objects; correct them in the full editor')
        old = {s.get('name'): s for s in previous_stages}
        for row in rows:
            name = row.get('name')
            if not isinstance(name, str) or not name.strip():
                raise ValueError('Each stage needs a name')
            previous = old.get(name, {})
            kind = row.get('kind', 'minimize' if previous.get('minimize') else 'dynamics')
            if kind == 'minimize':
                stage = deepcopy(previous)
                for key in ('nvt', 'npt', 'thermostat'):
                    stage.pop(key, None)
                stage.update(name=name, steps=0, minimize=dict(stage.get('minimize', {}), **row.get('settings', {})))
            elif kind == 'dynamics':
                stage = dict(controls(row, previous), name=name)
                stage.pop('minimize', None)
            else:
                raise ValueError('Choose a dynamics or minimization stage')
            stages.append(stage)
        for name in ('steps', 'nvt', 'npt', 'thermostat', 'minimize'):
            data.pop(name, None)
        data['stages'] = stages
        report = 'Stages updated; each stage keeps its own time and temperature/pressure controls.'
    elif operation == 'single':
        data.pop('stages', None)
        data = controls(options, data)
        report = 'Switched explicitly to single-stage dynamics.'
    elif operation == 'minimize':
        if data.get('stages'):
            raise ValueError('For a staged run, edit minimization stages in the full editor')
        if options.get('enabled'):
            settings = options.get('settings', {})
            data['minimize'] = dict(data.get('minimize', {}), **settings)
        else:
            data.pop('minimize', None)
        report = 'Minimization settings updated.'
    else:
        raise ValueError('Unknown editor operation')
    output = encoded(data)
    preview = inspect(ws, path, output, convention)
    return dict(document=output, preview=preview, report=report)
