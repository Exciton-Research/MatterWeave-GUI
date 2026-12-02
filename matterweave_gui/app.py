"""Tk desktop controls and plots, with no third-party plotting dependency."""

from datetime import datetime
import csv
import json
from math import isfinite, isclose
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from zipfile import BadZipFile
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from .session import Samples, Session, has_arrays, inspect_input
from .playback import Playback
from .results import Measurements, replica_summary, paired_summary, sampling_diagnostics, sampling_caption
from .science import condition_value, filter_cases, science_entries, interval_text
from .curvature_view import CurvatureView

BG = "#f3f5f7"
INK = "#172b3a"
MUTED = "#607180"
ACCENT = "#117c78"


class Plot(tk.Canvas):
    def __init__(self, parent, title, key, color):
        super().__init__(parent, background="white", highlightthickness=0, height=220)
        self.title, self.key, self.color = title, key, color
        self.base_title = title
        self.rows = ()
        self.series = None
        self.cursor = None
        self.on_select = None
        self.bounds = None
        self.x_scale, self.x_label = 1., "Step"
        self.analysis_window = None
        self.bind("<Configure>", lambda event: self.redraw())
        self.bind("<Button-1>", self.select)

    def update_rows(self, rows):
        self.rows = tuple(rows)
        self.series = None
        self.redraw()

    def update_series(self, series):
        self.series = series
        self.redraw()

    def select(self, event):
        if self.bounds is not None and self.on_select is not None:
            left, right, lower, upper = self.bounds
            fraction = min(1., max(0., (event.x-left)/max(right-left, 1)))
            self.on_select(lower+fraction*(upper-lower))

    def redraw(self):
        self.delete("all")
        self.bounds = None
        width, height = self.winfo_width(), self.winfo_height()
        self.create_text(18, 20, text=self.title, anchor="w", fill=INK, font=("TkDefaultFont", 11, "bold"))
        left, top, right, bottom = 66, 53, width-20, height-35
        if self.series:
            top += 15*((len(self.series)+1)//2)
        if right <= left or bottom <= top:
            return
        series = self.series or [("", self.rows, self.color)]
        curves = [(name, [(r["step"], r[self.key]) for r in rows if self.key in r and isfinite(r[self.key])], color)
                  for name, rows, color in series]
        points = [point for _, values, _ in curves for point in values]
        if not points:
            self.create_text(width/2, height/2, text="Waiting for simulation data", fill=MUTED)
            return
        ymin, ymax = min(p[1] for p in points), max(p[1] for p in points)
        padding = max((ymax-ymin)*.08, abs(ymin)*.01, 1e-8)
        ymin, ymax = ymin-padding, ymax+padding
        ticks = [f"{ymax-(ymax-ymin)*i/3:.4g}" for i in range(4)]
        tick_font = ("TkDefaultFont", 9)
        metrics = tkfont.Font(root=self, font=tick_font)
        left = max(left, max(metrics.measure(label) for label in ticks)+20)
        if right <= left:
            return
        xmin, xmax = min(p[0] for p in points), max(p[0] for p in points)
        self.bounds = left, right, xmin, xmax
        if self.analysis_window is not None:
            discard, end = self.analysis_window
            for lower, upper in ((xmin, min(xmax, discard)), (max(xmin, end), xmax) if end is not None else (xmax, xmax)):
                if upper > lower:
                    a = left+(right-left)*(lower-xmin)/max(xmax-xmin, 1)
                    b = left+(right-left)*(upper-xmin)/max(xmax-xmin, 1)
                    self.create_rectangle(a, top, b, bottom, fill="#eef0f3", outline="", tags="excluded")
        for i, label in enumerate(ticks):
            y = top + (bottom-top)*i/3
            self.create_line(left, y, right, y, fill="#e8edf0")
            self.create_text(left-9, y, text=label, anchor="e", fill=MUTED, font=tick_font)
        for step, anchor, x in ((xmin, "w", left), (xmax, "e", right)):
            self.create_text(x, bottom+15, text=f"{step*self.x_scale:.5g}", anchor=anchor, fill=MUTED, font=("TkDefaultFont", 9))
        self.create_text((left+right)/2, bottom+15, text=self.x_label, fill=MUTED, font=("TkDefaultFont", 9))
        for index, (name, values, color) in enumerate(curves):
            coords = []
            for x, y in values:
                coords.extend((left+(right-left)*(x-xmin)/max(xmax-xmin, 1),
                               bottom-(bottom-top)*(y-ymin)/(ymax-ymin)))
            if len(coords) >= 4:
                self.create_line(*coords, fill=color, width=2)
            elif coords:
                x, y = coords
                self.create_oval(x-2, y-2, x+2, y+2, fill=color, outline="")
            if self.series:
                self.create_text(left+(index%2)*(right-left)/2, 45+(index//2)*15, text=name[:40],
                                 anchor="w", fill=color, font=("TkDefaultFont", 9))
        if self.cursor is not None and xmin <= self.cursor <= xmax:
            x = left+(right-left)*(self.cursor-xmin)/max(xmax-xmin, 1)
            self.create_line(x, top, x, bottom, fill=INK, dash=(3, 3), tags="cursor")
        if not self.series:
            self.create_text(right, 21, text=f"{points[-1][1]:.6g}", anchor="e", fill=self.color,
                             font=("TkDefaultFont", 12, "bold"))


class App:
    def __init__(self, root):
        self.root = root
        self.session, self.samples = Session(), Samples()
        self.running = self.closing = False
        self.export_thread = None
        self.export_events = Queue()
        self.measurements = None
        self.result_metadata = {}
        self.cursor_step = None
        self.study_protocol = None
        self.observable = tk.StringVar(value="temperature")
        self.discard = tk.StringVar(value="0")
        self.analysis_end = tk.StringVar()
        self.block_steps = tk.StringVar(value="100")
        self.cursor_caption = tk.StringVar(value="Click a saved plot or scrub the trajectory to select recorded measurements.")
        self.statistics_caption = tk.StringVar(value="Select an observable and analysis interval. Means include equilibration unless you exclude it.")
        self.sampling_caption = tk.StringVar(value="Open saved measurements to inspect recorded thermal diagnostics.")
        self.source = tk.StringVar()
        self.mode = tk.StringVar(value="Run file")
        self.steps = tk.StringVar()
        self.workers = tk.StringVar(value="1")
        self.destination = tk.StringVar(value=str(Path.cwd()/"matterweave-runs"))
        self.status = tk.StringVar(value="Open a run file to begin.")
        self.summary = tk.StringVar(value="Units follow the input model.\nAll calculations run on your computer.")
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
        self.export_button = ttk.Button(toolbar, text="Export trajectory MP4...", command=self.export_video, state="disabled")
        self.export_button.pack(side="left", padx=8)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        measurements = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(measurements, text="Measurements")
        sampling = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(sampling, text="Sampling diagnostics")
        ttk.Label(sampling, text="Thermal sampling", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(sampling, text="Uses the interval selected in Measurements. Missing quantities remain unrecorded.",
                  foreground=MUTED).pack(anchor="w", pady=(6, 10))
        ttk.Label(sampling, textvariable=self.sampling_caption, wraplength=720, justify="left").pack(anchor="w", pady=(0, 8))
        sampling_grid = ttk.Frame(sampling)
        sampling_grid.pack(fill="both", expand=True)
        sampling_grid.rowconfigure(0, weight=1)
        sampling_grid.columnconfigure((0, 1), weight=1)
        self.sampling_plots = []
        for title, key, color in (("Internal temperature", "internal_temperature", ACCENT),
                                  ("COM kinetic fraction", "com_kinetic_fraction", "#466bc1")):
            plot = Plot(sampling_grid, title, key, color)
            plot.grid(row=0, column=len(self.sampling_plots), sticky="nsew", padx=(0, 8))
            plot.on_select = self.select_step
            self.sampling_plots.append(plot)
        self.playback = Playback(self.tabs)
        self.playback.on_frame = self.frame_selected
        self.tabs.add(self.playback, text="Particle trajectory")
        study = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(study, text="Experiments")
        self.study_folder = None
        self.study_records = {}
        ttk.Button(study, text="Open experiment summary...", command=self.open_study).pack(anchor="w")
        filters = ttk.Frame(study)
        filters.pack(fill="x", pady=(8,0))
        self.study_filters = {}
        self.study_filter_boxes = {}
        for field,label in (('model','Model'),('target','Target'),('particles','Particles')):
            ttk.Label(filters,text=label).pack(side="left",padx=(0,4))
            variable=tk.StringVar(value='All');self.study_filters[field]=variable
            box=ttk.Combobox(filters,textvariable=variable,values=('All',),state='readonly',width=14)
            box.pack(side="left",padx=(0,12));self.study_filter_boxes[field]=box
            box.bind('<<ComboboxSelected>>',lambda event:self.filter_study())
        self.study_caption = tk.StringVar(value="Open a recorded summary.json to inspect every case, including failures.")
        self.study_description=self.study_caption.get()
        ttk.Label(study, textvariable=self.study_caption, wraplength=720).pack(anchor="w", pady=12)
        study_grid=ttk.Frame(study);study_grid.pack(fill='both',expand=True)
        study_grid.rowconfigure(0,weight=1);study_grid.columnconfigure(0,weight=1)
        self.study_table = ttk.Treeview(study_grid, columns=("family", "result"), height=12)
        self.study_table.heading("#0", text="Case")
        self.study_table.heading("family", text="Experiment")
        self.study_table.heading("result", text="Recorded result")
        self.study_table.column("#0", width=320,stretch=False)
        self.study_table.column("family", width=100,stretch=False)
        self.study_table.column("result", width=250,stretch=False)
        scroll = ttk.Scrollbar(study_grid, orient="vertical", command=self.study_table.yview)
        horizontal=ttk.Scrollbar(study_grid,orient='horizontal',command=self.study_table.xview)
        self.study_table.configure(yscrollcommand=scroll.set,xscrollcommand=horizontal.set)
        scroll.grid(row=0,column=1,sticky='ns');horizontal.grid(row=1,column=0,sticky='ew')
        self.study_table.grid(row=0,column=0,sticky='nsew')
        self.study_selection_caption=tk.StringVar(value='Select a row to read its complete recorded case name.')
        ttk.Label(study,textvariable=self.study_selection_caption,wraplength=720,justify='left').pack(anchor='w',pady=4)
        self.study_table.bind('<<TreeviewSelect>>',lambda event:self.show_study_selection())
        ttk.Button(study, text="Open selected run", command=self.open_study_run).pack(anchor="w", pady=10)
        ttk.Button(study, text="Compare selected replicas (2-8)", command=self.compare_selected).pack(anchor="w", pady=(0, 8))
        ttk.Button(study, text="Compare paired conditions (4-16 runs)", command=self.compare_paired).pack(anchor="w", pady=(0, 8))
        science = ttk.Frame(self.tabs,padding=12)
        self.tabs.add(science,text='Elastic response')
        ttk.Button(science,text='Open scientific analysis...',command=self.open_science).pack(anchor='w')
        self.science_choice=tk.StringVar()
        self.science_box=ttk.Combobox(science,textvariable=self.science_choice,state='readonly',width=80)
        self.science_box.pack(fill='x',pady=8)
        self.science_box.bind('<<ComboboxSelected>>',lambda event:self.show_science())
        self.science_caption=tk.StringVar(value='Open a published copper path or stress-convention analysis.json.')
        self.science_caption_label=ttk.Label(science,textvariable=self.science_caption,wraplength=720,justify='left')
        self.science_caption_label.pack(anchor='w',pady=(0,8))
        science_grid=ttk.Frame(science);science_grid.pack(fill='both',expand=True)
        science_grid.rowconfigure(0,weight=1);science_grid.columnconfigure(0,weight=1)
        self.science_table=ttk.Treeview(science_grid,columns=('estimate',),show='tree headings',height=13)
        self.science_table.heading('#0',text='State or path');self.science_table.column('#0',width=310,stretch=False)
        self.science_table.heading('estimate',text='Mean [pointwise 95% interval]')
        self.science_table.column('estimate',width=360,stretch=False)
        science_y=ttk.Scrollbar(science_grid,orient='vertical',command=self.science_table.yview)
        science_x=ttk.Scrollbar(science_grid,orient='horizontal',command=self.science_table.xview)
        self.science_table.configure(yscrollcommand=science_y.set,xscrollcommand=science_x.set)
        self.science_table.grid(row=0,column=0,sticky='nsew')
        science_y.grid(row=0,column=1,sticky='ns');science_x.grid(row=1,column=0,sticky='ew')
        self.science_footer=ttk.Label(science,text='Eight original parents per temperature group; paired paths retain covariance.\n'
            'Coverage is uncalibrated. Stress transformation preserves the loaded states.\n'
            'Fractions depend on model, path and stress convention; they are not clipped to [0,1].',
            wraplength=720,justify='left')
        self.science_footer.pack(side='bottom',anchor='w',pady=8,before=science_grid)
        science.bind('<Configure>',lambda event:self.wrap_science(event.width))
        comparison = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(comparison, text="Replica comparison")
        self.comparison_plot = Plot(comparison, "Replica measurements", "temperature", ACCENT)
        self.comparison_plot.pack(fill="both", expand=True)
        self.comparison_caption = tk.StringVar(value="Choose an observable in Measurements. Compare 2-8 replicas or 4-16 runs from two paired conditions.")
        ttk.Label(comparison, textvariable=self.comparison_caption, wraplength=720).pack(anchor="w", pady=10)
        ttk.Label(measurements, text="Live measurements", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(measurements, text="Input-model units. Click a plot to select its nearest recorded trajectory frame.",
                  foreground=MUTED).pack(anchor="w", pady=(6, 15))
        analysis = ttk.Frame(measurements)
        analysis.pack(fill="x", pady=(0, 6))
        self.observable_box = ttk.Combobox(analysis, textvariable=self.observable,
                     values=("temperature", "pressure", "total", "potential"), state="readonly", width=18)
        self.observable_box.grid(row=0, column=0, padx=(0, 8))
        self.observable_box.bind("<<ComboboxSelected>>", lambda event: self.select_observable())
        for column, (label, variable) in enumerate((("Discard before", self.discard), ("End (exclusive)", self.analysis_end),
                                                  ("Block steps", self.block_steps)), 1):
            box = ttk.Frame(analysis)
            box.grid(row=0, column=column, padx=(0, 8))
            ttk.Label(box, text=label, font=("TkDefaultFont", 8)).pack(anchor="w")
            ttk.Entry(box, textvariable=variable, width=10).pack()
        ttk.Button(analysis, text="Analyze", command=self.analyze).grid(row=0, column=4)
        ttk.Label(measurements, textvariable=self.cursor_caption, wraplength=720,
                  font=("TkDefaultFont", 9)).pack(anchor="w", pady=4)
        ttk.Label(measurements, textvariable=self.statistics_caption, wraplength=720,
                  font=("TkDefaultFont", 9), foreground=MUTED).pack(anchor="w", pady=(0, 8))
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
            plot.on_select = self.select_step
        self.curvature = CurvatureView(self.tabs)
        self.tabs.add(self.curvature, text='Curvature')
        self.view_menu=tk.Menu(toolbar,tearoff=False)
        for tab in self.tabs.tabs():
            self.view_menu.add_command(label=self.tabs.tab(tab,'text'),command=lambda selected=tab:self.tabs.select(selected))
        self.view_button=ttk.Menubutton(toolbar,text='Views',menu=self.view_menu)
        self.view_button.pack(side='left',padx=8)
        self.tabs.enable_traversal()
        ttk.Label(root, textvariable=self.status, padding=(24, 12), wraplength=1120).pack(fill="x")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Destroy>", self.destroyed, add="+")
        self.poll_timer = root.after(50, self.poll)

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
        self.measurements = None
        self.result_metadata = {}
        self.observable.set("temperature")
        self.observable_box.configure(values=("temperature", "pressure", "total", "potential"))
        self.cursor_step = None
        self.cursor_caption.set("Live measurements; recorded-frame selection is available when this run finishes.")
        self.statistics_caption.set("Full saved-run analysis is available when this run finishes.")
        self.sampling_caption.set("Sampling diagnostics are available after the run finishes.")
        for plot in self.sampling_plots:
            plot.update_rows(())
        for plot in self.plots:
            plot.cursor = None
            plot.title = plot.base_title
            plot.x_scale, plot.x_label = 1., "Step"
            plot.analysis_window = None
        self.plots[-1].key = "potential"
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
            elif "mean_coordination" in metrics:
                result = f"Coordination: {metrics['mean_coordination']:.5g}"
            elif record.get("primary_metric", {}).get("value") is not None:
                primary = record["primary_metric"]
                result = f"{primary['label']}: {primary['value']:.5g} {primary.get('unit', '')}"
            else:
                result = "Recorded results available"
            display.append((record, result))
        self.study_table.delete(*self.study_records)
        self.study_folder = path.parent
        self.study_protocol = summary.get("protocol_sha256")
        self.study_records = {}
        for index, (record, result) in enumerate(display):
            key = str(index)
            self.study_records[key] = record
            self.study_table.insert("", "end", iid=key, text=record["name"], values=(record["family"], result))
        self.study_caption.set(f"{len(records)} cases | {summary['failed']} failed runs. "+summary["limitations"])
        self.study_description=self.study_caption.get()
        for field,variable in self.study_filters.items():
            variable.set('All')
            self.study_filter_boxes[field]['values']=('All',*sorted({condition_value(r,field) for r in records}))

    def filter_study(self):
        selected=filter_cases(self.study_records,{key:value.get() for key,value in self.study_filters.items()})
        self.study_table.selection_remove(*self.study_table.selection())
        for key in self.study_records:
            if key in selected:self.study_table.move(key,'','end')
            else:self.study_table.detach(key)
        self.study_caption.set(f'{len(selected)} visible / '+self.study_description)

    def show_study_selection(self):
        selected=[key for key in self.study_table.selection() if key in self.study_records]
        text='Select a row to read its complete recorded case name.'
        if selected:
            text=(f'{len(selected)} selected. First case: ' if len(selected)>1 else '')+self.study_records[selected[0]]['name']
        self.study_selection_caption.set(text)

    def open_science(self):
        path=filedialog.askopenfilename(title='Open scientific analysis',filetypes=[('JSON analysis','*.json')])
        if path:
            try:self.load_science(Path(path))
            except (OSError,ValueError,KeyError,TypeError) as exc:self.status.set(str(exc))

    def load_science(self,path):
        entries=science_entries(json.loads(Path(path).read_text()))
        self.science_entries={entry['label']:entry for entry in entries}
        self.science_path=Path(path)
        self.science_box['values']=tuple(self.science_entries)
        self.science_choice.set(entries[0]['label']);self.show_science()
        self.tabs.select(self.science_box.master)

    def show_science(self):
        entry=self.science_entries[self.science_choice.get()]
        self.science_table.delete(*self.science_table.get_children())
        for key,label in (('A','A: 300 K, V300'),('B','B: 600 K, V300'),('C','C: 600 K, V600'),('D','D: 300 K, V600')):
            self.science_table.insert('','end',text=label,values=(interval_text(entry['states'][key],'GPa'),))
        labels=dict(temperature_at_cold_volume='B-A: heating at V300',volume_at_warm_temperature='C-B: dilation at 600 K',
            volume_at_cold_temperature='D-A: dilation at 300 K',temperature_at_warm_volume='C-D: heating at V600',
            total='C-A: total',mixed_difference='A-B+C-D: path interaction')
        for key,value in entry['contrasts'].items():
            self.science_table.insert('','end',text=labels.get(key,key),values=(interval_text(value,'GPa'),))
        for key,value in entry['fractions'].items():
            self.science_table.insert('','end',text=key.capitalize()+' volume fraction',values=(interval_text(value),))
        self.science_caption.set(f"{self.science_path.name}\n{entry['label']}\n"
            'Saved parent-level estimates; A/B share cold parents, C/D share warm parents. The groups are independent.')

    def wrap_science(self,width):
        for label in (self.science_caption_label,self.science_footer):
            label.configure(wraplength=max(180,width-24))

    def open_study_run(self):
        selected = self.study_table.selection()
        if not selected or self.running:
            return
        record = self.study_records[selected[0]]
        try:
            if not record.get("result_directory"):
                raise ValueError("This record has summary measurements; no particle run directory was included.")
            folder = self.study_folder/record["result_directory"]
            self.load_result(folder)
            window = record.get("analysis_window", {})
            if window:
                self.discard.set(str(window.get("discard_step", 0)))
                self.analysis_end.set(str(window.get("end_step", "")))
                self.block_steps.set(str(window.get("block_steps", 100)))
                self.analyze()
            self.tabs.select(self.playback)
        except (OSError, ValueError, KeyError) as exc:
            messagebox.showerror("Recorded run unavailable", "This summary needs its recorded run directory. "+str(exc))

    def load_result(self, folder):
        measurements = Measurements(folder/"energies.csv")
        samples = measurements.sample()
        self.measurements = measurements
        self.cursor_step = None
        self.samples = samples
        self.last_output = folder
        for plot in self.plots:
            plot.analysis_window = None
            plot.update_rows(samples.rows)
        self.playback.clear()
        self.export_button.configure(state="disabled")
        metadata = json.loads((folder/"run.json").read_text()) if (folder/"run.json").exists() else {}
        self.result_metadata = metadata
        units = metadata.get("units", {})
        labels = list(dict.fromkeys(str(units[key]) for key in ("temperature", "pressure", "potential", "lattice") if units.get(key))) if isinstance(units, dict) else [str(units)]
        self.summary.set("Saved measurements"+("\nUnits: "+", ".join(labels) if labels else "")+
                         ("\nTime: "+str(metadata["time_unit"]) if metadata.get("time_unit") else ""))
        available = tuple(key for key in measurements.fields if key not in ("step", "stage"))
        self.observable_box.configure(values=available)
        if self.observable.get() not in available:
            self.observable.set("temperature" if "temperature" in available else "total")
        self.select_observable(analyze=False)
        self.discard.set(str(measurements.first_step))
        self.analysis_end.set("")
        self.block_steps.set(str(max(1, (measurements.last_step-measurements.first_step)//8)))
        self.statistics_caption.set("Means include equilibration unless you exclude it. End is exclusive; a blank end includes the last observation.")
        self.update_sampling()
        self.status.set(f"Saved measurements: {folder}")
        if metadata.get("note"):
            self.status.set(metadata["note"])
        if metadata.get("status") == "failed":
            self.status.set(f"Failed run: measurements retained; inspect run.log in {folder}")
            return
        for name in ("trajectory.dump", "trajectory.xyz", "trajectory.dump.gz", "trajectory.xyz.gz"):
            path = folder/name
            if path.exists():
                self.playback.load(path, dt=metadata.get("dt"), time_unit=metadata.get("time_unit", "input units"))
                self.export_button.configure(state="normal")
                break
        else:
            self.playback.caption.set("This saved result includes measurements without particle coordinates.")

    def select_observable(self, analyze=True):
        selected = self.observable.get()
        self.plots[-1].key = selected if selected not in ("temperature", "pressure", "total", "potential") else "potential"
        units = self.result_metadata.get("units", {})
        dt, time_unit = self.result_metadata.get("dt"), self.result_metadata.get("time_unit")
        physical_time = type(dt) in (int, float) and isfinite(dt) and dt > 0 and time_unit
        for plot in self.plots:
            unit = units.get(plot.key, "") if isinstance(units, dict) else str(units)
            default = plot.base_title if plot.key in ("temperature", "pressure", "total", "potential") else plot.key.replace("_", " ").capitalize()
            title = self.result_metadata.get("observables", {}).get(plot.key, default)
            plot.title = title+(f" ({unit})" if unit else "")
            plot.x_scale, plot.x_label = (dt, f"Time ({time_unit})") if physical_time else (1., "Step")
            plot.update_rows(self.samples.rows)
        if analyze:
            self.analyze()

    def frame_selected(self, step):
        if self.measurements is None or self.cursor_step == step:
            return
        row = self.measurements.at_step(step)
        self.cursor_step = step
        for plot in self.plots+self.sampling_plots:
            plot.cursor = step
            plot.redraw()
        values = " | ".join(f"{key}={row[key]:.6g}" for key in ("temperature", "pressure", "total") if key in row)
        self.cursor_caption.set(f"Frame/selection step {step:g} | observed step {row['step']} | {values}")

    def select_step(self, step):
        if self.measurements is None:
            return
        if self.playback.trajectory is not None:
            self.playback.seek_step(step)
        else:
            self.frame_selected(step)

    def analysis_settings(self):
        return dict(discard_step=int(self.discard.get()),
                    end_step=int(self.analysis_end.get()) if self.analysis_end.get().strip() else None,
                    block_steps=int(self.block_steps.get()))

    def analyze(self):
        if self.measurements is None:
            self.statistics_caption.set("Full saved-run analysis is available after the run finishes.")
            return
        try:
            result = self.measurements.statistics(self.observable.get(), **self.analysis_settings())
            for plot in self.plots:
                plot.analysis_window = result["discard_step"], result["end_step"]
                plot.redraw()
            dt = self.result_metadata.get("dt")
            dynamic = type(dt) in (float, int) and isfinite(dt) and dt > 0
            block_label = "time" if dynamic else "index"
            units = self.result_metadata.get("units", {})
            unit = units.get(self.observable.get(), "") if isinstance(units, dict) else str(units)
            text = f"Mean {result['mean']:.6g} {unit} | {result['observations']} observations | {result['blocks']} complete {block_label} blocks. "
            if not dynamic:
                text += "Block uncertainty withheld: no constant-timestep dynamic record is declared."
            elif result["block_standard_error"] is not None:
                text += f"SE of block means {result['block_standard_error']:.4g} (assumes independent blocks; dependence untested)."
            else:
                text += "Block uncertainty unavailable: need regular observations and at least two complete blocks."
            self.statistics_caption.set(text)
            self.update_sampling()
        except (ValueError, OSError, csv.Error) as exc:
            self.statistics_caption.set(str(exc))

    def update_sampling(self):
        if self.measurements is None:
            return
        try:
            record = sampling_diagnostics(self.measurements, self.result_metadata, **self.analysis_settings())
            self.sampling_caption.set(sampling_caption(record))
            dt, unit = self.result_metadata.get("dt"), self.result_metadata.get("time_unit")
            dynamic = type(dt) in (int, float) and isfinite(dt) and dt > 0 and unit
            units = self.result_metadata.get("units", {})
            for plot in self.sampling_plots:
                plot.x_scale, plot.x_label = (dt, f"Time ({unit})") if dynamic else (1., "Step")
                plot.analysis_window = record["discard_step"], record["end_step"]
                suffix = units.get(plot.key, "") if isinstance(units, dict) else str(units)
                plot.title = plot.base_title+(f" ({suffix})" if suffix else "")
                plot.update_rows(self.samples.rows)
        except (ValueError, OSError, csv.Error) as exc:
            self.sampling_caption.set(str(exc))

    def compare_selected(self):
        selected = self.study_table.selection()
        if self.running or not 2 <= len(selected) <= 8:
            self.status.set("Select 2-8 saved runs while no simulation is running.")
            return
        palette = (ACCENT, "#466bc1", "#be7442", "#8359a0", "#77962f", "#bb5261", "#3c9099", "#837448")
        series, means, records, intervals, axes = [], [], [], [], []
        key = self.observable.get()
        try:
            for index, item in enumerate(selected):
                record = self.study_records[item]
                if record["status"] != "completed":
                    raise ValueError("failed runs remain listed; select completed runs for a comparison")
                folder = self.study_folder/record["result_directory"]
                data = Measurements(folder/"energies.csv")
                metadata = json.loads((folder/"run.json").read_text()) if (folder/"run.json").exists() else {}
                units = metadata.get("units", {})
                unit = units.get(key, "") if isinstance(units, dict) else str(units)
                axes.append((metadata.get("dt"), metadata.get("time_unit")))
                window = record.get("analysis_window") or self.analysis_settings()
                statistic = data.statistics(key, **window)
                intervals.append((statistic["discard_step"], statistic["end_step"],
                                  data.cadence if data.regular else None, statistic["observations"], unit, *axes[-1]))
                means.append(statistic["mean"])
                records.append(record)
                series.append((record["name"], tuple(data.sample().rows), palette[index]))
            fields = ("family", "model", "dt", "initial_temperature", "target", "activation", "particles", "ensemble",
                      "condition_id", "mode", "amount")
            if len({entry[4] for entry in intervals}) != 1:
                raise ValueError("selected observables have different or unspecified units; choose matching units")
            conditions = {tuple(record.get(field) for field in fields) for record in records}
            identifiers = [record.get("replica") for record in records]
            caption = "Individual observation-weighted means: "+", ".join(f"{value:.6g}" for value in means)+". "
            if self.study_protocol and all(record.get("family") != "material" for record in records) and len(conditions) == 1 and len(set(intervals)) == 1 and intervals[0][2] is not None and None not in identifiers and len(set(identifiers)) == len(records):
                result = replica_summary(means)
                caption += f"Replica mean {result['mean']:.6g}; approximate 95% Student interval [{result['lower']:.6g}, {result['upper']:.6g}]. Assumes independent replicas; coverage is unverified."
            else:
                caption += "No replica interval: conditions, bounds, cadence or independent replica identifiers do not match."
            self.comparison_plot.key = key
            self.comparison_plot.title = "Recorded replica comparison: "+key+(f" ({unit})" if unit else "")
            dt, time_unit = axes[0]
            physical_time = len(set(axes)) == 1 and type(dt) in (int, float) and isfinite(dt) and dt > 0 and time_unit
            self.comparison_plot.x_scale, self.comparison_plot.x_label = (dt, f"Time ({time_unit})") if physical_time else (1., "Step")
            windows = {(entry[0], entry[1]) for entry in intervals}
            self.comparison_plot.analysis_window = next(iter(windows)) if len(windows) == 1 else None
            self.comparison_plot.update_series(series)
            self.comparison_caption.set(caption)
            self.tabs.select(self.comparison_plot.master)
        except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
            self.status.set("Comparison could not open: "+str(exc))

    def compare_paired(self):
        selected=self.study_table.selection()
        if self.running or not self.study_protocol or not 4<=len(selected)<=16:
            self.comparison_plot.update_rows(())
            self.comparison_caption.set('No paired interval: select two conditions with 2-8 matched parents each.')
            self.status.set("Select 4-16 completed runs from a recorded protocol, with two matched conditions.")
            return
        key=self.observable.get();groups={};examples={};common=None;window=None
        try:
            for item in selected:
                record=self.study_records[item]
                if record['status']!='completed':raise ValueError("failed runs cannot enter an interval")
                condition=record.get('condition_id')
                if not condition:raise ValueError("paired comparisons require declared conditions")
                folder=self.study_folder/record['result_directory']
                metadata=json.loads((folder/'run.json').read_text())
                parent=record.get('root_name') or record.get('baseline_case')
                unit=metadata.get('units',{}).get(key)
                specification=(record.get('model'),record.get('particles'),record.get('ensemble'),
                               metadata.get('thermal_dof'),unit,metadata.get('time_unit'))
                if any(value is None or value=='' for value in specification):
                    raise ValueError("paired comparisons need model, size, ensemble, thermal count and units")
                if common is not None and specification!=common:raise ValueError("the selected model, size, ensemble or units differ")
                common=specification;dt=metadata.get('dt')
                if type(dt) not in (int,float) or not isfinite(dt) or dt<=0:raise ValueError("a positive recorded timestep is needed")
                data=Measurements(folder/'energies.csv')
                if not data.regular or data.cadence is None:raise ValueError("regular observation times are needed")
                statistic=data.statistics(key,**(record.get('analysis_window') or self.analysis_settings()))
                physical=(statistic['discard_step']*dt,statistic['end_step']*dt,data.cadence*dt)
                if window is not None and not all(isclose(a,b,rel_tol=1e-12,abs_tol=0.) for a,b in zip(physical,window)):
                    raise ValueError("paired conditions need the same physical window and observation cadence")
                window=physical;groups.setdefault(condition,[]).append((parent,statistic['mean']));examples.setdefault(condition,record['name'])
            if len(groups)!=2:raise ValueError("select exactly two declared conditions")
            first,second=groups;result=paired_summary(groups[first],groups[second])
            self.comparison_plot.key=key;self.comparison_plot.title=f"Paired run means: B - A ({common[4]})"
            self.comparison_plot.x_scale=1.;self.comparison_plot.x_label='Matched parent index'
            self.comparison_plot.analysis_window=None;self.comparison_plot.cursor=None
            self.comparison_plot.update_rows([dict(step=i+1,**{key:v}) for i,v in enumerate(result['differences'])])
            self.comparison_caption.set(f"A: {examples[first]}; B: {examples[second]}. "
                f"B - A mean {result['mean']:.6g} {common[4]}; approximate 95% paired Student interval "
                f"[{result['lower']:.6g}, {result['upper']:.6g}], {result['replicas']} matched parents. "
                "Assumes independent parents; coverage is unverified. This compares run means and does not compute stiffness.")
            self.tabs.select(self.comparison_plot.master)
        except (OSError,ValueError,KeyError,TypeError,csv.Error,OverflowError) as exc:
            self.comparison_plot.update_rows(())
            self.comparison_caption.set('No paired interval: '+str(exc))
            self.status.set('Paired comparison unavailable: '+str(exc))

    def export_video(self):
        if self.playback.trajectory is None or (self.export_thread and self.export_thread.is_alive()):
            return
        path = filedialog.asksaveasfilename(title="Export recorded frames", defaultextension=".mp4",
                                           filetypes=[("MP4 video", "*.mp4")])
        if not path:
            return
        source = self.playback.trajectory.path
        yaw, pitch, dt = self.playback.yaw, self.playback.pitch, self.playback.dt
        title = self.result_metadata.get("video_title", self.result_metadata.get("note", "MatterWeave | recorded coordinates"))
        time_unit = self.result_metadata.get("time_unit", "input time units")

        def export():
            try:
                from .media import export_movie
                export_movie(source, path, yaw=yaw, pitch=pitch, dt=dt, title=title,
                             time_unit=time_unit)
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
        self.poll_timer = None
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
        exporting = ((self.export_thread is not None and self.export_thread.is_alive()) or
                     (self.curvature.export_thread is not None and self.curvature.export_thread.is_alive()))
        if self.closing and not self.session.active and not exporting:
            self.root.destroy()
            return
        self.poll_timer = self.root.after(50, self.poll)

    def destroyed(self, event):
        if event.widget is self.root:
            for timer in (self.poll_timer, self.playback.timer):
                if timer is not None:
                    self.root.after_cancel(timer)
            self.poll_timer = self.playback.timer = None

    def close(self):
        if ((self.export_thread is not None and self.export_thread.is_alive()) or
                (self.curvature.export_thread is not None and self.curvature.export_thread.is_alive())):
            self.closing = True
            if self.session.active:
                self.session.stop()
            self.status.set("Closing when the export finishes.")
            return
        if self.session.active:
            self.closing = True
            self.stop()
        else:
            self.root.destroy()
