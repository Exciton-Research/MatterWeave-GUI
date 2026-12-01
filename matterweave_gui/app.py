"""Tk desktop controls and plots, with no third-party plotting dependency."""

from datetime import datetime
import json
from math import isfinite
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from zipfile import BadZipFile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .session import Samples, Session, has_arrays, inspect_input
from .playback import Playback
from .results import load_samples

BG = "#f3f5f7"
INK = "#172b3a"
MUTED = "#607180"
ACCENT = "#117c78"


class Plot(tk.Canvas):
    def __init__(self, parent, title, key, color):
        super().__init__(parent, background="white", highlightthickness=0, height=220)
        self.title, self.key, self.color = title, key, color
        self.rows = ()
        self.bind("<Configure>", lambda event: self.redraw())

    def update_rows(self, rows):
        self.rows = tuple(rows)
        self.redraw()

    def redraw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        self.create_text(18, 20, text=self.title, anchor="w", fill=INK, font=("TkDefaultFont", 11, "bold"))
        left, top, right, bottom = 66, 53, width-20, height-35
        if right <= left or bottom <= top:
            return
        points = [(r["step"], r[self.key]) for r in self.rows
                  if self.key in r and isfinite(r[self.key])]
        if not points:
            self.create_text(width/2, height/2, text="Waiting for simulation data", fill=MUTED)
            return
        xmin, xmax = points[0][0], points[-1][0]
        ymin, ymax = min(p[1] for p in points), max(p[1] for p in points)
        padding = max((ymax-ymin)*.08, abs(ymin)*.01, 1e-8)
        ymin, ymax = ymin-padding, ymax+padding
        for i in range(4):
            y = top + (bottom-top)*i/3
            value = ymax - (ymax-ymin)*i/3
            self.create_line(left, y, right, y, fill="#e8edf0")
            self.create_text(left-9, y, text=f"{value:.4g}", anchor="e", fill=MUTED, font=("TkDefaultFont", 9))
        for step, anchor, x in ((xmin, "w", left), (xmax, "e", right)):
            self.create_text(x, bottom+15, text=f"{int(step)}", anchor=anchor, fill=MUTED, font=("TkDefaultFont", 9))
        coords = []
        for x, y in points:
            coords.extend((left+(right-left)*(x-xmin)/max(xmax-xmin, 1),
                           bottom-(bottom-top)*(y-ymin)/(ymax-ymin)))
        if len(coords) >= 4:
            self.create_line(*coords, fill=self.color, width=2)
        else:
            x, y = coords
            self.create_oval(x-2, y-2, x+2, y+2, fill=self.color, outline="")
        self.create_text(right, 21, text=f"{points[-1][1]:.6g}", anchor="e", fill=self.color,
                         font=("TkDefaultFont", 12, "bold"))


