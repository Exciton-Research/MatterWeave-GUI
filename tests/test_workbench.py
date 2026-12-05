"""Real loopback API, process lifecycle and incomplete-frame regression tests."""

import json
import hashlib
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest import TestCase, skipUnless
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from matterweave_gui.webserver import InlineScripts, WorkbenchServer
from matterweave_gui.workspace import LiveTrajectory, Workspace, recorded_copper_metadata
from matterweave_gui.session import has_arrays


class Workbench(TestCase):
    def setUp(self):
        self.temporary=TemporaryDirectory(); self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name); self.server=WorkbenchServer(self.root)
        self.thread=Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=5)

    def request(self,path,body=None,token=True,headers=None):
        values={'X-Workbench-Token':self.server.token} if token else {}
        values.update(headers or {})
        request=Request(self.server.origin+path,data=json.dumps(body).encode() if body is not None else None,headers=values)
        with urlopen(request,timeout=10) as response:
            payload=response.read()
            return json.loads(payload) if response.headers['Content-Type']=='application/json' else payload

    def wait(self,predicate):
        deadline=monotonic()+30
        while monotonic()<deadline:
            data=self.request('/api/status')
            if predicate(data): return data
            sleep(.03)
        self.fail('Workbench did not reach the expected state: '+str(data))

    def test_loopback_origin_token_and_workspace_guards(self):
        page=self.request('/',token=False)
        self.assertIn(self.server.token.encode(),page)
        self.assertIn(b'Simulation setup',page)
        for path,body,token,headers in [('/api/status',None,False,None),
                ('/api/example',{},False,None),('/api/status',None,True,{'Origin':'https://outside.example'}),
                ('/api/status',None,True,{'Host':'outside.example'})]:
            with self.assertRaises(HTTPError) as error: self.request(path,body,token,headers)
            self.assertEqual(error.exception.code,403)
            error.exception.close()
        session=self.request('/api/session',token=False)
        self.assertEqual(session['token'],self.server.token)
        with self.assertRaises(HTTPError) as error:
            self.request('/api/session',token=False,headers={'Origin':'https://outside.example'})
        self.assertEqual(error.exception.code,403); error.exception.close()
        with self.assertRaises(HTTPError) as error: self.request('/api/browse?path=..')
        self.assertEqual(error.exception.code,400)
        error.exception.close()
        outside=self.root.parent/'outside-workbench-test.json'
        (self.root/'escaped.json').symlink_to(outside)
        with self.assertRaises(ValueError): self.server.workspace.path('escaped.json',must_exist=False)
        with TemporaryDirectory() as external:
            external=Path(external); (external/'data.csv').write_text('step,total\n0,1\n')
            folder=self.root/'linked-result'; folder.mkdir()
            (folder/'energies.csv').symlink_to(external/'data.csv')
            with self.assertRaises(HTTPError) as error:
                self.request('/api/open',dict(path='linked-result'))
            self.assertEqual(error.exception.code,400); error.exception.close()
            (folder/'energies.csv').unlink(); (folder/'energies.csv').write_text('step,total\n0,1\n')
            (external/'run.json').write_text('{}'); (folder/'run.json').symlink_to(external/'run.json')
            with self.assertRaises(HTTPError) as error:
                self.request('/api/open',dict(path='linked-result'))
            self.assertEqual(error.exception.code,400); error.exception.close()

    @skipUnless(has_arrays(),'checkpoint integration requires the arrays extra')
    def test_real_run_saved_playback_statistics_and_resume(self):
        example=self.request('/api/example',{})
        self.assertEqual(example['particles'],64)
        self.request('/api/start',dict(path=example['path'],output='runs/short',steps=40,record_every=10))
        status=self.wait(lambda d:not d['active'] and d['status']=='completed')
        self.assertEqual(status['samples'][-1]['step'],40)
        self.assertEqual(status['recorded_observations'],41)
        self.assertEqual(status['frame_steps'],[0,10,20,30,40])
        first=self.request('/api/frame?index=0&generation='+str(status['generation']))
        last=self.request('/api/frame?index=4&generation='+str(status['generation']))
        self.assertEqual(len(first['positions']),64)
        self.assertNotEqual(first['positions'],last['positions'])
        stats=self.request('/api/analysis',dict(key='total',start=10,end=40,block=10))
        self.assertEqual(stats['observations'],30)
        with self.assertRaises(HTTPError) as error:
            self.request('/api/start',dict(path=example['path'],output='runs/short',steps=1))
        error.exception.close()
        self.request('/api/open',dict(path='runs/short'))
        saved=self.wait(lambda d:not d['indexing'])
        self.assertEqual(saved['samples'][-1]['step'],40)
        self.assertEqual(saved['frame_steps'],status['frame_steps'])
        with self.assertRaises(HTTPError) as error: self.request('/api/frame?index=0&generation='+str(status['generation']))
        error.exception.close()
        original_checkpoint=(self.root/'runs/short/checkpoint.npz').read_bytes()
        self.request('/api/start',dict(path='runs/short/checkpoint.npz',output='runs/resumed',resume=True,steps=3,record_every=1))
        resumed=self.wait(lambda d:not d['active'] and d['status']=='completed')
        self.assertEqual([r['step'] for r in resumed['samples']],[40,41,42,43])
        self.assertEqual(resumed['frame_steps'],[40,41,42,43])
        self.assertEqual((self.root/'runs/short/checkpoint.npz').read_bytes(),original_checkpoint)

    @skipUnless(has_arrays(),'checkpoint integration requires the arrays extra')
    def test_cooperative_stop_records_real_endpoint(self):
        example=self.request('/api/example',{})
        self.request('/api/start',dict(path=example['path'],output='runs/stop',steps=1000000,record_every=1))
        self.wait(lambda d:len(d['samples'])>=5)
        self.request('/api/stop',{})
        stopped=self.wait(lambda d:not d['active'] and d['status']=='stopped')
        self.assertTrue(stopped['metadata']['stop_requested'])
        step=stopped['samples'][-1]['step']
        self.assertGreaterEqual(step,4); self.assertLess(step,1000000)
        self.assertEqual(stopped['frame_steps'][-1],step)
        self.assertTrue((self.root/'runs/stop/checkpoint.npz').exists())

    def test_recorded_intervals_do_not_turn_zero_containment_into_agreement(self):
        paper=self.root/'paper'; paper.mkdir()
        (paper/'copper-precision-protocol.json').write_text('{}')
        folder=self.root/'benchmarks/results/copper-sampling'; folder.mkdir(parents=True)
        rows=[]
        for lo,hi,within in [(-.23,.24,False),(-.1,.1,True),(.3,.4,False)]:
            rows.append(dict(name='recorded comparison',context=['C',864],estimate=dict(mean=(lo+hi)/2,
                lower=lo,upper=hi),margin_GPa=.2,within_margin=within))
        (folder/'analysis.json').write_text(json.dumps(dict(diagnostics=rows)))
        report=self.request('/api/study-result?name=copper-sampling')
        self.assertEqual([d['comparison'] for d in report['diagnostics']],
            ['inconclusive','within_margin','resolved_difference'])
        self.assertEqual(report['diagnostics'][0]['estimate']['lower'],-.23)
        precision=self.root/'benchmarks/results/copper-precision'; precision.mkdir()
        total=dict(estimate=dict(mean=-.5,lower=-.6,upper=-.4,degrees_freedom=15),
            comparison='resolved_difference',interaction='resolved_nonzero',meets_precision_goal=True)
        component=dict(estimate=dict(mean=.01,lower=-.02,upper=.04),comparison='within_margin')
        (precision/'analysis.json').write_text(json.dumps(dict(diagnostics=[],paths=[dict(window='primary',
            model='mishin',sampler='langevin',particles=2048,microscopic=dict(contrasts=dict(
                interaction=dict(total=total,components={'nonlinear_density':component}))))])))
        report=self.request('/api/study-result?name=copper-precision')
        self.assertEqual(report['interactions'][0]['result'],total)
        self.assertEqual(report['interactions'][0]['components']['nonlinear_density'],component)
        original=(precision/'analysis.json').read_bytes()
        (precision/'analysis.json.gz').write_bytes(gzip.compress(original,mtime=0))
        (precision/'analysis.json').unlink()
        compressed=self.request('/api/study-result?name=copper-precision')
        self.assertEqual(compressed['interactions'],report['interactions'])
        self.assertTrue(compressed['source'].endswith('analysis.json.gz'))

    def test_next_static_assets_and_exact_bootstrap_script_policy(self):
        import re
        with urlopen(self.server.origin+'/') as response:
            page=response.read().decode('utf-8'); policy=response.headers['Content-Security-Policy']
        scripts=InlineScripts(page).hashes
        self.assertTrue(scripts)
        self.assertTrue(all(digest in policy for digest in scripts))
        self.assertNotIn("'unsafe-inline'",policy)
        assets=re.findall(r'(?:src|href)="(/_next/static/[^\"]+)"',page)
        self.assertTrue(assets)
        for path in assets:
            with urlopen(self.server.origin+path) as response:
                self.assertEqual(response.status,200)
                if path.endswith('.js'): self.assertIn('javascript',response.headers['Content-Type'])
        for path in ('/_next/static/missing.js','/%2e%2e/pyproject.toml'):
            with self.assertRaises(HTTPError) as error: self.request(path,token=False)
            self.assertEqual(error.exception.code,404); error.exception.close()

    def test_development_origin_is_explicit_and_loopback_only(self):
        with self.assertRaises(ValueError): WorkbenchServer(self.root,frontend_origin='https://outside.example')
        with WorkbenchServer(self.root,frontend_origin='http://127.0.0.1:3000') as server:
            thread=Thread(target=server.serve_forever,daemon=True); thread.start()
            try:
                request=Request(server.origin+'/api/session',headers={'Origin':'http://127.0.0.1:3000'})
                with urlopen(request) as response: self.assertEqual(json.load(response)['token'],server.token)
            finally: server.shutdown(); thread.join(timeout=5)


