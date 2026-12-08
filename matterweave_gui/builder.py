"""Create and inspect run files without changing an existing input or result."""

import json
import os
from itertools import product
from math import isfinite, sqrt
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile

from .trajectory import Snapshot

MAX_DOCUMENT = 2 * 1024 * 1024
MAX_PARTICLES = 10000
FILE_FIELDS = {'file', 'template_file', 'parameter_file', 'control_file',
               'gaussian_file', 'library_file'}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON field: ' + key)
        result[key] = value
    return result


def _constant(value):
    raise ValueError('Use finite numbers instead of ' + value)


def document(text):
    if not isinstance(text, str) or len(text.encode('utf-8')) > MAX_DOCUMENT:
        raise ValueError('Run files must contain at most 2 MiB of JSON')
    try:
        value = json.loads(text, object_pairs_hook=_unique, parse_constant=_constant)
    except RecursionError as error:
        raise ValueError('Run file nesting is too deep') from error
    if not isinstance(value, dict):
        raise ValueError('A run file must be a JSON object')
    return value


def _number(value, name, minimum=0, strict=True):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(name + ' must be a finite number')
    if value < minimum or (strict and value == minimum):
        raise ValueError(name + (' must be greater than ' if strict else ' must be at least ') + str(minimum))
    return value


def _integer(value, name, minimum=1):
    if type(value) is not int or not minimum <= value <= 1000000000:
        raise ValueError(name + ' must be a whole number from ' + str(minimum) + ' to 1000000000')
    return value


def lattice(spec):
    """Reduced-unit crystal and zero-momentum, temperature-scaled velocities."""
    bases = {'sc': ((0, 0, 0),), 'bcc': ((0, 0, 0), (.5, .5, .5)),
             'fcc': ((0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0))}
    kind = spec.get('lattice', 'fcc')
    if kind not in bases:
        raise ValueError('Choose sc, bcc or fcc for the lattice')
    repeats = spec.get('repeats', [3, 3, 3])
    if not isinstance(repeats, list) or len(repeats) != 3:
        raise ValueError('Supply three lattice repeat counts')
    repeats = [_integer(n, 'Repeat count') for n in repeats]
    count = len(bases[kind]) * repeats[0] * repeats[1] * repeats[2]
    if not 2 <= count <= MAX_PARTICLES:
        raise ValueError('The lattice builder supports 2 to 10000 particles')
    spacing = _number(spec.get('spacing', 1.7), 'Lattice constant')
    mass = _number(spec.get('mass', 1), 'Mass')
    temperature = _number(spec.get('temperature', .8), 'Initial temperature', strict=False)
    seed = _integer(spec.get('seed', 2026), 'Random seed')
    rng = Random(seed)
    positions = [[spacing * (i + b) for i, b in zip(cell, basis)]
                 for cell in product(*(range(n) for n in repeats)) for basis in bases[kind]]
    velocities = [[rng.gauss(0, 1) for _ in range(3)] for _ in range(count)]
    mean = [sum(row[axis] for row in velocities) / count for axis in range(3)]
    velocities = [[v - mean[axis] for axis, v in enumerate(row)] for row in velocities]
    # Match the public engine's default T = 2K/(3N), with k_B = 1.
    scale = sqrt(3 * count * temperature / (mass * sum(v*v for row in velocities for v in row)))
    velocities = [[v * scale for v in row] for row in velocities]
    result = dict(version=1, box=[spacing * n for n in repeats], positions=positions,
                  velocities=velocities, masses=mass, potentials={},
                  dt=_number(spec.get('dt', .002), 'Timestep'),
                  steps=_integer(spec.get('steps', 1000), 'Steps', minimum=0))
    model = spec.get('model', 'lj')
    if model == 'lj':
        result['potentials'] = {'lennard_jones': {
            'epsilon': _number(spec.get('epsilon', 1), 'Epsilon'),
            'sigma': _number(spec.get('sigma', 1), 'Sigma'),
            'cutoff': _number(spec.get('cutoff', 2.5), 'Cutoff'), 'skin': .3}}
    elif model != 'free':
        raise ValueError('Choose Lennard-Jones or free particles, then edit JSON for other models')
    ensemble = spec.get('ensemble', 'nve')
    if ensemble in ('nvt', 'npt'):
        settings = dict(temperature=_number(temperature, 'Bath temperature'),
                        tdamp=_number(spec.get('tdamp', .2), 'Temperature damping time'))
        if ensemble == 'npt':
            pressure = spec.get('pressure', 1)
            if type(pressure) not in (int, float) or not isfinite(pressure):
                raise ValueError('Pressure must be finite')
            settings.update(pressure=pressure, pdamp=_number(spec.get('pdamp', 2), 'Pressure damping time'))
        result[ensemble] = settings
    elif ensemble != 'nve':
        raise ValueError('Choose nve, nvt or npt')
    return result