class App:
    def __init__(self, root):
        self.root = root
        self.session, self.samples = Session(), Samples()
        self.running = self.closing = False
        self.export_thread = None
        self.export_events = Queue()
        self.source = tk.StringVar()
        self.mode = tk.StringVar(value="Run file")
        self.steps = tk.StringVar()
        self.workers = tk.StringVar(value="1")
        self.destination = tk.StringVar(value=str(Path.cwd()/"matterweave-runs"))
        self.status = tk.StringVar(value="Open a run file to begin.")
        self.summary = tk.StringVar(value="Reduced units\nAll calculations run on your computer.")
        root.title("MatterWeave | Simulation workspace")
        root.geometry("1180x800")
        root.minsize(980, 680)
        root.configure(background=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=INK, font=("TkDefaultFont", 10))
        style.configure("TButton", padding=(12, 8))
        style.configure("Run.TButton", background=ACCENT, foreground="white")
        style.map("Run.TButton", background=[("active", "#09645f")])
        header = tk.Frame(root, background=INK, height=85)
        header.pack(fill="x")
        tk.Label(header, text="MW", bg=ACCENT, fg="white", padx=12, pady=10,
                 font=("TkDefaultFont", 18, "bold")).pack(side="left", padx=(24, 16), pady=17)
        tk.Label(header, text="MatterWeave", bg=INK, fg="white",
                 font=("TkDefaultFont", 20, "bold")).pack(side="left")
        tk.Label(header, text="LOCAL SIMULATION WORKSPACE", bg=INK, fg="#b4c8d5",
                 font=("TkDefaultFont", 9)).pack(side="right", padx=24)
        body = ttk.Frame(root, padding=20)
        body.pack(fill="both", expand=True)
        sidebar = ttk.Frame(body, width=295)
        sidebar.pack(side="left", fill="y", padx=(0, 20))
        sidebar.pack_propagate(False)
        actions = ttk.Frame(sidebar)
        actions.pack(side="bottom", fill="x", pady=(10, 0))
        self.sidebar_canvas = tk.Canvas(sidebar, background=BG, highlightthickness=0, width=275)
        scrollbar = ttk.Scrollbar(sidebar, orient="vertical", command=self.sidebar_canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.sidebar_canvas.configure(yscrollcommand=scrollbar.set)
        self.sidebar_canvas.pack(side="left", fill="both", expand=True)
        fields = ttk.Frame(self.sidebar_canvas)
        window = self.sidebar_canvas.create_window(0, 0, window=fields, anchor="nw")
        fields.bind("<Configure>", lambda event: self.sidebar_canvas.configure(scrollregion=self.sidebar_canvas.bbox("all")))
        self.sidebar_canvas.bind("<Configure>", lambda event: self.sidebar_canvas.itemconfigure(window, width=event.width))
        sidebar = fields
        ttk.Label(sidebar, text="Simulation", font=("TkDefaultFont", 16, "bold")).pack(anchor="w", pady=(0, 18))
        self._label(sidebar, "SOURCE")
        self.mode_box = ttk.Combobox(sidebar, textvariable=self.mode, values=("Run file", "Checkpoint"), state="readonly")
        self.mode_box.pack(fill="x", pady=(0, 7))
        self.source_entry = ttk.Entry(sidebar, textvariable=self.source)
        self.source_entry.pack(fill="x", pady=(0, 7))
        self.browse = ttk.Button(sidebar, text="Open file...", command=self.open_file)
        self.browse.pack(fill="x")
        self.validate_button = ttk.Button(sidebar, text="Validate input", command=self.validate)
        self.validate_button.pack(fill="x", pady=(7, 18))
        ttk.Label(sidebar, textvariable=self.summary, wraplength=265, foreground=MUTED).pack(anchor="w", pady=(0, 20))
        self._label(sidebar, "STEPS TO ADVANCE")
        self.steps_entry = ttk.Entry(sidebar, textvariable=self.steps)
        self.steps_entry.pack(fill="x")
        ttk.Label(sidebar, text="Blank uses the run file's full length.", foreground=MUTED,
                  font=("TkDefaultFont", 9)).pack(anchor="w", pady=(5, 16))
        self._label(sidebar, "CPU WORKERS")
        self.workers_entry = ttk.Spinbox(sidebar, from_=1, to=64, textvariable=self.workers)
        self.workers_entry.pack(fill="x", pady=(0, 18))
        self._label(sidebar, "OUTPUT FOLDER")
        self.destination_entry = ttk.Entry(sidebar, textvariable=self.destination)
        self.destination_entry.pack(fill="x", pady=(0, 7))
        self.choose_output = ttk.Button(sidebar, text="Choose folder...", command=self.output_folder)
        self.choose_output.pack(fill="x", pady=(0, 18))
        self.run_button = ttk.Button(actions, text="Run simulation", style="Run.TButton", command=self.start)
        self.run_button.pack(fill="x")
        self.stop_button = ttk.Button(actions, text="Stop after current step", command=self.stop, state="disabled")
        self.stop_button.pack(fill="x", pady=(7, 14))
        ttk.Label(actions, text="NumPy available" if has_arrays() else "Standard-library engine\nNumPy features available as an optional extra",
                  foreground=MUTED, wraplength=280).pack(anchor="w")
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        toolbar = ttk.Frame(right)
        toolbar.pack(fill="x", pady=(0, 12))
        self.load_button = ttk.Button(toolbar, text="Open saved result...", command=self.open_result)
        self.load_button.pack(side="left")
        self.export_button = ttk.Button(toolbar, text="Export MP4...", command=self.export_video, state="disabled")
        self.export_button.pack(side="left", padx=8)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        measurements = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(measurements, text="Measurements")
        self.playback = Playback(self.tabs)
        self.tabs.add(self.playback, text="Particle trajectory")
        study = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(study, text="Experiments")
        self.study_folder = None
        self.study_records = {}
        ttk.Button(study, text="Open experiment summary...", command=self.open_study).pack(anchor="w")
        self.study_caption = tk.StringVar(value="Open summary.json from experiments/run.py to inspect every case, including failures.")
        ttk.Label(study, textvariable=self.study_caption, wraplength=720).pack(anchor="w", pady=12)
        self.study_table = ttk.Treeview(study, columns=("family", "result"), height=12)
        self.study_table.heading("#0", text="Case")
        self.study_table.heading("family", text="Experiment")
        self.study_table.heading("result", text="Recorded result")
        self.study_table.column("#0", width=320)
        self.study_table.column("family", width=100)
        self.study_table.column("result", width=250)
        scroll = ttk.Scrollbar(study, orient="vertical", command=self.study_table.yview)
        self.study_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.study_table.pack(fill="both", expand=True)
        ttk.Button(study, text="Open selected run", command=self.open_study_run).pack(anchor="w", pady=10)
        ttk.Label(measurements, text="Live measurements", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(measurements, text="Temperature follows the engine's active degrees of freedom. Units follow the input model.",
                  foreground=MUTED).pack(anchor="w", pady=(6, 15))
        grid = ttk.Frame(measurements)
        grid.pack(fill="both", expand=True)
        for i in range(2):
            grid.rowconfigure(i, weight=1)
            grid.columnconfigure(i, weight=1)
        self.plots = []
        for i, (title, key, color) in enumerate((("Temperature", "temperature", ACCENT),
                                               ("Pressure", "pressure", "#466bc1"),
                                               ("Total energy", "total", "#be7442"),
                                               ("Potential energy", "potential", "#8359a0"))):
            plot = Plot(grid, title, key, color)
            plot.grid(row=i//2, column=i%2, sticky="nsew", padx=(0, 10) if i%2 == 0 else 0,
                      pady=(0, 10) if i < 2 else 0)
            self.plots.append(plot)
        ttk.Label(root, textvariable=self.status, padding=(24, 12), wraplength=1120).pack(fill="x")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(50, self.poll)

    def _label(self, parent, text):
        ttk.Label(parent, text=text, foreground=MUTED, font=("TkDefaultFont", 9, "bold")).pack(anchor="w", pady=(0, 6))

    def open_file(self):
        checkpoint = self.mode.get() == "Checkpoint"
        path = filedialog.askopenfilename(filetypes=[("Checkpoint", "*.npz")] if checkpoint else [("Run file", "*.json")])
        if path:
            self.source.set(path)
            self.validate()

    def output_folder(self):
        path = filedialog.askdirectory()
        if path:
            self.destination.set(path)

    def validate(self):
        try:
            if self.mode.get() == "Checkpoint":
                if not has_arrays():
                    raise ValueError("Checkpoints require the optional NumPy extra.")
                from contextlib import closing
                import json
                from matterweave.checkpoint import restart
                with closing(restart(self.source.get(), steps=0)) as frames:
                    frame = next(frames)
                description = f"Checkpoint at step {frame.step}\n{len(frame.positions)} particles"
                if frame.protocol_state:
                    from matterweave.protocol import parse_stages
                    saved = json.loads(frame.protocol_state)
                    stages = parse_stages(saved["spec"])
                    remaining = sum(stage.steps for _, stage in stages)-frame.step
                    self.steps.set(str(remaining))
                    description += f"\n{remaining} protocol steps remaining"
                elif not self.steps.get():
                    self.steps.set("100")
            else:
                info = inspect_input(self.source.get())
                description = f"{info.particles} particles | {info.steps} steps\n" + ("Periodic cell" if info.periodic else "Open boundaries")
                if info.stages:
                    description += "\n" + " > ".join(name for name, _ in info.stages)
                if info.needs_arrays and not has_arrays():
                    raise ValueError("This run requires NumPy. Install the arrays extra to use NVT, NPT or protocols.")
            self.summary.set(description)
            self.status.set("Input read successfully. Geometry and force checks run when the simulation starts.")
            return True
        except (OSError, ValueError, KeyError, EOFError, BadZipFile) as exc:
            self.status.set(str(exc))
            messagebox.showerror("Input could not be read", str(exc))
            return False

    def start(self):
        if self.running or not self.validate():
            return
        try:
            steps = int(self.steps.get()) if self.steps.get().strip() else None
            workers = int(self.workers.get())
            output = Path(self.destination.get()).expanduser()/datetime.now().strftime("run-%Y%m%d-%H%M%S-%f")
            self.session.start(self.source.get(), output, resume=self.mode.get() == "Checkpoint",
                               steps=steps, workers=workers)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Simulation could not start", str(exc))
            return
        self.samples = Samples()
        self.playback.clear()
        self.export_button.configure(state="disabled")
        self.set_running(True)
        self.status.set(f"Running. Results: {output}")
        self.last_output = output

    def set_running(self, value):
        self.running = value
        for widget in (self.source_entry, self.browse, self.validate_button, self.steps_entry,
                       self.workers_entry, self.destination_entry, self.choose_output, self.run_button):
            widget.configure(state="disabled" if value else "normal")
        self.mode_box.configure(state="disabled" if value else "readonly")
        self.stop_button.configure(state="normal" if value else "disabled")
        self.load_button.configure(state="disabled" if value else "normal")

    def open_result(self):
        folder = filedialog.askdirectory(title="Open a result directory containing energies.csv")
        if folder:
            try:
                self.load_result(Path(folder))
            except (OSError, ValueError, KeyError) as exc:
                messagebox.showerror("Result could not be opened", str(exc))

    def open_study(self):
        path = filedialog.askopenfilename(title="Open experiment summary", filetypes=[("Experiment summary", "*.json")])
        if not path:
            return
        try:
            self.load_study(Path(path))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Experiment summary could not be read", str(exc))

    def load_study(self, path):
        summary = json.loads(path.read_text())
        records = summary["cases"]
        display = []
        for record in records:
            metrics = record.get("metrics", {})
            if record["status"] != "completed":
                result = "FAILED: "+record.get("error", "See run log")[:120]
            elif record["family"] == "restart":
                result = "Exact continuation" if metrics["exact_continuation"] else "DIFFERENT continuation"
            elif record["family"] == "nve":
                result = f"RMS energy/N: {metrics['rms_energy_displacement_per_particle']:.5g}"
            elif record["family"] == "temperature":
                result = f"Mean T: {metrics['mean_temperature']:.5g}; target: {record['target']}"
            else:
                result = f"Coordination: {metrics['mean_coordination']:.5g}"
            display.append((record, result))
        self.study_table.delete(*self.study_table.get_children())
        self.study_folder = path.parent
        self.study_records = {}
        for index, (record, result) in enumerate(display):
            key = str(index)
            self.study_records[key] = record
            self.study_table.insert("", "end", iid=key, text=record["name"], values=(record["family"], result))
        self.study_caption.set(f"{len(records)} cases | {summary['failed']} failed runs. "+summary["limitations"])

    def open_study_run(self):
        selected = self.study_table.selection()
        if not selected or self.running:
            return
        record = self.study_records[selected[0]]
        folder = self.study_folder/record["result_directory"]
        try:
            self.load_result(folder)
            self.tabs.select(self.playback)
        except (OSError, ValueError, KeyError) as exc:
            messagebox.showerror("Recorded run unavailable", "This summary needs its recorded run directory. "+str(exc))

    def load_result(self, folder):
        samples = load_samples(folder/"energies.csv")
        self.samples = samples
        self.last_output = folder
        for plot in self.plots:
            plot.update_rows(samples.rows)
        self.playback.clear()
        self.export_button.configure(state="disabled")
        metadata = json.loads((folder/"run.json").read_text()) if (folder/"run.json").exists() else {}
        self.status.set(f"Saved measurements: {folder}")
        if metadata.get("status") == "failed":
            self.status.set(f"Failed run: measurements retained; inspect run.log in {folder}")
            return
        for name in ("trajectory.dump", "trajectory.xyz"):
            path = folder/name
            if path.exists():
                self.playback.load(path, dt=metadata.get("dt"))
                self.export_button.configure(state="normal")
                break

    def export_video(self):
        if self.playback.trajectory is None or (self.export_thread and self.export_thread.is_alive()):
            return
        path = filedialog.asksaveasfilename(title="Export recorded frames", defaultextension=".mp4",
                                           filetypes=[("MP4 video", "*.mp4")])
        if not path:
            return
        source = self.playback.trajectory.path
        yaw, pitch, dt = self.playback.yaw, self.playback.pitch, self.playback.dt

        def export():
            try:
                from .media import export_movie
                export_movie(source, path, yaw=yaw, pitch=pitch, dt=dt)
                self.export_events.put((True, f"Movie and source-frame receipt saved: {path}"))
            except ImportError:
                self.export_events.put((False, "Video export requires the optional media extra: pip install 'matterweave-gui[media]'"))
            except (OSError, ValueError, RuntimeError) as exc:
                self.export_events.put((False, str(exc)))

        self.export_button.configure(state="disabled")
        self.load_button.configure(state="disabled")
        self.run_button.configure(state="disabled")
        self.status.set("Rendering recorded frames. This does not advance the simulation.")
        self.export_thread = Thread(target=export, daemon=True)
        self.export_thread.start()

    def stop(self):
        self.session.stop()
        self.status.set("Stopping after a completed step. A NumPy run saves its checkpoint before exiting.")

    def poll(self):
        changed = False
        for _ in range(200):
            try:
                kind, value = self.session.events.get_nowait()
            except Empty:
                break
            if kind == "frame":
                self.samples.add(value)
                changed = True
            else:
                self.set_running(False)
                if kind == "done":
                    try:
                        self.load_result(self.last_output)
                    except (OSError, ValueError, KeyError) as exc:
                        self.status.set(f"Simulation finished; playback could not open: {exc}")
                        continue
                self.status.set(("Simulation stopped with an error: " if kind == "error" else "Finished. ") + value[-600:])
        if changed:
            for plot in self.plots:
                plot.update_rows(self.samples.rows)
        try:
            success, message = self.export_events.get_nowait()
            self.status.set(message)
            self.export_button.configure(state="normal" if self.playback.trajectory else "disabled")
            self.load_button.configure(state="normal")
            self.run_button.configure(state="normal")
        except Empty:
            pass
        exporting = self.export_thread is not None and self.export_thread.is_alive()
        if self.closing and not self.session.active and not exporting:
            self.root.destroy()
            return
        self.root.after(50, self.poll)

    def close(self):
        if self.export_thread is not None and self.export_thread.is_alive():
            self.closing = True
            self.status.set("Closing when the video export finishes.")
            return
        if self.session.active:
            self.closing = True
            self.stop()
        else:
            self.root.destroy()
