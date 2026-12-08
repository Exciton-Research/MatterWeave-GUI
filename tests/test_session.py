import csv
import json
import hashlib
from pathlib import Path
from queue import Empty
from tempfile import TemporaryDirectory
from time import monotonic
from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import patch

from matterweave_gui.session import Samples, Session, has_arrays, inspect_input


def spec():
    return dict(version=1, positions=[[0., 0., 0.], [1.2, 0., 0.]],
                velocities=[[.1, 0., 0.], [-.1, 0., 0.]], steps=8, potentials={})


class Sessions(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.source = self.directory/"input.json"
        self.source.write_text(json.dumps(spec()))

    def consume(self, session):
        events = []
        deadline = monotonic()+20
        while monotonic() < deadline:
            try:
                event = session.events.get(timeout=.1)
                events.append(event)
                if event[0] in ("done", "error"):
                    session.thread.join(timeout=5)
                    self.assertFalse(session.active)
                    return events
            except Empty:
                pass
        session.stop()
        self.fail("simulation did not finish within 20 seconds")

    def test_reference_run_without_array_requirement(self):
        self.assertFalse(inspect_input(self.source).needs_arrays)
        session = Session()
        output = self.directory/"result"
        session.start(self.source, output)
        events = self.consume(session)
        self.assertEqual(events[-1][0], "done", events[-1])
        with (output/"energies.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([int(row["step"]) for row in rows], list(range(9)))
        self.assertFalse((output/"checkpoint.npz").exists())
        from matterweave_gui.trajectory import Trajectory
        self.assertEqual(Trajectory(output/"trajectory.xyz").steps, [0, 8])
        self.assertEqual(json.loads((output/"input.json").read_text()), spec())
        self.assertEqual(json.loads((output/"run.json").read_text())["status"], "completed")
        with self.assertRaises(FileExistsError):
            session.start(self.source, output)

    def test_builtin_integrator_requires_arrays_before_output_is_created(self):
        data = spec()
        data.update(box=[8.,8.,8.], integrator=dict(style='baoab', temperature=.01,
                    damping_time=.03, seed=271828, zero=True))
        self.source.write_text(json.dumps(data))
        self.assertTrue(inspect_input(self.source).needs_arrays)
        with patch('matterweave_gui.session.has_arrays', return_value=False):
            with self.assertRaisesRegex(ValueError, 'needs NumPy'):
                Session().start(self.source, self.directory/'rejected')
        self.assertFalse((self.directory/'rejected').exists())

    def test_run_uses_frozen_input_when_original_changes_before_launch(self):
        session = Session()
        output = self.directory/'frozen'
        original = self.source.read_bytes()
        gate = Event()
        run = session._run
        def delayed(command, destination):
            gate.wait(5)
            run(command, destination)
        with patch.object(session, '_run', delayed):
            session.start(self.source, output)
        self.source.write_text('invalid edited JSON')
        gate.set()
        self.assertEqual(self.consume(session)[-1][0], 'done')
        self.assertEqual((output/'input.json').read_bytes(), original)
        command = json.loads((output/'command.json').read_text())
        self.assertEqual(Path(command[command.index('--input')+1]), output/'execution.json')
        record = json.loads((output/'run.json').read_text())
        self.assertEqual(record['source_sha256'][str(self.source)], hashlib.sha256(original).hexdigest())

    def test_relative_coordinate_import_survives_input_snapshot(self):
        (self.directory/'atoms.xyz').write_text('2\nimported coordinates\nH 0 0 0\nH 1 0 0\n')
        data = dict(version=1, system=dict(format='xyz', file='atoms.xyz',
                    mass_by_element=[['H',1.0]]), potentials={}, steps=2)
        self.source.write_text(json.dumps(data))
        session = Session()
        output = self.directory/'imported'
        session.start(self.source, output)
        self.assertEqual(self.consume(session)[-1][0], 'done')
        executable = json.loads((output/'execution.json').read_text())
        self.assertEqual(executable['system']['file'], str(self.directory/'atoms.xyz'))
        self.assertEqual(json.loads((output/'input.json').read_text()), data)

    @skipUnless(has_arrays(), 'requires arrays extra')
    def test_restart_uses_frozen_checkpoint_when_original_changes(self):
        data = spec()
        data['box'] = [8.0,8.0,8.0]
        self.source.write_text(json.dumps(data))
        first = Session()
        first.start(self.source, self.directory/'first')
        self.assertEqual(self.consume(first)[-1][0], 'done')
        checkpoint = self.directory/'first/checkpoint.npz'
        original = checkpoint.read_bytes()
        session = Session()
        run = session._run
        gate = Event()
        def delayed(command, destination):
            gate.wait(5)
            run(command, destination)
        output = self.directory/'resumed'
        with patch.object(session, '_run', delayed):
            session.start(checkpoint, output, resume=True, steps=2)
        checkpoint.write_bytes(b'edited original checkpoint')
        gate.set()
        events = self.consume(session)
        self.assertEqual(events[-1][0], 'done')
        self.assertEqual((output/'input.npz').read_bytes(), original)
        self.assertEqual([int(row['step']) for kind,row in events if kind == 'frame'], [8,9,10])

    def test_workspace_rejects_external_import_before_engine_reads_it(self):
        from matterweave_gui.workspace import Workspace
        root = self.directory/'workspace'
        root.mkdir()
        outside = self.directory/'outside.xyz'
        outside.write_text('2\noutside workspace\nH 0 0 0\nH 1 0 0\n')
        (root/'alias.xyz').symlink_to(outside)
        workspace = Workspace(root)
        self.addCleanup(workspace.close)
        for reference in ('../outside.xyz', 'alias.xyz'):
            source = root/'import.json'
            source.write_text(json.dumps(dict(version=1, system=dict(format='xyz',
                file=reference, mass_by_element=[['H',1.0]]), potentials={}, steps=0)))
            with self.subTest(reference=reference), patch('matterweave.runfile.read_run') as read:
                for action in (lambda: workspace.validate('import.json'),
                               lambda: workspace.start('import.json','rejected',steps=1)):
                    with self.assertRaisesRegex(ValueError, 'inside the workspace'):
                        action()
                read.assert_not_called()
            self.assertFalse((root/'rejected').exists())

    def test_workspace_checks_implicit_model_companions_before_parsing(self):
        from matterweave_gui.workspace import Workspace
        root = self.directory/'workspace'
        root.mkdir()
        outside = self.directory/'outside.data'
        outside.write_text('outside workspace')
        model = root/'model'
        model.mkdir()
        (model/'input.nn').write_text('elements H')
        (model/'coefficients').write_text('model parameters')
        (model/'weights.001.data').symlink_to(outside)
        (model/'lib.comb3').symlink_to(outside)
        workspace = Workspace(root)
        self.addCleanup(workspace.close)
        for potentials in (
            dict(neural_network=dict(file='model',format='n2p2')),
            dict(comb3=dict(file='model/coefficients')),
            [dict(style='tabulated_bonds',files=[[1,'../outside.data','bond']])],
        ):
            data = spec()
            data['potentials'] = potentials
            (root/'run.json').write_text(json.dumps(data))
            with self.subTest(potentials=potentials), patch('matterweave.runfile.read_run') as read:
                with self.assertRaisesRegex(ValueError, 'inside the workspace'):
                    workspace.start('run.json','rejected',steps=1)
                read.assert_not_called()
            self.assertFalse((root/'rejected').exists())

    def test_stop_saves_a_completed_frame(self):
        data = spec()
        data["steps"] = 100000
        if has_arrays():
            data["box"] = [8., 8., 8.]
        self.source.write_text(json.dumps(data))
        session = Session()
        output = self.directory/"stopped"
        session.start(self.source, output)
        session.stop()
        events = self.consume(session)
        self.assertEqual(events[-1][0], "done", events[-1])
        rows = [value for kind, value in events if kind == "frame"]
        self.assertLess(int(rows[-1]["step"]), data["steps"])
        if has_arrays():
            from contextlib import closing
            from matterweave.checkpoint import restart
            with closing(restart(output/"checkpoint.npz", steps=0)) as frames:
                self.assertEqual(next(frames).step, int(rows[-1]["step"]))

    def test_bounded_samples(self):
        samples = Samples(limit=3)
        for i in range(7):
            samples.add(dict(step=str(i), total="1.5"))
        self.assertEqual([row["step"] for row in samples.rows], [4., 5., 6.])

    def test_failure_is_reported_without_overwriting_source(self):
        data = spec()
        data.update(box=[3.,3.,3.], potentials={"lennard_jones": dict(cutoff=2.5)})
        self.source.write_text(json.dumps(data))
        session = Session()
        session.start(self.source, self.directory/"failed")
        events = self.consume(session)
        self.assertEqual(events[-1][0], "error")
        self.assertIn("cutoff", events[-1][1])
        self.assertEqual(json.loads(self.source.read_text()), data)

    @skipUnless(has_arrays(), "requires arrays extra")
    def test_protocol_run_and_resume(self):
        data = spec()
        data.pop("steps")
        data.update(box=[8., 8., 8.], stages=[
            dict(name='heat, "slowly"', steps=8, nvt=dict(temperature=.2, tdamp=.1)),
            dict(name="production", steps=4)])
        self.source.write_text(json.dumps(data))
        session = Session()
        first = self.directory/"first"
        session.start(self.source, first, steps=5)
        events = self.consume(session)
        self.assertEqual(events[-1][0], "done", events[-1])
        sample = Samples()
        for kind, row in events:
            if kind == "frame":
                sample.add(row)
        self.assertEqual(sample.rows[-1]["step"], 5.)
        second = self.directory/"second"
        session.start(first/"checkpoint.npz", second, resume=True, steps=7)
        events = self.consume(session)
        self.assertEqual(events[-1][0], "done", events[-1])
        rows = [row for kind, row in events if kind == "frame"]
        self.assertEqual(rows[0]["stage"], 'heat, "slowly"')
        self.assertEqual(rows[-1]["stage"], "production")
        self.assertEqual(rows[-1]["step"], "12")
        from matterweave_gui.trajectory import Trajectory
        self.assertEqual(Trajectory(second/"trajectory.dump").steps, [5, 12])
