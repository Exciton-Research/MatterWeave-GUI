"""Native desktop convergence plots; optional scientific figure export."""

from math import log10
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .curvature import export_csv, export_figure, load_analysis
from .science import interval_text

COLORS = ('#117c78', '#b15427', '#466bc1', '#8359a0', '#65752f')


class CurvaturePlot(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, background='white', highlightthickness=0, height=220)
        self.view = None
        self.bind('<Configure>', lambda event: self.draw())

    def draw(self):
        self.delete('all')
        if not self.view:
            return
        view = self.view; width = self.winfo_width(); height = self.winfo_height()
        if width < 160 or height < 120:
            return
        values = [v for c in view['curves'] for v in c['points']] + view['references']
        low = min(v['lower'] for v in values); high = max(v['upper'] for v in values)
        pad = max((high-low)*.12, .01); low -= pad; high += pad
        ticks = [low+(high-low)*i/3 for i in range(4)]
        labels = [f'{v:.5g}' for v in ticks]
        from tkinter import font
        face = font.nametofont('TkDefaultFont')
        left = max(60, max(face.measure(label) for label in labels)+20)
        right = width-20; top = 22; bottom = height-48
        xs = sorted({p['parameter'] for c in view['curves'] for p in c['points']})
        xmin, xmax = log10(xs[0]), log10(xs[-1])
        if xmin == xmax:
            xmin -= .5; xmax += .5
        xp = lambda v: left+(log10(v)-xmin)/(xmax-xmin)*(right-left)
        yp = lambda v: bottom-(v-low)/(high-low)*(bottom-top)
        for value, label in zip(ticks, labels):
            y = yp(value); self.create_line(left, y, right, y, fill='#e5e9ec')
            self.create_text(left-9, y, text=label, anchor='e', tags='ylabel')
        self.create_text(left, 9, text='GPa', anchor='w', fill='#607180')
        for index, ref in enumerate(view['references']):
            color = COLORS[(index+len(view['curves'])) % len(COLORS)]
            self.create_rectangle(left, yp(ref['upper']), right, yp(ref['lower']),
                                  fill=color, stipple='gray12', outline='', tags='reference')
            self.create_line(left, yp(ref['mean']), right, yp(ref['mean']), fill=color, dash=(5, 4), tags='reference')
        for index, curve in enumerate(view['curves']):
            color = COLORS[index % len(COLORS)]; line = []
            for point in curve['points']:
                x = xp(point['parameter']); y = yp(point['mean']); line += [x, y]
                a, b = yp(point['lower']), yp(point['upper'])
                self.create_line(x, a, x, b, fill=color, width=2, tags='interval')
                for bound in (a, b):
                    self.create_line(x-4, bound, x+4, bound, fill=color, tags='interval')
                self.create_oval(x-3, y-3, x+3, y+3, fill=color, outline=color, tags='mean')
            if len(line) > 2:
                self.create_line(*line, fill=color, width=2)
        self.create_line(left, top, left, bottom, right, bottom, fill='#607180')
        for x in xs:
            self.create_text(xp(x), bottom+13, text=f'{x:g}', tags='xtick')
        self.create_text((left+right)/2, height-9, text=view['xlabel']+'; logarithmic axis', tags='xlabel')