class LiveFrames(TestCase):
    def test_copper_units_require_matching_recorded_measurements(self):
        with TemporaryDirectory() as temporary:
            root=Path(temporary); folder=root/'raw'/'case'; folder.mkdir(parents=True)
            path=folder/'energies.csv'; path.write_text('step,potential\n0,-1\n')
            (root/'environment.json').write_text(json.dumps(dict(protocol=dict(study='copper fixture',
                units=dict(kb_eV_per_K=8.617343e-5,GPa_per_eV_per_A3=160.2176634,lammps_bar_per_eV_per_A3=1602176.5)))))
            (folder/'complete.json').write_text(json.dumps(dict(case=dict(name='case',dt_ps=.001),passed=True,
                sha256={'energies.csv':hashlib.sha256(path.read_bytes()).hexdigest()})))
            metadata=recorded_copper_metadata(folder,{})
            self.assertEqual(metadata['units']['temperature'],'K')
            self.assertEqual(metadata['units']['pxy'],'GPa'); self.assertEqual(metadata['status'],'completed')
            path.write_text('step,potential\n0,-100\n')
            with self.assertRaises(ValueError): recorded_copper_metadata(folder,{})

    @skipUnless(has_arrays(),'saved coordinate arrays require NumPy')
    def test_copper_arrays_retain_recorded_elapsed_time_and_generic_measurements(self):
        import numpy as np
        with TemporaryDirectory() as temporary:
            root=Path(temporary); folder=root/'result'; folder.mkdir()
            (folder/'energies.csv').write_text('step,potential,kinetic\n80000,-5,1\n80005,-4,2\n')
            np.savez_compressed(folder/'configurations.npz',positions=np.array([[[0,0,0],[1,0,0]],[[.125,0,0],[1.125,0,0]]],dtype=np.float32),
                steps=[80000,80005],elapsed_ps=[0.,.01],lengths=[5.,5.,5.],types=[1,1])
            workspace=Workspace(root)
            try:
                workspace.open('result'); deadline=monotonic()+5
                while workspace.snapshot()['indexing'] and monotonic()<deadline: sleep(.01)
                status=workspace.snapshot(); self.assertIsNone(status['error'])
                frame=workspace.frame(1,status['generation'])
                self.assertEqual(frame['step'],80005); self.assertEqual(frame['elapsed_ps'],.01)
                self.assertEqual(frame['positions'][0],(.125,0.,0.))
                json.dumps(frame,allow_nan=False)
                self.assertEqual(workspace.analysis('potential',80000,80006,None)['mean'],-4.5)
                self.assertNotIn('total',status['samples'][0])
            finally: workspace.close()

    def test_malformed_saved_arrays_end_indexing_with_an_error(self):
        with TemporaryDirectory() as temporary:
            root=Path(temporary); folder=root/'result'; folder.mkdir()
            (folder/'energies.csv').write_text('step,total\n0,1\n')
            (folder/'configurations.npz').write_bytes(b'broken archive')
            workspace=Workspace(root)
            try:
                workspace.open('result'); deadline=monotonic()+5
                while workspace.snapshot()['indexing'] and monotonic()<deadline: sleep(.01)
                status=workspace.snapshot()
                self.assertFalse(status['indexing']); self.assertEqual(status['status'],'failed')
                self.assertTrue(status['error'])
            finally: workspace.close()

    def test_partial_frame_is_retained_and_retried_without_dropping_previous(self):
        with TemporaryDirectory() as temporary:
            path=Path(temporary)/'trajectory.xyz'
            first=b'2\nTimestep: 0\nA 0 0 0\nA 1 0 0\n'
            second=b'2\nTimestep: 5\nA .1 0 0\nA 1.1 0 0\n'
            path.write_bytes(first+second[:-3]); data=LiveTrajectory(path); data.refresh()
            self.assertEqual(data.steps,[0]); self.assertEqual(data[0].step,0)
            with path.open('ab') as stream: stream.write(second[-3:])
            data.refresh(); self.assertEqual(data.steps,[0,5]); self.assertEqual(data[1].positions[0],(.1,0.,0.))
            data.refresh(); self.assertEqual(data.steps,[0,5])
            with path.open('ab') as stream: stream.write(b'2\nTimestep: 10\nA 0 0 0\nBAD\n')
            with self.assertRaises(ValueError): data.refresh()

    def test_saved_indexing_does_not_block_health_or_create_replica_precision(self):
        with TemporaryDirectory() as temporary:
            root=Path(temporary); folder=root/'result'; folder.mkdir()
            (folder/'energies.csv').write_text('step,total\n0,1\n1,2\n')
            workspace=Workspace(root)
            try:
                workspace.open('result')
                deadline=monotonic()+5
                while workspace.snapshot()['indexing'] and monotonic()<deadline: sleep(.01)
                data=workspace.snapshot()
                self.assertEqual(data['status'],'saved'); self.assertEqual(len(data['samples']),2)
                self.assertFalse(data['frame_steps']); self.assertNotIn('replica_interval',data)
            finally: workspace.close()
