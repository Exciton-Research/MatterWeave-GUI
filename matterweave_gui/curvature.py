"""Read saved curvature estimates and export their recorded uncertainty."""

import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from .science import _interval

UNCERTAINTY = ('Pointwise 95% Student intervals across eight parents (7 degrees of freedom). '
               'Coverage is uncalibrated; estimates are conditional on the recorded window, '
               'increment and shell width. These diagnostics do not certify equilibration.')


def interval(value):
    if not isinstance(value, dict) or value.get('n') != 8 or value.get('degrees') != 7:
        raise ValueError('Recorded eight-parent intervals with 7 degrees of freedom are required')
    return _interval(value)


def positive(value):
    if isinstance(value, bool):
        raise ValueError('Increments and shell widths must be positive and finite')
    value = float(value)
    if not isfinite(value) or value <= 0:
        raise ValueError('Increments and shell widths must be positive and finite')
    return value


def series(label, records, field):
    points = [dict(parameter=positive(key), **interval(row[field])) for key, row in records.items()]
    points.sort(key=lambda point: point['parameter'])
    if not points or len({p['parameter'] for p in points}) != len(points):
        raise ValueError('A curve needs distinct recorded parameter values')
    return dict(label=label, points=points)


def reference(label, value):
    return dict(label=label, **interval(value))


def _new(condition, protocol):
    meta = condition['condition']
    expected = {'A': (300, 300), 'B': (600, 300), 'C': (600, 600), 'D': (300, 600)}
    if meta['particles'] != 864 or expected.get(meta['corner']) != (meta['target'], meta['reference_temperature']):
        raise ValueError('The recorded four-corner geometry differs from this confirmation')
    sampling = condition['sampling']
    if sampling['window_ps'] != [64, 160] or sampling['parents'] != 8 or sampling['curvature_observations_per_parent'] != 48 or sampling['virial_observations_per_parent'] != 480:
        raise ValueError('The complete common-window sampling definition is required')
    label = (f"{meta['model']} | N={meta['particles']} | {meta['corner']} | "
             f"T={meta['target']} K | reference {meta['reference_temperature']} K")
    estimates = condition['estimators']
    h = str(protocol['primary_increment']); width = str(protocol['primary_shell_halfwidth_A'])
    increments = sorted(positive(x) for x in protocol['energy_increments'])
    widths = sorted(positive(x) for x in protocol['shell_halfwidths_A'])
    for route in ('energy', 'virial', 'shell'):
        if sorted(positive(x) for x in estimates[route]) != (widths if route == 'shell' else increments):
            raise ValueError('Every declared increment and shell width must be retained')
    checks = []
    for record in condition['checks']:
        value = interval(record['estimate']); margin = positive(record['margin_GPa'])
        if margin != protocol['diagnostic_margin_GPa']:
            raise ValueError('The numerical margin differs from the recorded protocol')
        decision = value['lower'] >= -margin and value['upper'] <= margin
        if type(record['within_margin']) is not bool or record['within_margin'] != decision:
            raise ValueError('Diagnostic decision must use the whole recorded interval')
        checks.append(dict(name=record['name'], margin=margin, within_margin=decision, **value))
    if len(checks) != 6 or condition['declared_protocol_diagnostic_passed'] != all(c['within_margin'] for c in checks[:5]) or condition['cross_route_diagnostic_passed'] != all(c['within_margin'] for c in checks):
        raise ValueError('All six recorded diagnostic decisions are required')
    strain = condition['strain']
    def refs(quantity):
        return [reference(name, strain[engine][quantity]) for engine, name in
                (('native', 'MatterWeave finite strain'), ('lammps', 'LAMMPS finite strain'))]
    modes = {}
    for title, field, quantity in (('Shear vs increment', 'total', 'cauchy'),
                                    ('Green shear vs increment', 'green_total', 'second_piola'),
                                    ('Affine term vs increment', 'affine', None)):
        modes[title] = dict(xlabel='Shear increment h (dimensionless)', parameter_unit='dimensionless',
            curves=[series('Energy difference', estimates['energy'], field),
                    series('Virial difference', estimates['virial'], field)],
            references=(refs(quantity) if quantity else []) +
                [reference('Analytic + primary cutoff shell', estimates['shell'][width][field])])
    modes['Shear vs shell width'] = dict(xlabel='Cutoff shell half width (angstrom)', parameter_unit='angstrom',
        curves=[series('Analytic + cutoff shell', estimates['shell'], 'total')],
        references=refs('cauchy') + [reference('Energy at primary h', estimates['energy'][h]['total']),
                                   reference('Virial at primary h', estimates['virial'][h]['total'])])
    modes['Cutoff boundary vs shell width'] = dict(xlabel='Cutoff shell half width (angstrom)', parameter_unit='angstrom',
        curves=[series('Cutoff boundary contribution', estimates['shell'], 'boundary')], references=[])
    return dict(label=label, name=meta['name'], modes=modes, checks=checks,
        note='Complete common [64,160) ps window. Curvature curves use MatterWeave configurations; '
             'LAMMPS bands are finite-strain MD, not source fluctuation curves. '
             'Within margin requires the whole paired interval inside the declared bounds. ' + UNCERTAINTY)


