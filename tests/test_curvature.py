"""Scientific reader controls use explicit synthetic eight-parent intervals."""

from copy import deepcopy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from matterweave_gui.curvature import export_csv, load_analysis


def interval(mean=70., width=.1):
    return dict(mean=mean, lower=mean-width, upper=mean+width, n=8, degrees=7)


def report():
    hs = [.0003, .0001, .00003]; widths = [.001, .003, .01]
    conditions = []
    for model in ('u3', 'mishin'):
        for corner, (target, reference) in zip('ABCD', ((300, 300), (600, 300), (600, 600), (300, 600))):
            estimate = dict(affine=interval(77), total=interval(), green_total=interval(71))
            conditions.append(dict(condition=dict(name=model+corner, model=model, particles=864,
                target=target, reference_temperature=reference, corner=corner),
                sampling=dict(window_ps=[64, 160], parents=8, curvature_observations_per_parent=48, virial_observations_per_parent=480),
                estimators=dict(energy={str(h): deepcopy(estimate) for h in hs}, virial={str(h): deepcopy(estimate) for h in hs},
                    shell={str(w): dict(deepcopy(estimate), boundary=interval(-.3)) for w in widths}),
                strain={engine: dict(cauchy=interval(), second_piola=interval(71)) for engine in ('native', 'lammps')},
                checks=[dict(name='Synthetic paired difference '+str(i), estimate=interval(0., .1), margin_GPa=.2, within_margin=True) for i in range(6)],
                declared_protocol_diagnostic_passed=True, cross_route_diagnostic_passed=True))
    return dict(schema='matterweave-copper-ensemble-v1', conditions=conditions,
        analysis_protocol=dict(primary_increment=.0001, primary_shell_halfwidth_A=.003, energy_increments=hs,
                               shell_halfwidths_A=widths, diagnostic_margin_GPa=.2))


class Curvature(TestCase):
    def read(self, value):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'analysis.json'; path.write_text(json.dumps(value))
            return load_analysis(path)

    def test_export_retains_reference_bands_without_fictitious_parameters(self):
        entry = self.read(report())[0]
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'curve.csv'; export_csv(entry, 'Shear vs increment', path)
            self.assertNotIn(b'\r', path.read_bytes())
            with path.open() as stream:
                rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 15)
        refs = [r for r in rows if r['kind'] == 'reference']
        self.assertEqual(len(refs), 3)
        self.assertTrue(all(r['parameter'] == r['parameter_unit'] == '' for r in refs))
        self.assertTrue(all(r['source_sha256'] == entry['source_sha256'] for r in rows))
        self.assertEqual(rows[0]['lower_GPa'], '69.9')
        self.assertIn('uncalibrated', rows[0]['uncertainty'])
        self.assertEqual(rows[-1]['kind'], 'diagnostic')
        self.assertEqual(rows[-1]['diagnostic_margin_GPa'], '0.2')
        self.assertEqual(rows[-1]['within_margin'], 'True')
        self.assertEqual(entry['modes']['Shear vs shell width']['parameter_unit'], 'angstrom')

    def test_inconclusive_difference_is_displayable_but_false_pass_is_rejected(self):
        value = report(); condition = value['conditions'][0]
        condition['checks'][0].update(estimate=interval(0., .21), within_margin=False)
        condition.update(declared_protocol_diagnostic_passed=False, cross_route_diagnostic_passed=False)
        self.assertFalse(self.read(value)[0]['checks'][0]['within_margin'])
        condition['checks'][0]['within_margin'] = True
        with self.assertRaisesRegex(ValueError, 'whole recorded interval'):
            self.read(value)

    def test_missing_parents_nonfinite_bounds_and_incomplete_corners_are_rejected(self):
        for field, replacement in (('n', 7), ('lower', 80.), ('mean', float('nan'))):
            value = report(); value['conditions'][0]['estimators']['energy']['0.0001']['total'][field] = replacement
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.read(value)
        value = report(); value['conditions'].pop()
        with self.assertRaisesRegex(ValueError, 'eight model/corner'):
            self.read(value)
        value = report(); value['conditions'][0]['checks'][0]['margin_GPa'] = 1.
        with self.assertRaisesRegex(ValueError, 'margin differs'):
            self.read(value)

    def test_old_single_increment_does_not_invent_a_source_fluctuation_curve(self):
        value = dict(schema='matterweave-copper-response-v1', conditions=[dict(
            condition=dict(name='synthetic-earlier', model='u3', target=300),
            fluctuation={key: interval() for key in ('born', 'total', 'green_total')},
            engines=dict(native={}, lammps={}))])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp); path = folder/'analysis.json'; path.write_text(json.dumps(value))
            with self.assertRaises(FileNotFoundError):
                load_analysis(path)
            (folder/'protocol.json').write_text(json.dumps(dict(born_increment=.0001, conditions=[value['conditions'][0]['condition']])))
            entry = load_analysis(path)[0]
            protocol = json.loads((folder/'protocol.json').read_text()); protocol['born_increment'] = .0003
            (folder/'protocol.json').write_text(json.dumps(protocol)); changed = load_analysis(path)[0]
        mode = entry['modes']['Shear vs increment']
        self.assertEqual(len(mode['curves'][0]['points']), 1)
        self.assertEqual(mode['references'], [])
        self.assertIn('convergence is not established', entry['note'])
        self.assertEqual(entry['source_sha256'], changed['source_sha256'])
        self.assertNotEqual(entry['definition_sha256'], changed['definition_sha256'])
        self.assertEqual(changed['modes']['Shear vs increment']['curves'][0]['points'][0]['parameter'], .0003)
