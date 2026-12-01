import csv
import json
from pathlib import Path
from queue import Empty
from tempfile import TemporaryDirectory
from time import monotonic
from unittest import TestCase, skipUnless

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
