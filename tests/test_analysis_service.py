"""Browser parity checks for the former desktop scientific workflows."""

import csv
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase, skipUnless
from urllib.error import HTTPError

from matterweave_gui import analysis_service as service
import test_workbench
from test_curvature import report as curvature_report
from test_science import report as science_report


class AnalysisAPI(TestCase):
    setUp = test_workbench.Workbench.setUp
    close = test_workbench.Workbench.close
    request = test_workbench.Workbench.request
    wait = test_workbench.Workbench.wait
    def make_study(self):
        records = []
        for condition, dt in (('A', .002), ('B', .001)):
            for replica in range(2):
                folder = self.root/f'{condition}{replica}'; folder.mkdir()
                value = (1., 10.)[replica]+(2. if condition == 'B' else 0.)
                cadence = round(.05/dt)
                (folder/'energies.csv').write_text('step,total,temperature\n'+''.join(f'{i*cadence},0,{value}\n' for i in range(5)))
                (folder/'run.json').write_text(json.dumps(dict(dt=dt, time_unit='ps', thermal_dof=321, units=dict(temperature='K'))))
                records.append(dict(name=folder.name, status='completed', family='copper-path', condition_id=condition,
                    model='Cu', particles=108, ensemble='NVT', replica=replica, root_name=f'parent-{replica}',
                    result_directory=folder.name, analysis_window=dict(discard_step=0, end_step=4*cadence, block_steps=cadence)))
        self.write('summary.json', dict(cases=records, protocol_sha256='synthetic-control', failed=0))
        return records

    def write(self, path, value):
        (self.root/path).write_text(json.dumps(value))

    def compare(self, selected, paired=False):
        return self.request('/api/analysis/compare', dict(path='summary.json', selected=selected, key='temperature', window={}, paired=paired))

    def test_paired_parents_and_physical_windows(self):
        records = self.make_study()
        result = self.compare(['0','1','2','3'], True)
        self.assertEqual(result['interval']['mean'], 2.)
        self.assertEqual(result['interval']['differences'], [2., 2.])
        self.assertEqual(result['interval']['parents'], ['parent-0','parent-1'])
        records[-1]['root_name'] = 'unmatched'
        self.write('summary.json', dict(cases=records, protocol_sha256='synthetic'))
        with self.assertRaises(HTTPError) as error:
            self.compare(['0','1','2','3'], True)
        self.assertIn('same parents', error.exception.read().decode()); error.exception.close()
        records[-1]['root_name'] = 'parent-1'
        self.write('summary.json', dict(cases=records, protocol_sha256='synthetic'))
        metadata = json.loads((self.root/'B1/run.json').read_text()); metadata['dt'] = .002
        self.write('B1/run.json', metadata)
        with self.assertRaises(HTTPError) as error:
            self.compare(['0','1','2','3'], True)
        self.assertIn('physical window', error.exception.read().decode()); error.exception.close()

    def test_replicas_withhold_interval_for_mixed_conditions_and_duplicate_ids(self):
        records = self.make_study()
        result = self.compare(['0','1'])
        self.assertEqual(result['interval']['mean'], 5.5)
        self.assertEqual(result['x_scale'], .002)
        for field, replacement in (('condition_id', 'different'), ('replica', 0), ('family', 'material')):
            original = records[1][field]; records[1][field] = replacement
            self.write('summary.json', dict(cases=records, protocol_sha256='synthetic'))
            self.assertIsNone(self.compare(['0','1'])['interval'])
            records[1][field] = original
        self.write('A1/run.json', dict(units=dict(temperature='C')))
        with self.assertRaises(HTTPError) as error:
            self.compare(['0','1'])
        self.assertIn('matching units', error.exception.read().decode()); error.exception.close()

    def test_filter_failed_cases_and_workspace_escape(self):
        records = self.make_study()
        records[1].update(status='failed', error='Synthetic sampling failure')
        self.write('summary.json', dict(cases=records, protocol_sha256='synthetic', failed=1))
        result = self.request('/api/analysis/study', dict(path='summary.json', filters=dict(condition_id='A')))
        self.assertEqual(list(result['cases']), ['0','1'])
        self.assertEqual(result['cases']['1']['status'], 'failed')
        with self.assertRaises(HTTPError) as error:
            self.compare(['0','1'])
        error.exception.close()
        records[0]['result_directory'] = '..'
        self.write('summary.json', dict(cases=records))
        with self.assertRaises(HTTPError) as error:
            self.compare(['0','2'])
        error.exception.close()
        with self.assertRaises(HTTPError) as error:
            self.request('/api/analysis/report', dict(path='../analysis.json', kind='science'))
        error.exception.close()

    def test_sampling_uses_selected_window_and_declared_degrees(self):
        folder = self.root/'thermal'; folder.mkdir()
        (folder/'energies.csv').write_text('step,total,temperature,internal_temperature,full_temperature,com_kinetic_fraction\n0,0,999,999,999,.5\n100,0,300,300,290,0\n200,0,302,302,292,0\n')
        self.write('thermal/run.json', dict(dt=.002, time_unit='ps', thermal_dof=9, target_temperature=300, sampling=dict(momentum='initial projection')))
        result = self.request('/api/analysis/sampling', dict(path='thermal', window=dict(discard_step=100,end_step=200)))
        self.assertEqual(result['record']['observed']['internal_temperature']['mean'],300)
        self.assertEqual(result['record']['thermal_dof'],9)
        self.assertEqual(result['metadata']['dt'],.002)
        self.assertIn('correlated',result['caption'])

    def test_science_preserves_withheld_and_unclipped_fractions(self):
        self.write('science.json',science_report())
        entries = self.request('/api/analysis/report',dict(path='science.json',kind='science'))['entries']
        self.assertEqual(len(entries),2)
        self.assertEqual(entries[1]['convention'],'second_piola')
        self.assertIsNone(entries[1]['fractions']['original'])
        self.assertEqual(entries[0]['fractions']['reverse']['mean'],1.2)

    def test_curvature_gzip_hashes_modes_and_exclusive_export(self):
        payload = json.dumps(curvature_report()).encode()
        (self.root/'curvature.json.gz').write_bytes(gzip.compress(payload))
        entries = self.request('/api/analysis/report',dict(path='curvature.json.gz',kind='curvature'))['entries']
        self.assertEqual(len(entries),8)
        self.assertEqual(entries[0]['source_sha256'],hashlib.sha256(payload).hexdigest())
        self.assertEqual(len(entries[0]['checks']),6)
        self.assertEqual(len(entries[0]['modes']['Shear vs increment']['references']),3)
        self.assertFalse(entries[0]['modes']['Cutoff boundary vs shell width']['references'])
        task=self.request('/api/analysis/export',dict(kind='curvature',source='curvature.json.gz',destination='curve.csv',entry=0,mode='Shear vs increment'))
        task=self.finish(task)
        self.assertEqual(task['status'],'completed',task)
        with (self.root/'curve.csv').open() as stream: rows=list(csv.DictReader(stream))
        self.assertEqual(len(rows),15)
        self.assertTrue(all(r['source_sha256']==hashlib.sha256(payload).hexdigest() for r in rows))
        original=(self.root/'curve.csv').read_bytes()
        with self.assertRaises(HTTPError) as error:
            self.request('/api/analysis/export',dict(kind='curvature',source='curvature.json.gz',destination='curve.csv',entry=0,mode='Shear vs increment'))
        error.exception.close()
        self.assertEqual((self.root/'curve.csv').read_bytes(),original)
        self.assertEqual(self.request('/api/download?path=curve.csv'), original)

    def finish(self, task):
        deadline=monotonic()+30
        while task['status']=='running' and monotonic()<deadline:
            sleep(.03); task=self.request('/api/export-status?id='+task['id'])
        self.assertNotEqual(task['status'],'running')
        return task

    def test_failed_export_is_reported_and_reservation_removed(self):
        task=self.request('/api/analysis/export',dict(kind='curvature',source='missing.json',destination='failed.csv',entry=0,mode='Shear vs increment'))
        self.assertEqual(self.finish(task)['status'],'failed')
        self.assertFalse((self.root/'failed.csv').exists())

    @skipUnless(importlib.util.find_spec('matplotlib'), 'requires optional plots extra')
    def test_publication_figures_export_without_tk(self):
        self.write('curvature.json', curvature_report())
        for suffix, signature in (('png', b'\x89PNG'), ('pdf', b'%PDF'), ('svg', b'<?xml')):
            task=self.request('/api/analysis/export',dict(kind='curvature',source='curvature.json',destination='curve.'+suffix,entry=0,mode='Shear vs increment'))
            task=self.finish(task)
            self.assertEqual(task['status'],'completed',task)
            payload=self.request('/api/download?path=curve.'+suffix)
            self.assertTrue(payload.startswith(signature))
        import sys
        self.assertNotIn('tkinter', sys.modules)

    @skipUnless(importlib.util.find_spec('PIL') and importlib.util.find_spec('imageio_ffmpeg'), 'requires optional media extra')
    def test_movie_from_real_coordinates_and_receipt_preservation(self):
        folder=self.root/'movie';folder.mkdir()
        trajectory=folder/'trajectory.xyz'
        trajectory.write_text('2\nTimestep: 0\nH 0 0 0\nH 1 0 0\n2\nTimestep: 10\nH 0 .1 0\nH 1 -.1 0\n')
        self.write('movie/run.json',dict(dt=.002,time_unit='ps',trajectory='trajectory.xyz'))
        task=self.request('/api/analysis/export',dict(kind='movie',source='movie',destination='recorded.mp4'))
        finished = self.finish(task)
        self.assertEqual(finished['status'],'completed', finished)
        receipt=json.loads((self.root/'recorded.mp4.json').read_text())
        self.assertEqual(receipt['steps'],[0,10])
        self.assertEqual(receipt['trajectory_sha256'],hashlib.sha256(trajectory.read_bytes()).hexdigest())
        self.assertFalse(receipt['interpolation'])
        self.assertGreater(len(self.request('/api/download?path=recorded.mp4')),1000)
        (self.root/'protected.mp4.json').write_text('preserve')
        task=self.request('/api/analysis/export',dict(kind='movie',source='movie',destination='protected.mp4'))
        self.assertEqual(self.finish(task)['status'],'failed')
        self.assertEqual((self.root/'protected.mp4.json').read_text(),'preserve')
        self.assertFalse((self.root/'protected.mp4').exists())

    def test_browser_only_entry_point_and_removed_desktop_modules(self):
        import ast
        import matterweave_gui
        from matterweave_gui.__main__ import main
        from matterweave_gui.webserver import main as browser_main
        self.assertIs(main,browser_main)
        package=Path(matterweave_gui.__file__).parent
        for name in ('app.py','playback.py','curvature_view.py'):
            self.assertFalse((package/name).exists())
        for path in package.glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Import):
                    self.assertTrue(all(not alias.name.startswith('tkinter') for alias in node.names))
                elif isinstance(node, ast.ImportFrom):
                    self.assertFalse((node.module or '').startswith('tkinter'))

    def test_full_csv_cursor_and_static_uncertainty(self):
        folder=self.root/'static';folder.mkdir()
        (folder/'energies.csv').write_text('step,total,pxy\n0,0,1\n10,0,3\n20,0,5\n30,0,7\n')
        self.write('static/run.json',dict(units=dict(pxy='GPa'),status='completed'))
        result=self.request('/api/analysis/observation',dict(path='static',step=15))
        self.assertEqual(result['row']['step'],10)
        self.assertEqual(result['row']['pxy'],3)
        self.request('/api/open',dict(path='static'))
        self.wait(lambda d:not d['indexing'])
        result=self.request('/api/analysis',dict(key='pxy',start=0,end=40,block=10))
        self.assertIsNone(result['block_standard_error'])
        (self.root/'compressed.json.gz').write_bytes(gzip.compress(b'{}'))
        items=self.request('/api/analysis/browse')['items']
        self.assertIn('compressed.json.gz',[item['name'] for item in items])