def browse(ws, value='.'):
    folder = ws.path(value)
    if not folder.is_dir():
        raise ValueError('Choose a workspace directory')
    items = []
    for path in sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if path.name.startswith('.') or path.is_symlink():
            continue
        if path.is_dir() or path.suffix.lower() in ('.json', '.data', '.lmp', '.xyz', '.extxyz', '.pdb', '.gro', '.cfg', '.yaml', '.dump', '.dcd'):
            items.append(dict(name=path.name, path=ws.relative(path), directory=path.is_dir()))
        if len(items) >= 500:
            break
    return dict(path=ws.relative(folder), parent=ws.relative(folder.parent) if folder != ws.root else None, items=items)


def _references(ws, value, directory, depth=0, style=None):
    if depth > 64:
        raise ValueError('Run file nesting is too deep')
    if isinstance(value, dict):
        filename = value.get('file')
        if isinstance(filename, str):
            path = ws.path(str(directory / filename))
            if value.get('format') == 'n2p2':
                settings = path/'input.nn' if path.is_dir() else path
                ws.path(str(settings))
                companions = [settings.parent/'scaling.data', *settings.parent.glob('weights.*.data')]
                for companion in companions:
                    if companion.exists():
                        ws.path(str(companion))
            if value.get('style', style) == 'comb3' and 'library_file' not in value:
                library = path.parent/'lib.comb3'
                if library.exists():
                    ws.path(str(library))
        for name, item in value.items():
            if name in FILE_FIELDS and isinstance(item, str):
                ws.path(str(directory / item))
            elif name == 'files' and isinstance(item, list):
                for row in item:
                    if isinstance(row, list) and len(row) >= 2 and isinstance(row[1], str):
                        ws.path(str(directory / row[1]))
            _references(ws, item, directory, depth + 1, style=name)
    elif isinstance(value, list):
        for item in value:
            _references(ws, item, directory, depth + 1)


def _target(ws, value):
    path = ws.path(value, must_exist=False)
    if path.suffix.lower() != '.json':
        raise ValueError('Save the run file with a .json extension')
    return path


def read_draft(ws, value, text):
    from matterweave.runfile import read_run
    path = _target(ws, value)
    data = document(text)
    if isinstance(data.get('positions'), list) and len(data['positions']) > MAX_PARTICLES:
        raise ValueError('Builder previews support at most 10000 particles')
    _references(ws, data, path.parent)
    # Resolve relative imports exactly as the eventual saved input will.
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        # Close before the engine reopens it, including on Windows.
        with NamedTemporaryFile(mode='w', suffix='.json', dir=path.parent,
                                encoding='ascii', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, allow_nan=False)
        try:
            run = read_run(temporary)
            for dependency in run.source_paths:
                ws.path(str(dependency))
        except ValueError as error:
            raise ValueError(str(error).replace(str(temporary), ws.relative(path))) from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    state = run.state
    if len(state.positions) > MAX_PARTICLES:
        raise ValueError('Builder previews support at most 10000 particles')
    return data, run


def inspect(ws, value, text, convention=None):
    from matterweave.protocol import parse_stages
    from .preflight import inspect_run
    data, run = read_draft(ws, value, text)
    state = run.state
    stages = tuple((name, stage.steps) for name, stage in parse_stages(run.protocol)) if run.protocol else ()
    labels = tuple(str(t) for t in state.types) if state.types else ('1',) * len(state.positions)
    snapshot = Snapshot(0, state.positions, labels, state.cell)
    warnings = ['Input validation does not establish stability, equilibration or physical calibration.']
    if not run.potentials:
        warnings.append('No interactions are configured: particles move freely.')
    needs_arrays = bool(run.nvt or run.npt or run.protocol)
    from .session import has_arrays
    if needs_arrays and not has_arrays():
        warnings.append('This run requires NumPy. Install matterweave[arrays] before running.')
    return dict(particles=len(state.positions), steps=sum(s for _, s in stages) if stages else run.steps,
                periodic=state.cell is not None, needs_arrays=needs_arrays, stages=stages,
                warnings=warnings, preflight=inspect_run(run, convention),
                atoms=[dict(row=i, position=p, type=state.types[i], mass=state.masses[i], charge=state.charges[i])
                       for i, p in enumerate(state.positions)],
                frame=dict(generation=0, index=0, step=0,
                    positions=snapshot.visible_positions(), labels=labels, corners=snapshot.corners(),
                    periodic=state.cell.periodic if state.cell else None))


