"""Browser access to recorded analyses and asynchronous scientific exports."""

import gzip
import json
from math import isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from uuid import uuid4
from weakref import WeakKeyDictionary

from . import curvature
from .results import Measurements, paired_summary, replica_summary, sampling_diagnostics, sampling_caption
from .science import science_entries, filter_cases


_READERS = WeakKeyDictionary()
_READER_LOCK = Lock()


def read_json(workspace, path):
    source = workspace.path(path)
    opener = gzip.open if source.suffix == '.gz' else open
    with opener(source, 'rb') as stream:
        payload = stream.read(32*1024*1024+1)
    if len(payload) > 32*1024*1024:
        raise ValueError('Analysis report exceeds 32 MB')
    result = json.loads(payload)
    if not isinstance(result, dict):
        raise ValueError('Choose a JSON report object')
    return result


def study(workspace, path, filters=None):
    report = read_json(workspace, path)
    cases = report['cases']
    if not isinstance(cases, list) or len(cases) > 10000:
        raise ValueError('Choose a summary with at most 10000 recorded cases')
    if any(not isinstance(row, dict) for row in cases):
        raise ValueError('Each recorded case must be an object')
    records = {str(i): row for i, row in enumerate(cases)}
    return dict(cases=filter_cases(records, filters or {}), protocol=report.get('protocol_sha256'),
                limitations=report.get('limitations', ''), failed=report.get('failed', 0))


def run_data(workspace, folder):
    folder = workspace.path(folder)
    path = workspace.path(str(folder/'energies.csv'), must_exist=False)
    if not path.exists():
        path = workspace.path(str(path)+'.gz')
    signature = (str(path), path.stat().st_mtime_ns, path.stat().st_size)
    with _READER_LOCK:
        cache = _READERS.setdefault(workspace, {})
        measurements = cache.get(signature)
        if measurements is None:
            measurements = Measurements(path, require_total=False)
            if len(cache) >= 8:
                cache.pop(next(iter(cache)))
            cache[signature] = measurements
    metadata = read_json(workspace, str(folder/'run.json')) if (folder/'run.json').exists() else {}
    return measurements, metadata


def sampling(workspace, folder, window):
    measurements, metadata = run_data(workspace, folder)
    record = sampling_diagnostics(measurements, metadata, **window)
    return dict(record=record, caption=sampling_caption(record), metadata=metadata,
                rows=list(measurements.sample().rows))


def browse(workspace, path='.'):
    folder = workspace.path(path)
    if not folder.is_dir():
        raise ValueError('Choose a workspace directory')
    items = []
    for source in sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if source.name.startswith('.') or source.is_symlink():
            continue
        if source.is_dir() or source.name.endswith(('.json', '.json.gz')):
            items.append(dict(name=source.name, path=workspace.relative(source), directory=source.is_dir()))
        if len(items) >= 500:
            break
    return dict(path=workspace.relative(folder), parent=workspace.relative(folder.parent) if folder != workspace.root else None, items=items)


def statistics(workspace, key, start, end, block):
    result = workspace.analysis(key, start, end, block)
    with workspace.lock:
        dt = workspace.metadata.get('dt')
    if type(dt) not in (int, float) or not isfinite(dt) or dt <= 0:
        result['block_standard_error'] = None
    return result


def observation(workspace, folder, step):
    measurements, metadata = run_data(workspace, folder)
    return dict(row=measurements.at_step(step), metadata=metadata)


