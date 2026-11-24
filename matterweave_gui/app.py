"""Tk desktop controls and plots, with no third-party plotting dependency."""

from datetime import datetime
from math import isfinite
from pathlib import Path
from queue import Empty
from zipfile import BadZipFile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .session import Samples, Session, has_arrays, inspect_input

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
        ttk.Label(sidebar, textvariable=self.summary, wraplength=285, foreground=MUTED).pack(anchor="w", pady=(0, 20))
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
        self.run_button = ttk.Button(sidebar, text="Run simulation", style="Run.TButton", command=self.start)
        self.run_button.pack(fill="x")
        self.stop_button = ttk.Button(sidebar, text="Stop after current step", command=self.stop, state="disabled")
        self.stop_button.pack(fill="x", pady=(7, 14))
        ttk.Label(sidebar, text="NumPy available" if has_arrays() else "Standard-library engine\nNumPy features available as an optional extra",
                  foreground=MUTED, wraplength=280).pack(anchor="w")
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, text="Live measurements", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(right, text="Temperature uses 3N degrees of freedom. Values are in reduced units.",
                  foreground=MUTED).pack(anchor="w", pady=(6, 15))
        grid = ttk.Frame(right)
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
                self.status.set(("Simulation stopped with an error: " if kind == "error" else "Finished. ") + value[-600:])
        if changed:
            for plot in self.plots:
                plot.update_rows(self.samples.rows)
        if self.closing and not self.session.active:
            self.root.destroy()
            return
        self.root.after(50, self.poll)

    def close(self):
        if self.session.active:
            self.closing = True
            self.stop()
        else:
            self.root.destroy()
