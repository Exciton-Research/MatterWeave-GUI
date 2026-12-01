"""Optional movie rendering from recorded coordinates; no generated dynamics."""

import hashlib
import json
from math import isfinite
from pathlib import Path

from .trajectory import Trajectory, project

PALETTE = ("#34bdb1", "#efab63", "#8ba6ed", "#d88bcb", "#afcf79")


def particle_color(label):
    return PALETTE[sum(map(ord, label)) % len(PALETTE)]


def selected_indices(count, limit):
    if count < 1 or limit < 2:
        raise ValueError("movie requires frames and a limit of at least two")
    size = min(count, limit)
    return [round(i*(count-1)/max(size-1, 1)) for i in range(size)]


def render_frame(frame, *, width=960, height=640, yaw=.6, pitch=.4, title="MatterWeave", dt=None, time_unit="input time units"):
    from PIL import Image, ImageDraw
    canvas = Image.new("RGB", (width, height), "#142633")
    draw = ImageDraw.Draw(canvas)
    particles, edges, radius = project(frame, width, height, yaw, pitch)
    for a, b in edges:
        draw.line((a[0], a[1], b[0], b[1]), fill="#506a7a", width=2)
    for x, y, z, label in particles:
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=particle_color(label), outline="#d3eeeb")
    draw.text((24, 20), title[:110], fill="#ffffff")
    caption = f"Step {frame.step} | {len(frame.positions)} particle centers"
    if dt is not None:
        caption += f" | t = {frame.step*dt:.5g} ({time_unit})"
    draw.text((24, 42), caption, fill="#c3d4de")
    draw.text((24, height-27), "Recorded frames | display radii arbitrary | periodic axes wrapped", fill="#c3d4de")
    return canvas


def export_movie(trajectory_path, destination, *, fps=24, max_frames=600, yaw=.6, pitch=.4,
                 title="MatterWeave", dt=None, time_unit="input time units"):
    """Write an MP4 and a receipt containing every selected source step."""
    import imageio_ffmpeg
    if type(fps) is not int or fps < 1 or type(max_frames) is not int:
        raise ValueError("movie frame rate and frame limit must be positive integers")
    if dt is not None and (not isinstance(dt, (float, int)) or not isfinite(dt) or dt <= 0):
        raise ValueError("movie time labels require a positive constant timestep")
    destination = Path(destination)
    if destination.suffix.lower() != ".mp4":
        raise ValueError("movie output must have an .mp4 extension")
    receipt = destination.with_suffix(".mp4.json")
    # Exclusive reservation protects existing videos and receipts.
    with destination.open("xb"):
        pass
    writer = None
    own_receipt = False
    try:
        if receipt.exists():
            raise FileExistsError(str(receipt))
        trajectory = Trajectory(trajectory_path)
        indices = selected_indices(len(trajectory), max_frames)
        writer = imageio_ffmpeg.write_frames(str(destination), (960, 640), fps=fps,
                                           codec="libx264", pix_fmt_out="yuv420p", ffmpeg_log_level="error")
        writer.send(None)
        for snapshot in trajectory.iter_frames(indices):
            frame = render_frame(snapshot, yaw=yaw, pitch=pitch, title=title, dt=dt, time_unit=time_unit)
            writer.send(frame.tobytes())
        writer.close()
        writer = None
        digest = hashlib.sha256()
        with Path(trajectory_path).open("rb") as stream:
            for block in iter(lambda: stream.read(1024*1024), b""):
                digest.update(block)
        record = dict(trajectory_sha256=digest.hexdigest(), source_frames=len(trajectory),
                      frame_indices=indices, steps=[trajectory.steps[i] for i in indices], fps=fps,
                      dt=dt, time_unit=time_unit, yaw=yaw, pitch=pitch, title=title, interpolation=False,
                      timing="Recorded frames at constant display fps; source step gaps may differ.")
        with receipt.open("x", encoding="ascii") as stream:
            own_receipt = True
            json.dump(record, stream, indent=2)
            stream.write("\n")
        return record
    except BaseException:
        if writer is not None:
            writer.close()
        destination.unlink(missing_ok=True)
        if own_receipt:
            receipt.unlink(missing_ok=True)
        raise
