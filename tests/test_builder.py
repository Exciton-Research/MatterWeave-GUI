import json
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest import TestCase, skipUnless
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from matterweave_gui.builder import document, lattice
from matterweave_gui.session import has_arrays
from matterweave_gui.webserver import WorkbenchServer


class Lattice(TestCase):
    def test_crystal_geometry_and_temperature_have_analytic_values(self):
        for kind, basis_count in [('sc', 1), ('bcc', 2), ('fcc', 4)]:
            spec = dict(lattice=kind, repeats=[2, 3, 4], spacing=1.7, mass=2, temperature=.6)
            data = lattice(spec)
            count = 24 * basis_count
            self.assertEqual(len(data['positions']), count)
            self.assertEqual(len({tuple(p) for p in data['positions']}), count)
            self.assertEqual(data['box'], [3.4, 5.1, 6.8])
            for axis, edge in enumerate(data['box']):
                self.assertTrue(all(0 <= row[axis] < edge for row in data['positions']))
                self.assertAlmostEqual(sum(row[axis] for row in data['velocities']), 0, places=12)
            mvv = sum(2 * v*v for row in data['velocities'] for v in row)
            self.assertAlmostEqual(mvv / (3 * count), .6, places=12)
            self.assertEqual(data, lattice(spec))
            self.assertNotEqual(data['velocities'], lattice(dict(spec, seed=43))['velocities'])
        fcc = lattice(dict(repeats=[1, 1, 1], spacing=2))
        self.assertEqual(fcc['positions'], [[0, 0, 0], [0, 1, 1], [1, 0, 1], [1, 1, 0]])
        cold = lattice(dict(temperature=0))
        self.assertTrue(all(v == 0 for row in cold['velocities'] for v in row))

    def test_invalid_and_excessive_parameters_are_rejected(self):
        for spec in [dict(repeats=[100, 100, 100]), dict(repeats=[2.5, 2, 2]),
                     dict(lattice='sc', repeats=[1, 1, 1]), dict(repeats=[True, 3, 3]),
                     dict(spacing=0), dict(temperature=-1), dict(mass=float('inf')),
                     dict(seed=0), dict(steps=-1), dict(ensemble='unknown')]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                lattice(spec)
        for text in ['[]', '{"version":1,"version":2}', '{"positions":[NaN]}', '{"x":Infinity}']:
            with self.assertRaises(ValueError):
                document(text)


