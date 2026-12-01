"""Smoke test against a real Tk display; Xvfb supports headless Linux testing."""

import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase, skipUnless


@skipUnless(importlib.util.find_spec("tkinter") is not None and
            (os.environ.get("DISPLAY") or os.name == "nt"), "requires Tk and a desktop display")
class Desktop(TestCase):
    def test_comparison_distinguishes_replicas_from_mixed_conditions(self):
        import tkinter as tk
        from matterweave_gui.app import App
        root = tk.Tk()
        self.addCleanup(lambda: root.destroy() if root.winfo_exists() else None)
        app = App(root)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            records = []
            for replica, value in enumerate((1., 3.)):
                data = folder/str(replica)
                data.mkdir()
                (data/"energies.csv").write_text("step,total,temperature\n"+"".join(f"{i},0,{value}\n" for i in range(4)))
                records.append(dict(name=f"replica-{replica}", family="temperature", status="completed", dt=.1,
                                    replica=replica, target=1.6, initial_temperature=.2,
                                    metrics=dict(mean_temperature=value), result_directory=str(replica)))
            summary = folder/"summary.json"
            summary.write_text(json.dumps(dict(protocol_sha256="fixed-plan", failed=0, cases=records, limitations="Test controls.")))
            app.load_study(summary)
            app.study_table.selection_set(("0", "1"))
            app.compare_selected()
            self.assertIn("Replica mean 2", app.comparison_caption.get())
            self.assertIn("independent replicas", app.comparison_caption.get())
            self.assertEqual(len(app.comparison_plot.series), 2)
            app.study_records["1"]["target"] = 2.
            app.compare_selected()
            self.assertIn("No replica interval", app.comparison_caption.get())
            app.study_records["1"]["target"] = 1.6
            app.study_records["1"]["replica"] = 0
            app.compare_selected()
            self.assertIn("No replica interval", app.comparison_caption.get())

    def test_load_run_plot_and_close(self):
        import tkinter as tk
        from matterweave_gui.app import App
        root = tk.Tk()
        self.addCleanup(lambda: root.destroy() if root.winfo_exists() else None)
        app = App(root)
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/"input.json"
            source.write_text(json.dumps(dict(version=1, positions=[[0.,0.,0.],[1.,0.,0.]],
                                              velocities=[[.1,0.,0.],[-.1,0.,0.]], potentials={}, steps=10)))
            app.source.set(str(source))
            app.destination.set(str(Path(tmp)/"runs"))
            self.assertTrue(app.validate())
            app.start()
            deadline = monotonic()+15
            while app.running and monotonic() < deadline:
                root.update()
                sleep(.01)
            root.update()
            self.assertFalse(app.running)
            self.assertEqual(len(app.samples.rows), 11)
            self.assertTrue((app.last_output/"energies.csv").is_file())
            self.assertTrue(any(plot.find_all() for plot in app.plots))
            self.assertEqual(app.playback.trajectory.steps, [0, 10])
            app.tabs.select(app.playback)
            root.update()
            app.playback.position.set(1)
            app.playback.draw()
            self.assertIn("step 10", app.playback.caption.get())
            self.assertIn("observed step 10", app.cursor_caption.get())
            self.assertEqual(app.plots[0].cursor, 10)
            app.select_step(1)
            self.assertEqual(app.playback.position.get(), 0)
            self.assertIn("observed step 0", app.cursor_caption.get())
            app.block_steps.set("5")
            app.analyze()
            self.assertIn("complete time blocks", app.statistics_caption.get())
            app.result_metadata["dt"] = None
            app.analyze()
            self.assertIn("Block uncertainty withheld", app.statistics_caption.get())
            self.assertTrue(app.playback.canvas.find_all())
            app.load_result(app.last_output)
            self.assertEqual(app.playback.position.get(), 0)
            summary = Path(tmp)/"summary.json"
            summary.write_text(json.dumps(dict(failed=1, limitations="Model-fluid controls only.", cases=[
                dict(name="restart-difference", family="restart", status="completed",
                     metrics=dict(exact_continuation=False), result_directory="missing"),
                dict(name="failed-case", family="structure", status="failed", error="sampling failed",
                     result_directory="missing") ])))
            app.load_study(summary)
            self.assertIn("DIFFERENT", app.study_table.item("0", "values")[1])
            self.assertIn("FAILED", app.study_table.item("1", "values")[1])
            root.geometry("980x680")
            root.update()
            self.assertLessEqual(app.stop_button.winfo_rooty()+app.stop_button.winfo_height(),
                                 root.winfo_rooty()+root.winfo_height())
            self.assertGreater(app.sidebar_canvas.bbox("all")[3], app.sidebar_canvas.winfo_height())
