import json
from math import sqrt
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from matterweave import Cell, State, evaluate
from matterweave_gui import builder, editor
from matterweave_gui.preflight import close_pairs
from matterweave_gui.workspace import Workspace


class AdvancedBuilder(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws = Workspace(self.temp.name)
        self.addCleanup(self.ws.close)

    def apply(self, data, operation, options):
        return editor.edit(self.ws, 'inputs/edited.json', json.dumps(data), operation, options, 'reduced')

    def test_selected_properties_preserve_controls_and_other_rows(self):
        data = builder.lattice(dict(ensemble='nvt', steps=11))
        data['nvt']['tchain'] = 3
        before = json.dumps(data)
        changed = self.apply(data, 'assign', dict(rows=[0, 3], type=2, mass=4, charge=-.2))
        after = json.loads(changed['document'])
        self.assertEqual(after['nvt'], data['nvt'])
        self.assertEqual(after['positions'], data['positions'])
        self.assertEqual(after['velocities'], data['velocities'])
        self.assertEqual(after['masses'][:4], [4, 1, 1, 4])
        self.assertEqual(after['types'][:4], [2, 1, 1, 2])
        self.assertEqual(after['charges'][:4], [-.2, 0, 0, -.2])
        self.assertEqual(json.dumps(data), before)
        with self.assertRaises(ValueError):
            self.apply(data, 'assign', dict(rows=[len(data['positions'])], mass=2))

    def test_missing_pair_coefficients_block_save_until_fixed(self):
        data = builder.lattice({})
        data['types'] = [2] + [1]*(len(data['positions'])-1)
        data['potentials'] = [dict(style='lennard_jones_mixture', coefficients=[[1, 1, 1, 1, 2.5]])]
        result = builder.inspect(self.ws, 'inputs/missing.json', json.dumps(data))
        self.assertTrue(result['preflight']['blocking'])
        self.assertIn('missing_pair_coefficients', [i['code'] for i in result['preflight']['issues']])
        with self.assertRaises(ValueError):
            builder.save(self.ws, 'inputs/missing.json', json.dumps(data))
        fixed = self.apply(data, 'interaction', dict(action='replace', index=0,
            spec=dict(style='lennard_jones_mixture', coefficients=[[1, 1, 1, 1, 2.5], [2, 2, .5, 1.1, 2.5]])))
        self.assertFalse(fixed['preview']['preflight']['blocking'])
        self.assertFalse((Path(self.temp.name)/'inputs/missing.json').exists())

    def test_deletion_remaps_molecular_topology_and_atom_properties(self):
        data = dict(version=1, box=[8, 8, 8], positions=[[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]],
            velocities=[[0, 0, 0]]*4, masses=[1, 2, 3, 4], types=[1]*4,
            potentials={'bonds': dict(bonds=[[0, 1], [1, 2], [2, 3]], stiffness=2, length=1),
                        'angles': dict(angles=[[0, 1, 2], [1, 2, 3]], stiffness=1, theta0=2)},
            constraints=dict(bonds=[[2, 3, 1]]), dt=.001, steps=1)
        changed = self.apply(data, 'delete', dict(rows=[1]))
        after = json.loads(changed['document'])
        self.assertEqual(after['positions'], [[0, 0, 0], [2, 0, 0], [3, 0, 0]])
        self.assertEqual(after['masses'], [1, 3, 4])
        self.assertEqual(after['potentials'][0]['bonds'], [[1, 2]])
        self.assertEqual(len(after['potentials']), 1)
        self.assertEqual(after['constraints']['bonds'], [[1, 2, 1]])
        self.assertIn('4 topology rows', changed['report'])
        with self.assertRaises(ValueError):
            self.apply(data, 'delete', dict(rows=[0, 1, 2, 3]))

    def test_replication_unwraps_a_boundary_crossing_molecule(self):
        data = dict(version=1, box=[8, 8, 8], positions=[[7.9, 1, 1], [.9, 1, 1]],
                    masses=[1, 2], potentials={'bonds': dict(bonds=[[0, 1]], stiffness=2, length=1)}, dt=.001, steps=1)
        changed = self.apply(data, 'replicate', dict(repeats=[2, 1, 1]))
        after = json.loads(changed['document'])
        self.assertEqual(after['box'], [16, 8, 8])
        self.assertEqual(after['potentials'][0]['bonds'], [[0, 1], [2, 3]])
        self.assertEqual(after['masses'], [1, 2, 1, 2])
        _, run = builder.read_draft(self.ws, 'inputs/check.json', changed['document'])
        self.assertAlmostEqual(evaluate(run.state, run.potentials).energy, 0, places=13)
        for a, b in [(0, 1), (2, 3)]:
            self.assertAlmostEqual(sqrt(sum(v*v for v in run.state.displacement(a, b))), 1)
        slab = self.apply(data, 'vacuum', dict(axis=0, padding=4))
        _, surface_run = builder.read_draft(self.ws, 'inputs/surface.json', slab['document'])
        self.assertAlmostEqual(evaluate(surface_run.state, surface_run.potentials).energy, 0, places=13)

    def test_triclinic_replication_and_surface_geometry(self):
        data = builder.lattice(dict(model='free', lattice='sc', repeats=[2, 2, 2]))
        data['tilts'] = [.2, .3, .4]
        changed = self.apply(data, 'replicate', dict(repeats=[2, 3, 1]))
        after = json.loads(changed['document'])
        for actual, expected in zip(after['tilts'], [.6, .3, .4]):
            self.assertAlmostEqual(actual, expected, places=14)
        self.assertEqual(len(after['positions']), 48)
        with self.assertRaises(ValueError):
            self.apply(data, 'vacuum', dict(axis=2, padding=4))
        data.pop('tilts')
        slab = self.apply(data, 'vacuum', dict(axis=2, padding=4))
        after = json.loads(slab['document'])
        self.assertEqual(after['periodic'], [True, True, False])
        self.assertEqual(after['box'], [3.4, 3.4, 7.4])
        self.assertEqual(after['positions'][0], [0, 0, 2])

    def test_stages_minimization_and_extra_control_fields_are_preserved(self):
        data = builder.lattice({})
        data['nvt'] = dict(temperature=.8, tdamp=.2, tchain=3)
        updated = self.apply(data, 'dynamics', dict(dt=.001, steps=10, ensemble='nvt', temperature=1.1, tdamp=.3))
        data = json.loads(updated['document'])
        self.assertEqual(data['nvt']['tchain'], 3)
        self.assertEqual(data['nvt']['temperature'], 1.1)
        staged = self.apply(data, 'stages', dict(stages=[dict(name='relax', kind='minimize', settings=dict(ftol=1e-6)),
            dict(name='heat', ensemble='nvt', dt=.001, steps=10, temperature=.9, tdamp=.3),
            dict(name='sample', ensemble='nve', dt=.001, steps=20)]))
        after = json.loads(staged['document'])
        self.assertNotIn('steps', after)
        self.assertNotIn('nvt', after)
        self.assertEqual(staged['preview']['steps'], 30)
        self.assertIn('minimize', after['stages'][0])
        with self.assertRaises(ValueError):
            self.apply(after, 'dynamics', dict(ensemble='nve', dt=.002, steps=5))

    def test_preflight_detects_periodic_overlaps_and_harmonic_bound(self):
        data = builder.lattice({})
        data['positions'][1] = [data['positions'][0][0]+data['box'][0], 0, 0]
        preview = builder.inspect(self.ws, 'inputs/overlap.json', json.dumps(data), 'reduced')
        self.assertTrue(preview['preflight']['blocking'])
        self.assertIn('overlap', [i['code'] for i in preview['preflight']['issues']])
        oscillator = dict(version=1, positions=[[0, 0, 0], [1.2, 0, 0]],
            potentials={'bonds': dict(bonds=[[0, 1]], stiffness=2, length=1)}, dt=1, steps=5)
        check = builder.inspect(self.ws, 'inputs/bond.json', json.dumps(oscillator))
        self.assertIn('harmonic_timestep', [i['code'] for i in check['preflight']['issues']])

    def test_close_pair_bins_match_an_independent_all_pairs_search(self):
        rng = Random(23)
        for cell in [None, Cell((4, 5, 6)), Cell((4, 5, 6), (1.7, .4, -1.2), (True, False, True))]:
            positions = [tuple(rng.uniform(-1, 7) for _ in range(3)) for _ in range(45)]
            state = State(ids=tuple(range(45)), masses=(1,)*45, positions=tuple(positions), velocities=((0, 0, 0),)*45, cell=cell)
            cutoff = .45
            expected = set()
            for i in range(45):
                for j in range(i):
                    d = tuple(a-b for a, b in zip(positions[i], positions[j]))
                    if cell:
                        d = cell.minimum_image(d)
                    if sum(v*v for v in d) < cutoff*cutoff:
                        expected.add((j, i))
            found, _, limited = close_pairs(state, cutoff)
            self.assertFalse(limited)
            self.assertEqual({tuple(p['rows']) for p in found}, expected)

    def test_unit_notes_are_explicit_and_do_not_convert_values(self):
        text = json.dumps(builder.lattice({}))
        saved = builder.save(self.ws, 'inputs/units.json', text, 'ev_angstrom_ps')
        loaded = builder.load(self.ws, saved['path'])
        self.assertEqual(loaded['convention'], 'ev_angstrom_ps')
        self.assertEqual(json.loads(loaded['document']), json.loads(text))
        note = json.loads((Path(self.temp.name)/'inputs/units.json.units.json').read_text())
        self.assertFalse(note['conversion'])
        self.assertEqual(note['units']['temperature'], 'k_B*T (eV)')
        self.assertEqual(note['units']['pressure'], 'eV/angstrom^3')

    def test_contact_display_limit_does_not_hide_later_exact_overlaps(self):
        positions = [[i*.01, 0, 0] for i in range(25)] + [[0, 0, 0]]
        data = dict(version=1, positions=positions, potentials={'lennard_jones': {}}, steps=0)
        result = builder.inspect(self.ws, 'inputs/dense.json', json.dumps(data))
        self.assertTrue(result['preflight']['blocking'])
        self.assertIn('overlap', [row['code'] for row in result['preflight']['issues']])