class CurvatureView(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=10)
        self.entries = {}; self.events = Queue(); self.export_thread = None; self.after_id = None
        bar = ttk.Frame(self); bar.pack(fill='x')
        ttk.Button(bar, text='Open curvature analysis...', command=self.open).pack(side='left')
        self.csv_button = ttk.Button(bar, text='Export CSV...', command=self.save_csv, state='disabled')
        self.csv_button.pack(side='left', padx=6)
        self.figure_button = ttk.Button(bar, text='Export figure...', command=self.save_figure, state='disabled')
        self.figure_button.pack(side='left')
        self.choice = tk.StringVar(); self.mode = tk.StringVar()
        self.condition_box = ttk.Combobox(self, textvariable=self.choice, state='readonly')
        self.condition_box.pack(fill='x', pady=(8, 4)); self.condition_box.bind('<<ComboboxSelected>>', lambda event: self.select())
        self.mode_box = ttk.Combobox(self, textvariable=self.mode, state='readonly')
        self.mode_box.pack(fill='x', pady=(0, 5)); self.mode_box.bind('<<ComboboxSelected>>', lambda event: self.show())
        self.footer = ttk.Label(self, text='Open a complete saved copper ensemble analysis.json, or the earlier response report.',
                                justify='left', wraplength=600)
        self.footer.pack(side='bottom', fill='x', pady=(7, 0))
        body = ttk.Panedwindow(self, orient='vertical'); body.pack(fill='both', expand=True)
        self.plot = CurvaturePlot(body); body.add(self.plot, weight=3)
        table = ttk.Frame(body); body.add(table, weight=2)
        table.rowconfigure(0, weight=1); table.columnconfigure(0, weight=1)
        self.table = ttk.Treeview(table, columns=('parameter', 'estimate'), show='tree headings', height=5)
        for key, title, width in (('#0', 'Estimator or paired diagnostic', 270), ('parameter', 'h / width / margin', 130),
                                   ('estimate', 'Mean [pointwise 95% interval], GPa', 330)):
            self.table.heading(key, text=title); self.table.column(key, width=width, stretch=False)
        y = ttk.Scrollbar(table, orient='vertical', command=self.table.yview)
        x = ttk.Scrollbar(table, orient='horizontal', command=self.table.xview)
        self.table.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.table.grid(row=0, column=0, sticky='nsew'); y.grid(row=0, column=1, sticky='ns'); x.grid(row=1, column=0, sticky='ew')
        self.bind('<Configure>', lambda event: self.footer.configure(wraplength=max(120, event.width-20)))
        self.bind('<Destroy>', self.destroyed, add='+')

    def open(self):
        path = filedialog.askopenfilename(title='Open saved curvature analysis', filetypes=[('Scientific analysis', '*.json')])
        if path:
            try:
                self.load(path)
            except (ValueError, KeyError, TypeError, OSError) as error:
                messagebox.showerror('Cannot read scientific analysis', str(error))

    def load(self, path):
        entries = load_analysis(path)
        self.entries = {entry['label']: entry for entry in entries}
        self.condition_box['values'] = tuple(self.entries); self.choice.set(entries[0]['label']); self.select()
        self.csv_button.configure(state='normal'); self.figure_button.configure(state='normal')

    def select(self):
        modes = self.entries[self.choice.get()]['modes']; previous = self.mode.get()
        self.mode_box['values'] = tuple(modes); self.mode.set(previous if previous in modes else next(iter(modes))); self.show()

    def show(self):
        entry = self.entries[self.choice.get()]; view = entry['modes'][self.mode.get()]
        self.plot.view = view; self.plot.draw(); self.table.delete(*self.table.get_children())
        for kind, groups in (('Curve', view['curves']), ('Band', view['references'])):
            for index, group in enumerate(groups):
                tag = kind+str(index)
                self.table.tag_configure(tag, foreground=COLORS[(index+(len(view['curves']) if kind == 'Band' else 0)) % len(COLORS)])
                for value in group['points'] if kind == 'Curve' else [group]:
                    self.table.insert('', 'end', text=kind+': '+group['label'],
                        values=(f"{value['parameter']:g}" if kind == 'Curve' else 'Reference', interval_text(value)), tags=(tag,))
        for check in entry['checks']:
            status = 'Within margin' if check['within_margin'] else 'Not established'
            self.table.insert('', 'end', text=status+': '+check['name'], values=(f"+/-{check['margin']:g} GPa", interval_text(check)))
        self.footer.configure(text=entry['note'])

    def save_csv(self):
        path = filedialog.asksaveasfilename(defaultextension='.csv', filetypes=[('Comma separated values', '*.csv')])
        if path:
            try:
                export_csv(self.entries[self.choice.get()], self.mode.get(), path)
                self.footer.configure(text='Saved '+str(path)+'\n'+self.entries[self.choice.get()]['note'])
            except OSError as error:
                messagebox.showerror('Cannot save CSV', str(error))

    def save_figure(self):
        if self.export_thread and self.export_thread.is_alive():
            return
        path = filedialog.asksaveasfilename(defaultextension='.png', filetypes=[('PNG', '*.png'), ('PDF', '*.pdf'), ('SVG', '*.svg')])
        if not path:
            return
        entry = self.entries[self.choice.get()]; mode = self.mode.get()
        def work():
            try:
                export_figure(entry, mode, Path(path)); self.events.put('Saved figure '+str(path))
            except ImportError:
                self.events.put("Figure export requires: pip install 'matterweave-gui[plots]'")
            except Exception as error:
                self.events.put('Figure export failed: '+str(error))
        self.figure_button.configure(state='disabled'); self.export_thread = Thread(target=work, daemon=True)
        self.export_thread.start(); self.after_id = self.after(100, self.poll)

    def poll(self):
        self.after_id = None
        try:
            result = self.events.get_nowait()
        except Empty:
            self.after_id = self.after(100, self.poll); return
        self.figure_button.configure(state='normal'); self.footer.configure(text=result+'\n'+self.entries[self.choice.get()]['note'])

    def destroyed(self, event):
        if event.widget is self and self.after_id:
            self.after_cancel(self.after_id); self.after_id = None
