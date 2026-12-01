#!/usr/bin/env python3
"""Verify published hashes, archived coordinates and decoded movie counts."""

import argparse
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import numpy as np

from run import sha
from matterweave_gui.trajectory import Trajectory


def verify(folder):
    report = json.loads((folder/"report.json").read_text())
    summary = json.loads((folder/"summary.json").read_text())
    for name, digest in report["artifacts"].items():
        if sha(folder/name) != digest:
            raise ValueError("published artifact differs: "+name)
    results = {}
    for name in report["selected_cases"]:
        receipt = json.loads((folder/(name+".mp4.json")).read_text())
        with TemporaryDirectory(prefix="matterweave-movie-") as tmp:
            destination = Path(tmp)
            with tarfile.open(folder/(name+".tar.gz")) as archive:
                for member in archive.getmembers():
                    relative = Path(member.name)
                    if relative.is_absolute() or ".." in relative.parts or not (member.isfile() or member.isdir()):
                        raise ValueError("archive contains an unsupported path or link")
                    path = destination/relative
                    if member.isdir():
                        path.mkdir(parents=True, exist_ok=True)
                    else:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with archive.extractfile(member) as source, path.open("wb") as output:
                            while block := source.read(1024*1024):
                                output.write(block)
            source = destination/"raw"/name
            trajectory = source/"trajectory.dump"
            if sha(trajectory) != receipt["trajectory_sha256"]:
                raise ValueError("movie source hash differs")
            frame = Trajectory(trajectory)[-1]
            with np.load(source/"checkpoint.npz", allow_pickle=False) as checkpoint:
                if not np.array_equal(np.array(frame.positions), checkpoint["positions"]):
                    raise ValueError("archived final coordinates differ from the saved checkpoint")
            record = next(r for r in summary["cases"] if r["name"] == name)
            for filename, digest in record["output_sha256"].items():
                if sha(source/filename) != digest:
                    raise ValueError("archived raw output differs: "+filename)
        count, duration = imageio_ffmpeg.count_frames_and_secs(str(folder/(name+".mp4")))
        if count != len(receipt["steps"]) or abs(duration-count/receipt["fps"]) > .02:
            raise ValueError("decoded movie frame count or duration differs")
        results[name] = dict(decoded_frames=count, duration_seconds=duration, final_step=frame.step,
                             final_positions_match_checkpoint=True)
    return dict(passed=True, report_sha256=sha(folder/"report.json"), movies=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = verify(args.folder)
    text = json.dumps(result, indent=2)+"\n"
    if args.out:
        with args.out.open("x") as stream:
            stream.write(text)
    print(text, end="")


if __name__ == "__main__":
    main()
