"""Read saved measurements with a bounded, full-run display sample."""

import csv
from pathlib import Path

from .media import selected_indices
from .session import Samples


def load_samples(path, limit=1200):
    path = Path(path)
    with path.open(newline="") as stream:
        count = sum(1 for _ in csv.DictReader(stream))
    if not count:
        raise ValueError("result has no measurements")
    indices = set(selected_indices(count, limit))
    samples = Samples(limit=limit)
    with path.open(newline="") as stream:
        for index, row in enumerate(csv.DictReader(stream)):
            if index in indices:
                samples.add(row)
    return samples