def load(ws, value):
    from .units import annotation
    path = ws.path(value)
    if path.suffix.lower() != '.json' or path.stat().st_size > MAX_DOCUMENT:
        raise ValueError('Choose a JSON run file no larger than 2 MiB')
    text = path.read_text(encoding='utf-8')
    document(text)
    meta = path.with_suffix('.json.units.json')
    convention = 'unspecified'
    if meta.exists():
        meta = ws.path(str(meta))
        if meta.stat().st_size > 4096:
            raise ValueError('Input unit annotation is too large')
        note = json.loads(meta.read_text(encoding='ascii'))
        convention = note['convention']
        annotation(convention)
    return dict(path=ws.relative(path), document=text, convention=convention)


def import_structure(ws, value, source, kind, options):
    path = _target(ws, value)
    source = ws.path(source)
    if kind not in ('lammps_data', 'xyz', 'extxyz', 'pdb', 'gro', 'cfg', 'yaml', 'lammps_dump', 'dcd'):
        raise ValueError('Choose a supported structure format')
    if not isinstance(options, dict) or 'file' in options or 'format' in options:
        raise ValueError('Import options must be an object without file or format fields')
    spec = dict(options, file=os.path.relpath(source, path.parent), format=kind)
    data = dict(version=1, system=spec, potentials={}, dt=.002, steps=1000)
    return dict(document=json.dumps(data, indent=2, allow_nan=False))


def upload(ws, value, content):
    path = ws.path(value, must_exist=False)
    if path.suffix.lower() not in ('.json', '.data', '.lmp', '.xyz', '.extxyz', '.pdb', '.gro', '.cfg', '.yaml', '.dump'):
        raise ValueError('Choose a supported text structure or JSON file')
    if not isinstance(content, str) or len(content.encode('utf-8')) > MAX_DOCUMENT:
        raise ValueError('Uploaded text files must be no larger than 2 MiB')
    if path.exists():
        raise ValueError('This file already exists. Choose a new upload name.')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        stream.write(content)
    return dict(path=ws.relative(path))


def save(ws, value, text, convention=None):
    from .units import annotation
    path = _target(ws, value)
    if path.exists():
        raise ValueError('This file already exists. Choose a new name to keep the original input.')
    result = inspect(ws, value, text, convention)
    if result['preflight']['blocking']:
        problems = [row['message'] for row in result['preflight']['issues'] if row['level'] == 'error']
        raise ValueError('Preflight: ' + ' '.join(problems))
    formatted = json.dumps(document(text), indent=2, allow_nan=False) + '\n'
    if len(formatted.encode('ascii')) > MAX_DOCUMENT:
        # Keep dense, valid documents within the same load/edit size limit.
        formatted = json.dumps(document(text), separators=(',', ':'), allow_nan=False) + '\n'
    if len(formatted.encode('ascii')) > MAX_DOCUMENT:
        raise ValueError('The saved JSON would exceed 2 MiB; reduce the input size')
    note = annotation(convention)
    metadata = path.with_suffix('.json.units.json')
    if note and metadata.exists():
        raise ValueError('Unit metadata already exists for this filename. Choose a new input name.')
    own_input, own_metadata = False, False
    try:
        # Exclusive creation also refuses a file created after validation.
        with path.open('x', encoding='ascii') as stream:
            own_input = True
            stream.write(formatted)
        if note:
            with metadata.open('x', encoding='ascii') as stream:
                own_metadata = True
                json.dump(note, stream, indent=2)
                stream.write('\n')
    except BaseException:
        if own_input:
            path.unlink(missing_ok=True)
        if own_metadata:
            metadata.unlink(missing_ok=True)
        raise
    return dict(path=ws.relative(path), **result)
