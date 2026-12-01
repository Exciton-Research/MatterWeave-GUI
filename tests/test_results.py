"""Exact file-backed selection and uncertainty distinctions for saved data."""

import csv
import gzip
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory
from unittest import TestCase

from matterweave_gui.results import Measurements, replica_summary, paired_summary


class Results(TestCase):
    def test_parent_pairing_retains_covariance_and_rejects_reused_or_missing_parents(self):
        a=[('a',1.),('b',10.),('c',100.)];b=[('c',102.),('a',3.),('b',12.)]
        r=paired_summary(a,b)
        self.assertEqual(r['differences'],[2.,2.,2.]);self.assertEqual(r['mean'],2.)
        self.assertEqual(r['lower'],2.);self.assertEqual(r['upper'],2.)
        for wrong in ([('a',3.),('a',4.),('c',102.)],[('a',3.),('b',12.)],[(None,3.),('b',12.),('c',102.)]):
            with self.assertRaises(ValueError):paired_summary(a,wrong)
        with self.assertRaises(ValueError):replica_summary([-1e308,1e308])
        for magnitude in (1e200,1e-200):
            r=replica_summary([-magnitude,magnitude])
            self.assertAlmostEqual(r['upper']/magnitude,12.706205,places=12)
            self.assertAlmostEqual(r['lower']/magnitude,-12.706205,places=12)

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

    def test_sampling_diagnostics_use_selected_observations_and_declared_degrees(self):
        from matterweave_gui.results import sampling_diagnostics, sampling_caption
        self.path.write_text('step,total,temperature,internal_temperature,full_temperature,com_kinetic_fraction,com_px,com_py,com_pz\n'
            '0,0,999,999,999,.5,9,8,7\n1,0,300,299,290,.01,.1,.2,.3\n2,0,302,301,292,.02,-.2,.1,.4\n3,0,999,999,999,.5,9,8,7\n')
        metadata = dict(sampling=dict(thermal_dof=9, momentum='initial projection'), target_temperature=300)
        result = sampling_diagnostics(Measurements(self.path), metadata, discard_step=1, end_step=3)
        self.assertEqual(result['observed']['internal_temperature']['mean'], 300.)
        self.assertEqual(result['observed']['com_kinetic_fraction']['observations'], 2)
        self.assertAlmostEqual(result['observed']['internal_temperature']['sample_variance'], 2.)
        self.assertAlmostEqual(result['kinetic_variance_ratio'], 2/(2*300**2/9))
        self.assertIn('0.4', sampling_caption(result))
        self.assertIn('Declared thermal degrees: 9', sampling_caption(result))
        unknown = sampling_diagnostics(Measurements(self.path), {}, discard_step=1, end_step=3)
        self.assertIsNone(unknown['thermal_dof'])
        self.assertIsNone(unknown['kinetic_variance_ratio'])

    def test_missing_internal_temperature_is_not_invented(self):
        from matterweave_gui.results import sampling_diagnostics, sampling_caption
        self.write([(0,0,300,''),(1,0,301,'')])
        result = sampling_diagnostics(Measurements(self.path), dict(thermal_dof=3, target_temperature=300))
        self.assertNotIn('internal_temperature', result['observed'])
        self.assertIsNone(result['kinetic_variance_ratio'])
        self.assertIn('Internal temperature: not recorded', sampling_caption(result))

    def test_thermal_diagnostics_reject_numeric_overflow(self):
        from matterweave_gui.results import sampling_diagnostics
        self.write([(0,0,1e308,''),(1,0,-1e308,'')])
        with self.assertRaisesRegex(ValueError, 'numerical range'):
            sampling_diagnostics(Measurements(self.path), {})
        self.write([(0,0,300,''),(1,0,301,'')])
        for target in (1e308, 1e-200):
            with self.assertRaisesRegex(ValueError, 'numerical range'):
                sampling_diagnostics(Measurements(self.path), dict(thermal_dof=3,target_temperature=target))