def comparison(workspace, path, selected, key, window, paired=False):
    report = study(workspace, path)
    if not isinstance(selected, list) or len(set(selected)) != len(selected):
        raise ValueError('Choose distinct recorded cases')
    if not (4 <= len(selected) <= 16 if paired else 2 <= len(selected) <= 8):
        raise ValueError('Choose 4-16 runs for paired comparisons or 2-8 for overlays')
    if paired and not report['protocol']:
        raise ValueError('Paired comparisons require a recorded protocol')
    series, means, records, intervals, axes = [], [], [], [], []
    groups, common, physical_window = {}, None, None
    for identity in selected:
        record = report['cases'][identity]
        if record['status'] != 'completed':
            raise ValueError('Choose completed runs; failed runs remain listed')
        folder = workspace.path(str(workspace.path(path).parent/record['result_directory']))
        data, metadata = run_data(workspace, str(folder))
        units = metadata.get('units', {})
        unit = units.get(key, '') if isinstance(units, dict) else str(units)
        dt, time_unit = metadata.get('dt'), metadata.get('time_unit')
        statistic = data.statistics(key, **(record.get('analysis_window') or window))
        intervals.append((statistic['discard_step'], statistic['end_step'],
                          data.cadence if data.regular else None, statistic['observations'], unit, dt, time_unit))
        axes.append((dt, time_unit)); means.append(statistic['mean']); records.append(record)
        series.append(dict(label=record['name'], rows=list(data.sample().rows)))
        if paired:
            condition = record.get('condition_id')
            if not condition:
                raise ValueError('Paired comparisons require declared conditions')
            specification = (record.get('model'), record.get('particles'), record.get('ensemble'),
                             metadata.get('thermal_dof'), unit, time_unit)
            if any(value is None or value == '' for value in specification):
                raise ValueError('Paired comparisons need model, size, ensemble, thermal count and units')
            if common is not None and specification != common:
                raise ValueError('The selected model, size, ensemble or units differ')
            common = specification
            if type(dt) not in (int, float) or not isfinite(dt) or dt <= 0:
                raise ValueError('A positive recorded timestep is needed')
            if not data.regular or data.cadence is None:
                raise ValueError('Regular observation times are needed')
            physical = (statistic['discard_step']*dt, statistic['end_step']*dt, data.cadence*dt)
            if physical_window is not None and not all(isclose(a, b, rel_tol=1e-12, abs_tol=0.) for a, b in zip(physical, physical_window)):
                raise ValueError('Paired conditions need the same physical window and observation cadence')
            physical_window = physical
            groups.setdefault(condition, []).append((record.get('root_name') or record.get('baseline_case'), statistic['mean']))
    if len({entry[4] for entry in intervals}) != 1:
        raise ValueError('Choose matching units for the selected observable')
    uncertainty = 'Assumes independent parents or replicas; coverage is unverified.'
    if paired:
        if len(groups) != 2:
            raise ValueError('Select exactly two declared conditions')
        first, second = groups
        result = paired_summary(groups[first], groups[second])
        return dict(kind='paired', interval=result, unit=unit, key=key, x_label='Matched parent index', x_scale=1,
                    series=[dict(label=f'{second} - {first}', rows=[dict(step=i+1, **{key:v}) for i,v in enumerate(result['differences'])])],
                    means=means, note=f'B - A: {second} minus {first}. '+uncertainty+' Compares run means; does not compute stiffness.')
    fields = ('family', 'model', 'dt', 'initial_temperature', 'target', 'activation', 'particles', 'ensemble', 'condition_id', 'mode', 'amount')
    conditions = {tuple(row.get(field) for field in fields) for row in records}
    identifiers = [row.get('replica') for row in records]
    eligible = (report['protocol'] and all(row.get('family') != 'material' for row in records) and
                len(conditions) == 1 and len(set(intervals)) == 1 and intervals[0][2] is not None and
                None not in identifiers and len(set(identifiers)) == len(records))
    dt, time_unit = axes[0]
    dynamic = len(set(axes)) == 1 and type(dt) in (int, float) and isfinite(dt) and dt > 0 and time_unit
    return dict(kind='replicas' if eligible else 'overlay', interval=replica_summary(means) if eligible else None,
                series=series, means=means, key=key, unit=unit, x_scale=dt if dynamic else 1,
                x_label=f'Time ({time_unit})' if dynamic else 'Step',
                note=uncertainty if eligible else 'No replica interval: conditions, bounds, cadence or independent replica identifiers do not match.')


