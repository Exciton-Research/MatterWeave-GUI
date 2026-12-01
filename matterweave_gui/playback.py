"""Tk particle-center playback, independent of optional video libraries."""

import tkinter as tk
from tkinter import ttk

from .media import particle_color
from .trajectory import Trajectory, project


class Playback(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.trajectory = None
        self.time_unit = "input units"
        self.playing = False
        self.timer = None
        self.on_frame = None
        self.yaw, self.pitch = .6, .4
        self.position = tk.DoubleVar(value=0)
        self.caption = tk.StringVar(value="Run a simulation or open a saved result to see recorded particles.")
        self.canvas = tk.Canvas(self, background="#142633", highlightthickness=0, height=350)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.canvas.bind("<ButtonPress-1>", self.drag_start)
        self.canvas.bind("<B1-Motion>", self.drag)
        controls = ttk.Frame(self, padding=(8, 12))
        controls.pack(fill="x")
        self.button = ttk.Button(controls, text="Play", command=self.toggle, state="disabled")
        self.button.pack(side="left")
        self.scale = ttk.Scale(controls, variable=self.position, from_=0, to=1,
                               command=lambda value: self.draw())
        self.scale.pack(side="left", fill="x", expand=True, padx=12)
        ttk.Label(self, textvariable=self.caption, wraplength=740).pack(anchor="w", padx=8)
        ttk.Label(self, text="Drag to rotate. Colors identify types/labels; display radii are arbitrary.",
                  foreground="#607180").pack(anchor="w", padx=8, pady=8)

    def load(self, path, dt=None, time_unit="input units"):
        trajectory = Trajectory(path)
        self.clear()
        self.trajectory, self.dt = trajectory, dt
        self.time_unit = time_unit
        self.scale.configure(to=max(1, len(trajectory)-1))
        self.button.configure(state="normal")
        self.position.set(0)
        self.draw()

    def clear(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
        self.playing = False
        self.trajectory = None
        self.button.configure(text="Play", state="disabled")
        self.caption.set("Waiting for a completed trajectory. Live measurements remain available.")
        self.canvas.delete("all")

    def draw(self):
        self.canvas.delete("all")
        if self.trajectory is None:
            return
        index = min(len(self.trajectory)-1, max(0, round(self.position.get())))
        frame = self.trajectory[index]
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width < 10 or height < 10:
            return
        particles, edges, radius = project(frame, width, height, self.yaw, self.pitch)
        for a, b in edges:
            self.canvas.create_line(a[0], a[1], b[0], b[1], fill="#506a7a", width=2)
        for x, y, z, label in particles:
            self.canvas.create_oval(x-radius, y-radius, x+radius, y+radius,
                                    fill=particle_color(label), outline="#d3eeeb")
        text = f"Frame {index+1}/{len(self.trajectory)} | step {frame.step} | {len(particles)} particle centers"
        if self.dt is not None:
            text += f" | t = {frame.step*self.dt:.5g} ({self.time_unit})"
        self.caption.set(text)
        if self.on_frame is not None:
            self.on_frame(frame.step)

    def seek_step(self, step):
        if self.trajectory is not None:
            self.position.set(self.trajectory.nearest_index(step))
            self.draw()

    def drag_start(self, event):
        self._drag = event.x, event.y

    def drag(self, event):
        x, y = self._drag
        self.yaw += (event.x-x)*.01
        self.pitch += (event.y-y)*.01
        self._drag = event.x, event.y
        self.draw()

    def toggle(self):
        self.playing = not self.playing
        self.button.configure(text="Pause" if self.playing else "Play")
        if self.playing:
            if round(self.position.get()) >= len(self.trajectory)-1:
                self.position.set(0)
            self.timer = self.after(100, self.advance)
        elif self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None

    def advance(self):
        self.timer = None
        if not self.playing or self.trajectory is None:
            return
        index = round(self.position.get())+1
        if index >= len(self.trajectory):
            self.playing = False
            self.button.configure(text="Play")
            return
        self.position.set(index)
        self.draw()
        self.timer = self.after(100, self.advance)
