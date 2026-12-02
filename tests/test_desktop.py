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
    def test_curvature_plot_and_uncertainty_remain_usable_at_minimum_size(self):
        import tkinter as tk
        from matterweave_gui.app import App
        from test_curvature import report
        root = tk.Tk(); self.addCleanup(lambda: root.destroy() if root.winfo_exists() else None)
        app = App(root); root.geometry('980x680')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'analysis.json'; path.write_text(json.dumps(report()))
            app.curvature.load(path); app.view_menu.invoke(6); root.update()
            self.assertEqual(app.tabs.tab(app.tabs.select(), 'text'), 'Curvature')
            self.assertEqual(len(app.curvature.condition_box['values']), 8)
            self.assertTrue(app.curvature.plot.find_withtag('interval'))
            self.assertTrue(app.curvature.plot.find_withtag('reference'))
            self.assertEqual(len(app.curvature.table.get_children()), 15)
            footer = app.curvature.footer
            self.assertTrue(footer.winfo_ismapped())
            self.assertLessEqual(footer.winfo_y()+footer.winfo_height(), footer.master.winfo_height())
            self.assertIn('uncalibrated', footer.cget('text'))
            for item in app.curvature.plot.find_withtag('ylabel'):
                self.assertGreaterEqual(app.curvature.plot.bbox(item)[0], 0)
            app.curvature.mode.set('Cutoff boundary vs shell width'); app.curvature.show(); root.update()
            self.assertEqual(app.curvature.plot.view['parameter_unit'], 'angstrom')
            self.assertFalse(app.curvature.plot.find_withtag('reference'))
            from types import SimpleNamespace
            from unittest.mock import Mock
            original_session = app.session
            stopping = Mock()
            app.session = SimpleNamespace(active=True, stop=stopping)
            app.curvature.export_thread = SimpleNamespace(is_alive=lambda: True)
            app.close()
            self.assertTrue(app.closing)
            self.assertTrue(root.winfo_exists())
            stopping.assert_called_once_with()
            app.session = original_session
            app.curvature.export_thread = None

    def test_scientific_states_and_filters_survive_reloading(self):
        import tkinter as tk
        from matterweave_gui.app import App
        from test_science import report
        root=tk.Tk();self.addCleanup(lambda:root.destroy() if root.winfo_exists() else None);app=App(root)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp);path=folder/'summary.json'
            rows=[dict(name=str(i),status='completed',family='copper-path',model='u3',particles=108,target=t)
                  for i,t in enumerate((300,600))]
            path.write_text(json.dumps(dict(cases=rows,failed=0,limitations='Synthetic UI control.')))
            app.load_study(path);app.study_filters['target'].set('600');app.filter_study()
            self.assertEqual(app.study_table.get_children(),('1',))
            self.assertEqual(len(app.study_records),2)
            app.study_table.selection_set(('1',));app.show_study_selection()
            self.assertEqual(app.study_selection_caption.get(),'1')
            app.load_study(path);self.assertEqual(app.study_table.get_children(),('0','1'))
            path=folder/'analysis.json';path.write_text(json.dumps(report()));app.load_science(path);root.update()
            self.assertEqual(len(app.science_table.get_children()),7)
            app.science_choice.set(app.science_box['values'][1]);app.show_science()
            self.assertIn('Second Piola',app.science_caption.get())
            text=' '.join(str(app.science_table.item(i)) for i in app.science_table.get_children())
            self.assertIn('Withheld',text);self.assertIn('1.200000',text)
            root.geometry('980x680');root.update()
            self.assertTrue(app.science_footer.winfo_ismapped())
            self.assertLessEqual(app.science_footer.winfo_y()+app.science_footer.winfo_height(),app.science_footer.master.winfo_height())
            self.assertEqual(app.view_menu.index('end'),6)
            app.view_menu.invoke(5);root.update()
            self.assertEqual(app.tabs.tab(app.tabs.select(),'text'),'Replica comparison')

    def test_paired_conditions_use_shared_parents_and_equal_physical_windows(self):
        import tkinter as tk
        from matterweave_gui.app import App
        root=tk.Tk();self.addCleanup(lambda:root.destroy() if root.winfo_exists() else None);app=App(root)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp);records=[]
            for condition,dt in (('A',.002),('B',.001)):
                for replica in range(2):
                    data=folder/f'{condition}{replica}';data.mkdir()
                    value=(1.,10.)[replica]+(2. if condition=='B' else 0.)
                    cadence=round(.05/dt)
                    (data/'energies.csv').write_text('step,total,temperature\n'+''.join(f'{i*cadence},0,{value}\n' for i in range(5)))
                    (data/'run.json').write_text(json.dumps(dict(dt=dt,time_unit='ps',thermal_dof=321,units=dict(temperature='K'))))
                    records.append(dict(name=data.name,status='completed',family='copper-path',condition_id=condition,
                        model='Cu',particles=108,ensemble='NVT',replica=replica,root_name=f'parent-{replica}',
                        result_directory=data.name,analysis_window=dict(discard_step=0,end_step=4*cadence,block_steps=cadence)))
            path=folder/'summary.json';path.write_text(json.dumps(dict(cases=records,failed=0,protocol_sha256='fixed',limitations='Synthetic UI control.')))
            app.load_study(path);app.study_table.selection_set(('0','1','2','3'));app.compare_paired();root.update()
            self.assertIn('B - A mean 2 K',app.comparison_caption.get())
            self.assertIn('2 matched parents',app.comparison_caption.get())
            self.assertEqual([r['temperature'] for r in app.comparison_plot.rows],[2.,2.])
            app.study_records['3']['root_name']='unmatched';app.compare_paired()
            self.assertIn('same parents',app.status.get());self.assertEqual(app.comparison_plot.rows,())
            app.study_records['3']['root_name']='parent-1'
            metadata=json.loads((folder/'B1/run.json').read_text());metadata['dt']=.002
            (folder/'B1/run.json').write_text(json.dumps(metadata));app.compare_paired()
            self.assertIn('physical window',app.status.get())

    def test_material_observables_keep_physical_axes_and_step_selection(self):
        import tkinter as tk
        from types import SimpleNamespace
        from matterweave_gui.app import App
        root = tk.Tk()
        self.addCleanup(lambda: root.destroy() if root.winfo_exists() else None)
        app = App(root)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"energies.csv").write_text("step,total,temperature,pressure,lattice,volume,pxx,pxy\n"
                "0,-3,300,0,3.61,1000,1,.007643\n100,-2,310,1,3.62,1010,2,.003048\n200,-1,300,0,3.63,1020,3,-.00653739\n")
            (folder/"run.json").write_text(json.dumps(dict(dt=.002, time_unit="ps", status="completed",
                units=dict(lattice="angstrom", temperature="K", volume="angstrom^3", pxx="GPa", pxy="GPa"))))
            app.load_result(folder)
            self.assertIn("lattice", app.observable_box["values"])
            self.assertIn("Time: ps", app.summary.get())
            app.observable.set("lattice")
            app.block_steps.set("100")
            app.select_observable()
            root.update()
            plot = app.plots[-1]
            self.assertEqual(plot.key, "lattice")
            self.assertIn("angstrom", plot.title)
            self.assertEqual(plot.x_label, "Time (ps)")
            self.assertEqual(plot.x_scale, .002)
            self.assertIn("Mean 3.62 angstrom", app.statistics_caption.get())
            app.discard.set("100")
            app.analysis_end.set("200")
            app.analyze()
            self.assertEqual(plot.analysis_window, (100, 200))
            self.assertTrue(plot.find_withtag("excluded"))
            left, right, _, _ = plot.bounds
            plot.select(SimpleNamespace(x=(left+right)/2))
            self.assertEqual(plot.cursor, 100)
            self.assertIn("observed step 100", app.cursor_caption.get())
            app.observable.set("pxy"); app.select_observable()
            root.geometry("980x680"); root.update()
            labels=[item for item in plot.find_all() if plot.type(item)=='text'
                    and plot.itemcget(item,'anchor')=='e' and float(plot.coords(item)[0])<plot.bounds[0]]
            self.assertEqual(len(labels),4)
            for item in labels:
                self.assertGreaterEqual(plot.bbox(item)[0],0)
                self.assertLessEqual(plot.bbox(item)[2],plot.winfo_width())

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
            app.study_records["1"]["replica"] = 1
            app.study_records["0"]["condition_id"] = "compression"
            app.study_records["1"]["condition_id"] = "tension"
            app.compare_selected()
            self.assertIn("No replica interval", app.comparison_caption.get())
            (folder/"0/run.json").write_text(json.dumps(dict(units=dict(temperature="K"))))
            (folder/"1/run.json").write_text(json.dumps(dict(units=dict(temperature="C"))))
            app.compare_selected()
            self.assertIn("matching units", app.status.get())

    def test_thermal_sampling_tab_uses_physical_time_and_selected_window(self):
        import tkinter as tk
        from matterweave_gui.app import App
        root = tk.Tk()
        self.addCleanup(lambda: root.destroy() if root.winfo_exists() else None)
        app = App(root)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"energies.csv").write_text("step,total,temperature,internal_temperature,full_temperature,com_kinetic_fraction\n"
                "0,0,999,999,999,.5\n100,0,300,300,290,0\n200,0,302,302,292,0\n")
            (folder/"run.json").write_text(json.dumps(dict(dt=.002, time_unit="ps", status="completed", thermal_dof=9,
                sampling=dict(momentum="initial projection"), target_temperature=300, units=dict(internal_temperature="K"))))
            app.load_result(folder)
            app.discard.set("100"); app.analysis_end.set("200"); app.analyze()
            app.tabs.select(1); root.update()
            self.assertIn("Internal temperature: mean 300", app.sampling_caption.get())
            self.assertIn("Declared thermal degrees: 9", app.sampling_caption.get())
            self.assertEqual(app.sampling_plots[0].x_label, "Time (ps)")
            self.assertEqual(app.sampling_plots[0].analysis_window, (100,200))
            self.assertTrue(app.sampling_plots[0].find_withtag("excluded"))
            app.select_step(100)
            self.assertEqual(app.sampling_plots[0].cursor,100)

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
