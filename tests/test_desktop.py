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
