"""Exact file-backed selection and uncertainty distinctions for saved data."""

import csv
import gzip
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory
from unittest import TestCase

from matterweave_gui.results import Measurements, replica_summary


class Results(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)/"energies.csv"

    def write(self, rows):
        with self.path.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("step", "total", "temperature", "stage"))
            writer.writerows(rows)

    def test_sparse_index_exact_seek_quotes_newlines_and_ties(self):
        stage = 'heat,\n"slowly"'
        self.write((i*10, i, i/10, stage) for i in range(700))
        data = Measurements(self.path)
        self.assertEqual(len(data.anchors), 3)
        self.assertEqual(data.at_step(2539)["step"], 2540)
        self.assertEqual(data.at_step(2555)["step"], 2550)
        self.assertEqual(data.at_step(2560)["stage"], stage)
        self.assertEqual(data.at_step(-1)["step"], 0)
        self.assertEqual(data.at_step(100000)["step"], 6990)

    def test_analysis_excludes_burn_and_uses_block_variation(self):
        self.write((i, 0, i if i >= 4 else 1000, "") for i in range(20))
        result = Measurements(self.path).statistics("temperature", discard_step=4, end_step=20, block_steps=4)
        self.assertEqual(result["observations"], 16)
        self.assertEqual(result["mean"], mean(range(4, 20)))
        self.assertEqual(result["block_means"], [5.5, 9.5, 13.5, 17.5])
        self.assertAlmostEqual(result["block_standard_error"], stdev([5.5,9.5,13.5,17.5])/2)
        self.assertGreater(result["block_standard_error"], result["sample_sd"]/sqrt(16))

    def test_gzip_measurements_keep_exact_selection_and_statistics(self):
        self.write((i*10, i, i/10, "") for i in range(600))
        plain = Measurements(self.path)
        expected = plain.statistics("temperature", discard_step=100, end_step=5000, block_steps=100)
        compressed = self.path.with_suffix(".csv.gz")
        with gzip.open(compressed, "wb") as stream:
            stream.write(self.path.read_bytes())
        self.path.unlink()
        data = Measurements(self.path)
        self.assertEqual(data.at_step(5110)["temperature"], 51.1)
        self.assertEqual(data.statistics("temperature", discard_step=100, end_step=5000, block_steps=100), expected)

    def test_incomplete_blocks_and_irregular_cadence_have_no_spurious_precision(self):
        self.write((i, 0, i, "") for i in range(10))
        data = Measurements(self.path)
        self.assertEqual(data.statistics("temperature", block_steps=4)["block_means"], [1.5, 5.5])
        with self.assertRaises(ValueError):
            data.statistics("temperature", discard_step=15)
        self.write((i, 0, i, "") for i in (0, 1, 3, 4, 7, 8))
        result = Measurements(self.path).statistics("temperature", block_steps=4)
        self.assertFalse(result["regular_observations"])
        self.assertIsNone(result["block_standard_error"])

    def test_bad_order_nonfinite_values_and_replica_interval(self):
        self.write([(2,0,1,""),(1,0,2,"")])
        with self.assertRaises(ValueError):
            Measurements(self.path)
        self.write([(0,0,1,""),(1,0,"nan","")])
        data = Measurements(self.path)
        with self.assertRaises(ValueError):
            data.statistics("temperature")
        with self.assertRaises(ValueError):
            data.at_step(1)
        result = replica_summary(range(1,7))
        self.assertEqual(result["mean"], 3.5)
        self.assertAlmostEqual(result["upper"]-3.5, 2.570582*stdev(range(1,7))/sqrt(6))
        with self.assertRaises(ValueError):
            replica_summary([1])
