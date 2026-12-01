"""File-backed playback of the engine's unwrapped custom dumps and plain XYZ."""

from dataclasses import dataclass
from bisect import bisect_left
import gzip
from itertools import product
from math import cos, floor, isfinite, sin
from pathlib import Path
import re


@dataclass(frozen=True)
class Snapshot:
    step: int
    positions: tuple
    labels: tuple
    cell: object = None
    origin: tuple = (0., 0., 0.)

    def visible_positions(self):
        if self.cell is None:
            return self.positions
        result = []
        for position in self.positions:
            fractional = self.cell.fractional(tuple(p-o for p, o in zip(position, self.origin)))
            wrapped = tuple(v-floor(v) if periodic else v
                            for v, periodic in zip(fractional, self.cell.periodic))
            result.append(tuple(v+o for v, o in zip(self.cell.cartesian(wrapped), self.origin)))
        return tuple(result)

    def corners(self):
        if self.cell is None:
            return ()
        return tuple(tuple(v+o for v, o in zip(self.cell.cartesian(p), self.origin))
                     for p in product((0., 1.), repeat=3))


def _line(stream):
    line = stream.readline()
    if not line or not line.endswith(b"\n"):
        raise ValueError("trajectory ends in an incomplete frame")
    return line.decode("ascii").strip()


def _position(values):
    position = tuple(float(v) for v in values)
    if len(position) != 3 or not all(isfinite(v) for v in position):
        raise ValueError("trajectory positions must contain three finite coordinates")
    return position


def _read(stream, xyz, max_atoms):
    first = _line(stream)
    if xyz:
        count = int(first)
        comment = _line(stream)
        match = re.search(r"Timestep:\s*(\d+)", comment)
        if match is None:
            raise ValueError("XYZ playback requires the engine's Timestep comment")
        step = int(match[1])
        cell, origin = None, (0., 0., 0.)
    else:
        if first != "ITEM: TIMESTEP":
            raise ValueError("expected a MatterWeave custom trajectory or XYZ file")
        step = int(_line(stream))
        if _line(stream) != "ITEM: NUMBER OF ATOMS":
            raise ValueError("trajectory has no atom count")
        count = int(_line(stream))
        header = _line(stream).split()
        if header[:3] != ["ITEM:", "BOX", "BOUNDS"]:
            raise ValueError("trajectory has no supported box bounds")
        tilted = header[3:6] == ["xy", "xz", "yz"]
        flags = header[6:] if tilted else header[3:]
        if len(flags) != 3 or any(flag not in ("pp", "ff", "ss", "mm") for flag in flags):
            raise ValueError("unsupported trajectory box convention")
        bounds = [tuple(float(v) for v in _line(stream).split()) for _ in range(3)]
        if any(len(b) != (3 if tilted else 2) or not all(map(isfinite, b)) for b in bounds):
            raise ValueError("invalid trajectory box bounds")
        xy, xz, yz = (bounds[0][2], bounds[1][2], bounds[2][2]) if tilted else (0., 0., 0.)
        xlo = bounds[0][0]-min(0., xy, xz, xy+xz)
        xhi = bounds[0][1]-max(0., xy, xz, xy+xz)
        ylo, yhi = bounds[1][0]-min(0., yz), bounds[1][1]-max(0., yz)
        origin = (xlo, ylo, bounds[2][0])
        from matterweave import Cell
        cell = Cell((xhi-xlo, yhi-ylo, bounds[2][1]-bounds[2][0]),
                    (xy, xz, yz), tuple(flag == "pp" for flag in flags))
        fields = _line(stream).split()
        if fields[:2] != ["ITEM:", "ATOMS"]:
            raise ValueError("trajectory has no atom columns")
        fields = fields[2:]
        if not set(("id", "type", "xu", "yu", "zu")).issubset(fields):
            raise ValueError("playback requires id, type and unwrapped xu/yu/zu columns")
    if not 0 < count <= max_atoms:
        raise ValueError(f"playback supports between 1 and {max_atoms} particles per frame")
    rows = []
    for index in range(count):
        row = _line(stream).split()
        if xyz:
            if len(row) != 4:
                raise ValueError("plain XYZ playback requires label and x/y/z")
            rows.append((index, row[0], _position(row[1:])))
        else:
            if len(row) != len(fields):
                raise ValueError("trajectory atom row has the wrong number of columns")
            values = dict(zip(fields, row))
            rows.append((int(values["id"]), str(int(values["type"])),
                         _position(values[k] for k in ("xu", "yu", "zu"))))
    rows.sort(key=lambda row: row[0])
    if len({row[0] for row in rows}) != count:
        raise ValueError("trajectory repeats a particle ID")
    return Snapshot(step, tuple(row[2] for row in rows), tuple(row[1] for row in rows), cell, origin)


