"""Playback geometry and recording checks, including rejected partial output."""

import csv
import gzip
import importlib.util
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from matterweave_gui.media import export_movie, selected_indices
from matterweave_gui.results import load_samples
from matterweave_gui.trajectory import Trajectory, project


def dump(step=0, atoms="2 2 12 1 1\n1 1 -1 1 1\n"):
    return (f"ITEM: TIMESTEP\n{step}\nITEM: NUMBER OF ATOMS\n2\n"
            "ITEM: BOX BOUNDS pp pp pp\n0 10\n0 10\n0 10\n"
            "ITEM: ATOMS id type xu yu zu\n"+atoms)


class Trajectories(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder/"trajectory.dump"

    def test_sorted_ids_periodic_wrapping_and_seeking(self):
        self.path.write_text(dump()+dump(20, "1 1 3 4 5\n2 2 6 7 8\n"))
        frames = Trajectory(self.path)
        self.assertEqual(frames.steps, [0, 20])
        self.assertEqual(frames[0].positions[0], (-1., 1., 1.))
        self.assertEqual(frames[0].labels, ("1", "2"))
        self.assertAlmostEqual(frames[0].visible_positions()[0][0], 9.)
        self.assertEqual(frames[-1].positions[1], (6., 7., 8.))
        self.assertEqual(len(project(frames[0], 800, 600)[1]), 12)
        compressed = self.folder/"trajectory.dump.gz"
        with gzip.open(compressed, "wb") as stream:
            stream.write(self.path.read_bytes())
        zipped = Trajectory(compressed)
        self.assertEqual(zipped.steps, frames.steps)
        self.assertEqual(zipped[-1], frames[-1])

    def test_tilted_origin_and_nonperiodic_axis(self):
        self.path.write_text("ITEM: TIMESTEP\n2\nITEM: NUMBER OF ATOMS\n1\n"
                             "ITEM: BOX BOUNDS xy xz yz pp ff pp\n-1 13 2\n2 14 -1\n3 13 2\n"
                             "ITEM: ATOMS id type xu yu zu\n1 1 12 19 8\n")
        frame = Trajectory(self.path)[0]
        self.assertEqual(frame.origin, (0., 2., 3.))
        self.assertEqual(frame.cell.lengths, (11., 10., 10.))
        position = frame.visible_positions()[0]
        fractional = frame.cell.fractional(tuple(p-o for p, o in zip(position, frame.origin)))
        self.assertTrue(0 <= fractional[0] < 1)
        self.assertGreater(fractional[1], 1)

    def test_selected_gzip_frames_stream_in_recorded_order(self):
        import gzip
        self.path.write_text("".join("ITEM: TIMESTEP\n"+str(i)+"\nITEM: NUMBER OF ATOMS\n1\n"
            "ITEM: BOX BOUNDS pp pp pp\n0 8\n0 8\n0 8\nITEM: ATOMS id type xu yu zu\n1 1 "+str(i/10)+" 0 0\n" for i in range(40)))
        compressed = self.path.with_suffix('.dump.gz')
        with gzip.open(compressed, 'wb') as stream:
            stream.write(self.path.read_bytes())
        frames = Trajectory(compressed)
        selected = list(frames.iter_frames((0, 7, 21, 39)))
        self.assertEqual([f.step for f in selected], [0, 7, 21, 39])
        self.assertEqual(selected, [frames[i] for i in (0, 7, 21, 39)])
        self.assertEqual([f.step for f in frames.iter_frames()], list(range(40)))
        for indices in ((3, 2), (0, 0), (-1,), (40,)):
            with self.assertRaises(ValueError):
                list(frames.iter_frames(indices))

    def test_incomplete_duplicate_nonfinite_and_size_bounds(self):
        for content in (dump().rstrip("\n"), dump(atoms="1 1 0 0 0\n1 1 1 1 1\n"),
                        dump(atoms="1 1 nan 0 0\n2 1 1 1 1\n"), dump()+dump()):
            self.path.write_text(content)
            with self.assertRaises(ValueError):
                Trajectory(self.path)
        self.path.write_text(dump())
        with self.assertRaises(ValueError):
            Trajectory(self.path, max_atoms=1)

    def test_open_xyz_retains_positions_and_source_steps(self):
        path = self.folder/"trajectory.xyz"
        path.write_text("1\n Atoms. Timestep: 15\nC -3 2 1\n1\n Atoms. Timestep: 21\nC 9 2 1\n")
        frames = Trajectory(path)
        self.assertEqual(frames.steps, [15, 21])
        self.assertIsNone(frames[0].cell)
        self.assertEqual(frames[0].visible_positions(), ((-3., 2., 1.),))

    def test_full_run_plot_sampling_includes_both_endpoints(self):
        path = self.folder/"energies.csv"
        with path.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("step", "total"))
            writer.writerows((step, step*.01) for step in range(3000))
        samples = load_samples(path, limit=10)
        self.assertEqual(len(samples.rows), 10)
        self.assertEqual(samples.rows[0]["step"], 0)
        self.assertEqual(samples.rows[-1]["step"], 2999)
        self.assertEqual(selected_indices(1, 10), [0])

    @skipUnless(importlib.util.find_spec("PIL") and importlib.util.find_spec("imageio_ffmpeg"),
                "requires media extra")
    def test_actual_movie_frame_count_and_provenance(self):
        import imageio_ffmpeg
        self.path.write_text(dump()+dump(20, "1 1 3 4 5\n2 2 6 7 8\n"))
        output = self.folder/"movie.mp4"
        receipt = export_movie(self.path, output, fps=12, dt=.002, time_unit="ps", title="Copper recording")
        self.assertEqual(receipt["steps"], [0, 20])
        self.assertFalse(receipt["interpolation"])
        self.assertEqual(receipt["time_unit"], "ps")
        self.assertEqual(receipt["title"], "Copper recording")
        self.assertEqual(json.loads(output.with_suffix(".mp4.json").read_text()), receipt)
        decoded = subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(output),
                                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        size = 960*640*3
        self.assertEqual(len(decoded), 2*size)
        self.assertNotEqual(decoded[:size], decoded[size:])
        with self.assertRaises(FileExistsError):
            export_movie(self.path, output)