class Builder(TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.server = WorkbenchServer(self.root)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(self, route, body=None, token=True, origin=None):
        headers = {'X-Workbench-Token': self.server.token} if token else {}
        if origin:
            headers['Origin'] = origin
        data = json.dumps(body).encode() if body is not None else None
        with urlopen(Request(self.server.origin + '/api/' + route, data=data, headers=headers), timeout=30) as response:
            return json.loads(response.read())

    def rejected(self, route, body=None, **options):
        with self.assertRaises(HTTPError) as caught:
            self.request(route, body, **options)
        error = caught.exception
        message = json.loads(error.read())['error']
        code = error.code
        error.close()
        return code, message

    def test_save_copy_preserves_complete_input_and_refuses_overwrite(self):
        text = self.request('builder/lattice', dict(steps=20))['document']
        result = self.request('builder/preview', dict(path='inputs/my.json', document=text))
        self.assertEqual(result['particles'], 108)
        self.assertEqual(len(result['frame']['corners']), 8)
        self.assertFalse((self.root/'inputs/my.json').exists())
        self.assertEqual(list((self.root/'inputs').iterdir()), [])
        saved = self.request('builder/save', dict(path='inputs/my.json', document=text))
        original = (self.root/'inputs/my.json').read_bytes()
        loaded = self.request('builder/load', dict(path=saved['path']))
        self.assertEqual(json.loads(loaded['document']), json.loads(text))
        self.request('builder/save', dict(path='inputs/my-copy.json', document=loaded['document']))
        code, message = self.rejected('builder/save', dict(path=saved['path'], document=text))
        self.assertEqual(code, 400)
        self.assertIn('already exists', message)
        self.assertEqual((self.root/'inputs/my.json').read_bytes(), original)
        self.assertEqual((self.root/'inputs/my-copy.json').read_bytes(), original)

    def test_import_upload_preview_and_relative_paths(self):
        content = '2\nMy two atoms\nAr 0 0 0\nAr 1.4 0 0\n'
        self.request('builder/upload', dict(path='structures/argon.xyz', content=content))
        draft = self.request('builder/import', dict(path='inputs/custom.json', source='structures/argon.xyz',
            format='xyz', options=dict(mass_by_element=[['Ar', 39.948]])))['document']
        self.assertEqual(json.loads(draft)['system']['file'], '../structures/argon.xyz')
        saved = self.request('builder/save', dict(path='inputs/custom.json', document=draft))
        self.assertEqual(saved['particles'], 2)
        self.assertFalse(saved['periodic'])
        self.assertEqual(saved['frame']['positions'], [[0, 0, 0], [1.4, 0, 0]])
        self.assertTrue(any('freely' in w for w in saved['warnings']))
        items = self.request('builder/browse?path=structures')['items']
        self.assertEqual([item['path'] for item in items], ['structures/argon.xyz'])
        code, _ = self.rejected('builder/upload', dict(path='structures/argon.xyz', content='changed'))
        self.assertEqual(code, 400)
        self.assertEqual((self.root/'structures/argon.xyz').read_text(), content)
        # A new destination must revalidate its relative dependency paths.
        code, _ = self.rejected('builder/preview', dict(path='other/deeper/run.json', document=draft))
        self.assertEqual(code, 400)

    def test_advanced_fields_and_stages_are_retained(self):
        data = lattice(dict(steps=0))
        del data['steps']
        data['types'] = [2] * len(data['positions'])
        data['charges'] = [.2] * len(data['positions'])
        data['stages'] = [dict(name='hold', steps=3, dt=.001, nvt=dict(temperature=.8, tdamp=.2)),
                          dict(name='sample', steps=4, dt=.002)]
        data['potentials'] = []
        text = json.dumps(data)
        result = self.request('builder/save', dict(path='staged.json', document=text))
        self.assertEqual(result['steps'], 7)
        self.assertEqual(result['stages'], [['hold', 3], ['sample', 4]])
        self.assertEqual(result['frame']['labels'], ['2'] * result['particles'])
        self.assertEqual(json.loads((self.root/'staged.json').read_text()), data)

    def test_invalid_inputs_workspace_boundaries_and_authorization(self):
        valid = json.dumps(lattice({}))
        for path in ['../escape.json', '/tmp/escaped-builder.json', 'wrong.txt']:
            self.assertEqual(self.rejected('builder/save', dict(path=path, document=valid))[0], 400)
        with TemporaryDirectory() as outside:
            (self.root/'escaped').symlink_to(outside, target_is_directory=True)
            self.assertEqual(self.rejected('builder/upload', dict(path='escaped/file.xyz', content='test'))[0], 400)
            data = json.loads(valid)
            data['system'] = dict(file=str(Path(outside)/'private.xyz'), format='xyz')
            self.assertEqual(self.rejected('builder/preview', dict(path='bad.json', document=json.dumps(data)))[0], 400)
            self.assertFalse(list(Path(outside).iterdir()))
        for bad in ['{"version":1,"positions":[]}', 'not json', '{"version":1,"version":2}']:
            self.assertEqual(self.rejected('builder/save', dict(path='invalid.json', document=bad))[0], 400)
        self.assertFalse((self.root/'invalid.json').exists())
        for route, payload in [('builder/save', dict(path='secret.json', document=valid)),
                               ('builder/upload', dict(path='secret.xyz', content='test'))]:
            self.assertEqual(self.rejected(route, payload, token=False)[0], 403)
            self.assertEqual(self.rejected(route, payload, origin='https://outside.example')[0], 403)
        self.assertEqual(self.rejected('builder/upload', dict(path='bad.py', content='test'))[0], 400)

    def test_large_drafts_and_limits_do_not_bypass_validation(self):
        text = self.request('builder/lattice', dict(lattice='sc', repeats=[10, 10, 10], model='free'))['document']
        self.assertGreater(len(text), 65536)
        result = self.request('builder/preview', dict(path='larger.json', document=text))
        self.assertEqual(result['particles'], 1000)
        self.assertEqual(self.rejected('builder/format', dict(document='{"version":1,"version":2}'))[0], 400)
        oversize = ' ' * (2 * 1024 * 1024 + 1)
        self.assertEqual(self.rejected('builder/save', dict(path='oversize.json', document=oversize))[0], 400)
        self.assertFalse((self.root/'oversize.json').exists())
        before = json.loads(text)
        before['positions'] *= 11
        self.assertEqual(self.rejected('builder/preview', dict(path='many.json', document=json.dumps(before)))[0], 400)

    @skipUnless(has_arrays(), 'NVT and NPT need NumPy')
    def test_staged_playback_and_resume_retain_all_source_boundary_frames(self):
        draft = json.loads(self.request('builder/lattice', dict(model='free'))['document'])
        draft.pop('steps')
        draft['stages'] = [dict(name='warm', steps=5, nvt=dict(temperature=.8, tdamp=.2)),
                           dict(name='sample', steps=10)]
        self.request('builder/save', dict(path='staged.json', document=json.dumps(draft), convention='reduced'))
        self.request('start', dict(path='staged.json', output='runs/staged-short', steps=3, record_every=1))
        deadline = monotonic()+60
        while monotonic() < deadline:
            state = self.request('status')
            if not state['active'] and state['status'] in ('completed', 'failed'):
                break
            sleep(.05)
        self.assertEqual(state['status'], 'completed', state['error'])
        checkpoint = self.root/'runs/staged-short/checkpoint.npz'
        original = checkpoint.read_bytes()
        self.request('start', dict(path='runs/staged-short/checkpoint.npz', output='runs/staged-resume', resume=True, steps=8, record_every=1))
        deadline = monotonic()+60
        while monotonic() < deadline:
            state = self.request('status')
            if not state['active'] and state['status'] in ('completed', 'failed'):
                break
            sleep(.05)
        self.assertEqual(state['status'], 'completed', state['error'])
        self.assertIsNone(state['error'])
        self.assertEqual(state['frame_steps'], list(range(3, 12)))
        lines = (self.root/'runs/staged-resume/trajectory-stages.dump').read_text().splitlines()
        raw_steps = [int(lines[i+1]) for i, line in enumerate(lines) if line == 'ITEM: TIMESTEP']
        self.assertEqual(raw_steps.count(5), 2)
        self.assertEqual(checkpoint.read_bytes(), original)
        self.request('open', dict(path='runs/staged-resume'))
        deadline = monotonic()+30
        while monotonic() < deadline:
            state = self.request('status')
            if not state['indexing']:
                break
            sleep(.05)
        self.assertEqual(state['frame_steps'], list(range(3, 12)))
        self.assertIsNone(state['error'])

    @skipUnless(has_arrays(), 'NVT and NPT need NumPy')
    def test_worked_examples_units_and_checkpoint_labels(self):
        catalog = self.request('builder/examples')
        self.assertEqual([row['id'] for row in catalog['examples']], ['fluid', 'copper', 'bonded'])
        for name in ('fluid', 'copper', 'bonded'):
            with self.subTest(name=name):
                path = 'inputs/' + name + '.json'
                draft = self.request('builder/example', dict(path=path, name=name))
                self.assertFalse(draft['preview']['preflight']['blocking'])
                self.request('builder/save', dict(path=path, document=draft['document'], convention=draft['convention']))
                self.request('start', dict(path=path, output='runs/' + name, steps=4, record_every=2))
                deadline = monotonic() + 60
                while monotonic() < deadline:
                    status = self.request('status')
                    if not status['active'] and status['status'] in ('completed', 'failed'):
                        break
                    sleep(.05)
                self.assertEqual(status['status'], 'completed', status['error'])
                self.assertEqual(status['metadata']['unit_convention'], draft['convention'])
                self.assertFalse(status['metadata']['unit_conversion'])
                self.assertEqual(status['frame_steps'], [0, 2, 4])
                if name == 'copper':
                    self.assertEqual(status['metadata']['units']['temperature'], 'k_B*T (eV)')
                    self.assertAlmostEqual(status['samples'][0]['temperature']/8.617343e-5, 300, places=7)
        self.request('start', dict(path='runs/copper/checkpoint.npz', output='runs/copper-resumed', resume=True, steps=2, record_every=1))
        deadline = monotonic() + 60
        while monotonic() < deadline:
            status = self.request('status')
            if not status['active'] and status['status'] in ('completed', 'failed'):
                break
            sleep(.05)
        self.assertEqual(status['status'], 'completed', status['error'])
        self.assertEqual(status['metadata']['unit_convention'], 'ev_angstrom_ps')
        self.assertEqual(status['samples'][-1]['step'], 6)

    @skipUnless(has_arrays(), 'NVT and NPT need NumPy')
    def test_generated_nve_nvt_npt_and_imported_systems_run_in_public_engine(self):
        for ensemble in ['nve', 'nvt', 'npt', 'import']:
            with self.subTest(ensemble=ensemble):
                if ensemble == 'import':
                    self.request('builder/upload', dict(path='atoms.xyz', content='2\ntest\nAr 0 0 0\nAr 1.4 0 0\n'))
                    text = self.request('builder/import', dict(path='inputs/import.json', source='atoms.xyz',
                        format='xyz', options=dict(mass_by_element=[['Ar', 1]])))['document']
                else:
                    text = self.request('builder/lattice', dict(ensemble=ensemble, steps=20))['document']
                path = 'inputs/' + ensemble + '.json'
                self.request('builder/save', dict(path=path, document=text))
                self.request('start', dict(path=path, output='runs/' + ensemble, steps=20, record_every=5))
                deadline = monotonic() + 60
                while monotonic() < deadline:
                    status = self.request('status')
                    if not status['active'] and status['status'] in ('completed', 'failed'):
                        break
                    sleep(.05)
                self.assertEqual(status['status'], 'completed', status['error'])
                self.assertEqual(status['frame_steps'], [0, 5, 10, 15, 20])
                self.assertEqual(status['samples'][-1]['step'], 20)
                self.assertTrue(all(isfinite(row['total']) for row in status['samples']))
                if ensemble != 'import':
                    self.assertAlmostEqual(status['samples'][0]['temperature'], .8, places=10)