class Trajectory:
    """Index complete saved frames without retaining their particle arrays."""

    def __init__(self, path, *, max_atoms=10000, max_frames=100000):
        self.path = Path(path)
        self.xyz = self.path.name.lower().endswith((".xyz", ".xyz.gz"))
        self.max_atoms = max_atoms
        self.offsets, self.steps = [], []
        with self.open() as stream:
            while stream.peek(1):
                if len(self.offsets) >= max_frames:
                    raise ValueError(f"playback supports at most {max_frames} saved frames")
                offset = stream.tell()
                frame = _read(stream, self.xyz, max_atoms)
                if self.steps and frame.step <= self.steps[-1]:
                    raise ValueError("trajectory steps must increase; open each restarted run separately")
                self.offsets.append(offset)
                self.steps.append(frame.step)
        if not self.offsets:
            raise ValueError("trajectory contains no frames")

    def __len__(self):
        return len(self.offsets)

    def nearest_index(self, step):
        index = bisect_left(self.steps, step)
        if index == len(self.steps):
            return index-1
        if index and step-self.steps[index-1] <= self.steps[index]-step:
            return index-1
        return index

    def __getitem__(self, index):
        with self.open() as stream:
            stream.seek(self.offsets[index])
            return _read(stream, self.xyz, self.max_atoms)

    def iter_frames(self, indices=None):
        """Read increasing selected frames through one stream, including gzip."""
        selection = range(len(self)) if indices is None else indices
        previous = -1
        with self.open() as stream:
            for index in selection:
                if type(index) is not int or not 0 <= index < len(self) or index <= previous:
                    raise ValueError("selected frame indices must increase within the trajectory")
                stream.seek(self.offsets[index])
                yield _read(stream, self.xyz, self.max_atoms)
                previous = index

    def open(self):
        return gzip.open(self.path, "rb") if self.path.suffix == ".gz" else self.path.open("rb")


def project(frame, width, height, yaw=.6, pitch=.4):
    """Orthographic centers and cell edges, shared by desktop and movie export."""
    positions, corners = frame.visible_positions(), frame.corners()
    bounds = corners if corners and all(frame.cell.periodic) else positions+corners
    center = tuple((min(p[i] for p in bounds)+max(p[i] for p in bounds))/2 for i in range(3))

    def rotate(position):
        x, y, z = (p-c for p, c in zip(position, center))
        x, z = cos(yaw)*x+sin(yaw)*z, -sin(yaw)*x+cos(yaw)*z
        return x, cos(pitch)*y-sin(pitch)*z, sin(pitch)*y+cos(pitch)*z

    rotated = [rotate(p) for p in bounds]
    extent = max(max(abs(p[0]), abs(p[1])) for p in rotated)
    scale = .38*min(width, height)/max(extent, 1e-6)

    def screen(p):
        x, y, z = rotate(p)
        return width/2+scale*x, height/2-scale*y, z

    particles = sorted(((*screen(p), label) for p, label in zip(positions, frame.labels)), key=lambda row: row[2])
    vertices = [screen(p) for p in corners]
    edges = [(vertices[a], vertices[b]) for a in range(len(vertices)) for b in range(a+1, len(vertices))
             if (a^b) in (1, 2, 4)]
    return particles, edges, max(2., min(10., scale*.16))