def _old(condition, protocol):
    meta = condition['condition']
    if meta not in protocol['conditions']:
        raise ValueError('The condition differs from its adjacent protocol')
    h = positive(protocol['born_increment']); value = condition['fluctuation']
    modes = {}
    for title, field, quantity in (('Shear vs increment', 'total', 'C44'),
                                    ('Green shear vs increment', 'green_total', 'G_S'),
                                    ('Affine term vs increment', 'born', None)):
        refs = []
        if quantity and quantity in condition['engines']['native']:
            refs = [reference(name+' finite strain [64,160) ps', condition['engines'][engine][quantity]['profiles']['long']['estimate'])
                    for engine, name in (('native', 'MatterWeave'), ('lammps', 'LAMMPS'))]
        elif quantity == 'C44' and 'previous_strain_reference' in value:
            earlier = value['previous_strain_reference']
            refs = [reference('Earlier MatterWeave strain '+str(earlier['window_ps'])+' ps', earlier['estimate'])]
        modes[title] = dict(xlabel='Shear increment h (dimensionless)', parameter_unit='dimensionless',
            curves=[dict(label='Recorded energy difference', points=[dict(parameter=h, **interval(value[field]))])], references=refs)
    return dict(label=meta['name']+' | earlier study',
        name=meta['name'], modes=modes, checks=[], note='Earlier study: only one recorded increment; '
        'convergence is not established. Curvature window [64,160) ps; any earlier strain window is labeled separately. '+UNCERTAINTY)