def report(workspace, path, kind):
    if kind == 'science':
        return dict(entries=science_entries(read_json(workspace, path)))
    if kind != 'curvature':
        raise ValueError('Choose science or curvature')
    source = workspace.path(path)
    if source.suffix == '.gz':
        # Preserve the reader's byte hashes of the uncompressed analysis and protocol.
        payload = read_json(workspace, path)
        with TemporaryDirectory() as temporary:
            target = Path(temporary)/'analysis.json'
            with gzip.open(source, 'rb') as stream:
                target.write_bytes(stream.read(32*1024*1024+1))
            if payload.get('schema') == 'matterweave-copper-response-v1':
                target.with_name('protocol.json').write_bytes(workspace.path(str(source.parent/'protocol.json')).read_bytes())
            entries = curvature.load_analysis(target)
        for entry in entries:
            entry['source_path'] = str(source)
    else:
        if read_json(workspace, path).get('schema') == 'matterweave-copper-response-v1':
            workspace.path(str(source.parent/'protocol.json'))
        entries = curvature.load_analysis(source)
    return dict(entries=entries)


class Exports:
    """Keep long movie/figure rendering outside HTTP and simulation threads."""
    def __init__(self, workspace):
        self.workspace = workspace
        self.lock = Lock()
        self.tasks = {}

    def status(self, identity):
        with self.lock:
            return dict(self.tasks[identity])

    def start(self, request):
        ws = self.workspace
        target = ws.path(request['destination'], must_exist=False)
        kind = request['kind']
        if kind not in ('movie', 'curvature'):
            raise ValueError('Choose movie or curvature export')
        allowed = ('.mp4',) if kind == 'movie' else ('.csv', '.png', '.pdf', '.svg')
        if target.suffix.lower() not in allowed:
            raise ValueError('Choose MP4 for movies or CSV, PNG, PDF or SVG for curvature')
        if not target.parent.is_dir():
            raise ValueError('Choose an existing output directory')
        # Reserve before scheduling; no existing outputs are overwritten.
        with self.lock:
            if any(t['status'] == 'running' for t in self.tasks.values()):
                raise ValueError('Wait for the current export to finish')
            if len(self.tasks) >= 64:
                self.tasks = {k:v for k,v in self.tasks.items() if v['status'] == 'running'}
            with target.open('xb'):
                pass
            identity = uuid4().hex
            self.tasks[identity] = dict(id=identity, status='running', path=ws.relative(target))
        def render():
            own_receipt = None
            try:
                if kind == 'movie':
                    from .media import export_movie
                    folder = ws.path(request['source'])
                    metadata = read_json(ws, str(folder/'run.json')) if (folder/'run.json').exists() else {}
                    name = metadata.get('trajectory') or next((n for n in ('trajectory.dump', 'trajectory.dump.gz', 'trajectory.xyz', 'trajectory.xyz.gz') if (folder/n).is_file()), None)
                    if not name:
                        raise ValueError('Choose a result with recorded trajectory frames')
                    source = ws.path(str(folder/name))
                    # Render into an owned temporary directory, publish into reserved output.
                    with TemporaryDirectory(dir=target.parent) as tmp:
                        temporary = Path(tmp)/target.name
                        export_movie(source, temporary, dt=metadata.get('dt'), time_unit=metadata.get('time_unit', 'input time units'),
                                     title=metadata.get('video_title', 'MatterWeave | recorded coordinates'))
                        receipt = target.with_suffix('.mp4.json')
                        with receipt.open('xb') as stream:
                            own_receipt = receipt
                            stream.write(temporary.with_suffix('.mp4.json').read_bytes())
                        target.write_bytes(temporary.read_bytes())
                else:
                    entries = report(ws, request['source'], 'curvature')['entries']
                    entry = entries[int(request['entry'])]
                    exporter = curvature.export_csv if target.suffix == '.csv' else curvature.export_figure
                    exporter(entry, request['mode'], target)
                with self.lock:
                    self.tasks[identity]['status'] = 'completed'
            except Exception as exc:
                target.unlink(missing_ok=True)
                if own_receipt is not None:
                    own_receipt.unlink(missing_ok=True)
                with self.lock:
                    self.tasks[identity].update(status='failed', error=str(exc))
        Thread(target=render, daemon=True).start()
        return self.status(identity)
