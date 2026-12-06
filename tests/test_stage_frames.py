from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from matterweave import Cell, State
from matterweave.trajectory import write_dump_frame
from matterweave_gui.stage_frames import BoundaryFrames
from matterweave_gui.trajectory import Trajectory


class StageFrames(TestCase):
    def test_failed_run_retains_complete_frames_before_an_incomplete_tail(self):
        from io import StringIO
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            state = State(ids=(0,), masses=(1,), positions=((1, 1, 1),),
                          velocities=((0, 0, 0),), cell=Cell((8, 8, 8)))
            stream = StringIO()
            write_dump_frame(stream, state, ((0, 0, 0),), state.cell.lengths)
            source, target = folder/'partial.dump', folder/'viewer.dump'
            source.write_bytes(stream.getvalue().encode()+b'ITEM: TIMESTEP\n5\n')
            adapter = BoundaryFrames(source, target)
            try:
                adapter.poll(final=True, strict=False)
            finally:
                adapter.close()
            self.assertEqual(Trajectory(target).steps, [0])

    def test_last_boundary_state_is_visible_and_original_bytes_are_unchanged(self):
        from dataclasses import replace
        from io import StringIO
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            source, target = folder/'source.dump', folder/'viewer.dump'
            initial = State(ids=(0, 1), masses=(1, 1), positions=((1, 1, 1), (2, 1, 1)),
                            velocities=((0, 0, 0),)*2, cell=Cell((8, 8, 8)))
            def frame(step, x):
                stream = StringIO()
                state = replace(initial, step=step, positions=((x, 1, 1), (2, 1, 1)))
                write_dump_frame(stream, state, ((0, 0, 0),)*2, state.cell.lengths)
                return stream.getvalue().encode()
            first, before, after, last = frame(0, 1), frame(5, 1.1), frame(5, 1.2), frame(10, 1.3)
            adapter = BoundaryFrames(source, target)
            try:
                source.write_bytes(first+before+after[:50])
                adapter.poll()
                self.assertEqual(Trajectory(target).steps, [0])
                source.write_bytes(first+before+after+last)
                adapter.poll(final=True)
            finally:
                adapter.close()
            viewer = Trajectory(target)
            self.assertEqual(viewer.steps, [0, 5, 10])
            self.assertEqual(viewer[1].positions[0], (1.2, 1, 1))
            self.assertEqual(source.read_bytes(), first+before+after+last)
            with self.assertRaises(FileExistsError):
                BoundaryFrames(source, target)