def load_analysis(path):
    path = Path(path); payload = path.read_bytes(); report = json.loads(payload)
    schema = report.get('schema')
    if schema == 'matterweave-copper-ensemble-v1':
        protocol = report['analysis_protocol']; entries = [_new(c, protocol) for c in report['conditions']]
        definition = json.dumps(protocol, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')
        definition_kind = 'Canonical embedded analysis protocol (sorted compact JSON)'
        if len(entries) != 8:
            raise ValueError('The fresh confirmation requires all eight model/corner conditions')
        identities = {(c['condition']['model'], c['condition']['corner']) for c in report['conditions']}
        if identities != {(model, corner) for model in ('u3', 'mishin') for corner in 'ABCD'}:
            raise ValueError('Both complete model/corner sets are required')
    elif schema == 'matterweave-copper-response-v1':
        definition = path.with_name('protocol.json').read_bytes(); protocol = json.loads(definition)
        definition_kind = 'Adjacent original protocol.json bytes'
        entries = [_old(c, protocol) for c in report['conditions']]
    else:
        raise ValueError('Choose a copper ensemble or response analysis.json')
    if not entries or len({e['label'] for e in entries}) != len(entries):
        raise ValueError('Recorded conditions must be distinct and nonempty')
    for entry in entries:
        entry.update(source_sha256=sha256(payload).hexdigest(), source_path=str(path.resolve()), schema=schema,
                     definition_sha256=sha256(definition).hexdigest(), definition_kind=definition_kind)
    return entries


def export_csv(entry, mode, path):
    view = entry['modes'][mode]
    with Path(path).open('w', newline='', encoding='utf-8') as stream:
        fields = ('source_sha256', 'definition_sha256', 'definition_kind', 'condition', 'mode', 'kind', 'estimator', 'parameter', 'parameter_unit',
                  'mean_GPa', 'lower_GPa', 'upper_GPa', 'parents', 'degrees', 'diagnostic_margin_GPa',
                  'within_margin', 'uncertainty')
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n'); writer.writeheader()
        for kind, groups in (('curve', view['curves']), ('reference', view['references'])):
            for group in groups:
                for value in group['points'] if kind == 'curve' else [group]:
                    writer.writerow(dict(source_sha256=entry['source_sha256'], definition_sha256=entry['definition_sha256'],
                        definition_kind=entry['definition_kind'], condition=entry['label'], mode=mode,
                        kind=kind, estimator=group['label'], parameter=value.get('parameter', ''),
                        parameter_unit=view['parameter_unit'] if kind == 'curve' else '', mean_GPa=value['mean'],
                        lower_GPa=value['lower'], upper_GPa=value['upper'], parents=8, degrees=7, uncertainty=entry['note']))
        for value in entry['checks']:
            writer.writerow(dict(source_sha256=entry['source_sha256'], definition_sha256=entry['definition_sha256'],
                definition_kind=entry['definition_kind'], condition=entry['label'], mode=mode,
                kind='diagnostic', estimator=value['name'], mean_GPa=value['mean'], lower_GPa=value['lower'],
                upper_GPa=value['upper'], parents=8, degrees=7, diagnostic_margin_GPa=value['margin'],
                within_margin=value['within_margin'], uncertainty=entry['note']))


def export_figure(entry, mode, path):
    """Use the optional plotting extra; importing the reader needs no Matplotlib."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    view = entry['modes'][mode]; figure = Figure(figsize=(8.6, 6.2), layout='constrained'); FigureCanvasAgg(figure)
    ax = figure.subplots()
    for curve in view['curves']:
        points = curve['points']
        ax.errorbar([p['parameter'] for p in points], [p['mean'] for p in points],
            yerr=[[p['mean']-p['lower'] for p in points], [p['upper']-p['mean'] for p in points]],
            marker='o', capsize=3, label=curve['label'])
    for value in view['references']:
        line = ax.axhline(value['mean'], linestyle='--', label=value['label'])
        ax.axhspan(value['lower'], value['upper'], color=line.get_color(), alpha=.12)
    ax.set(xscale='log', xlabel=view['xlabel'], ylabel='GPa', title=entry['label']+'\n'+mode)
    ax.legend(fontsize=8); ax.grid(alpha=.18)
    figure.supxlabel('Pointwise 95% intervals; coverage uncalibrated.\nSource SHA256: '+entry['source_sha256'], fontsize=7)
    suffix = Path(path).suffix.lower()
    if suffix not in ('.png', '.pdf', '.svg'):
        raise ValueError('Choose a PNG, PDF or SVG figure')
    provenance = (' Source SHA256: '+entry['source_sha256']+' Definition SHA256: '+entry['definition_sha256']+
                  ' ('+entry['definition_kind']+')')
    metadata = {'Title': entry['label'], 'Subject': entry['note']+provenance, 'Keywords': entry['source_sha256']} if suffix == '.pdf' else {'Description': entry['note']+provenance}
    figure.savefig(path, dpi=180, metadata=metadata)
