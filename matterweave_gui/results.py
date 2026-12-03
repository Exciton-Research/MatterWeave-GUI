"""Read saved measurements with a bounded, full-run display sample."""

import csv
import gzip
from bisect import bisect_right
from math import isfinite, sqrt
from pathlib import Path
from statistics import mean, stdev

from .media import selected_indices
from .session import Samples


def _numeric(row):
    values = {key: float(value) for key, value in row.items()
              if key != "stage" and key is not None and value not in (None, "")}
    if not all(map(isfinite, values.values())):
        raise ValueError("measurements contain a nonfinite value")
    values["step"] = int(row["step"])
    if row.get("stage"):
        values["stage"] = row["stage"]
    return values


class Measurements:
    """Sparse CSV index: exact cursor values without retaining every row."""

    def __init__(self, path, *, require_total=True):
        self.path = Path(path)
        if not self.path.exists() and self.path.with_suffix(self.path.suffix+".gz").exists():
            self.path = self.path.with_suffix(self.path.suffix+".gz")
        self.anchors, self.offsets = [], []
        self.count, self.first_step, self.last_step = 0, None, None
        self.cadence = None
        regular = True
        with self.open() as stream:
            reader = csv.DictReader(iter(stream.readline, ""))
            self.fields = reader.fieldnames
            required={"step", "total"} if require_total else {"step"}
            if not self.fields or not required.issubset(self.fields):
                raise ValueError("result needs step and total energy columns")
            while True:
                offset = stream.tell()
                try:
                    row = next(reader)
                except StopIteration:
                    break
                step = int(row["step"])
                if self.last_step is not None:
                    if step < self.last_step:
                        raise ValueError("measurement steps must not decrease")
                    gap = step-self.last_step
                    if self.cadence is None:
                        self.cadence = gap
                    elif self.cadence != gap:
                        regular = False
                    if gap == 0:
                        regular = False
                if self.count % 256 == 0:
                    self.anchors.append(step)
                    self.offsets.append(offset)
                if self.first_step is None:
                    self.first_step = step
                self.last_step = step
                self.count += 1
        if not self.count:
            raise ValueError("result has no measurements")
        self.regular = regular and bool(self.cadence)

    def open(self):
        if self.path.suffix == ".gz":
            return gzip.open(self.path, "rt", newline="", encoding="utf-8")
        return self.path.open(newline="", encoding="utf-8")

    def rows(self):
        with self.open() as stream:
            yield from csv.DictReader(stream)

    def sample(self, limit=1200):
        indices = set(selected_indices(self.count, limit))
        samples = Samples(limit=limit)
        for index, row in enumerate(self.rows()):
            if index in indices:
                samples.add(row)
        return samples

    def at_step(self, step):
        anchor = max(0, bisect_right(self.anchors, step)-1)
        before = None
        with self.open() as stream:
            stream.seek(self.offsets[anchor])
            reader = csv.DictReader(iter(stream.readline, ""), fieldnames=self.fields)
            for raw in reader:
                current = _numeric(raw)
                if current["step"] > step:
                    if before is None or current["step"]-step < step-before["step"]:
                        return current
                    return before
                before = current
        return before

    def statistics(self, key, *, discard_step=0, end_step=None, block_steps=None):
        if key not in self.fields or key == "stage":
            raise ValueError("choose a numeric measurement present in this run")
        end = self.last_step+max(self.cadence or 1, 1) if end_step is None else end_step
        if end <= discard_step or block_steps is not None and block_steps < 1:
            raise ValueError("analysis needs an increasing step interval and positive block length")
        if block_steps and (end-discard_step)/block_steps > 10000:
            raise ValueError("choose a longer block length (at most 10,000 blocks)")
        count, average, m2 = 0, 0., 0.
        blocks = {}
        for raw in self.rows():
            step = int(raw["step"])
            if not discard_step <= step < end or raw.get(key) in (None, ""):
                continue
            value = float(raw[key])
            if not isfinite(value):
                raise ValueError("measurements contain a nonfinite value")
            count += 1
            difference = value-average
            average += difference/count
            m2 += difference*(value-average)
            if block_steps:
                index = (step-discard_step)//block_steps
                center, size = blocks.get(index, (0., 0))
                blocks[index] = center+(value-center)/(size+1), size+1
        if not count:
            raise ValueError("the selected interval has no observations")
        if not isfinite(average) or not isfinite(m2):
            raise ValueError("observations exceed the analysis numerical range")
        coverage = min(end, self.last_step+max(self.cadence or 1, 1))
        complete = [center for index, (center, size) in sorted(blocks.items())
                    if discard_step+(index+1)*block_steps <= coverage] if block_steps else []
        if not all(map(isfinite, complete)):
            raise ValueError("block means exceed the analysis numerical range")
        return dict(mean=average, observations=count, sample_sd=sqrt(max(0., m2/(count-1))) if count > 1 else None,
                    block_means=complete, blocks=len(complete), regular_observations=self.regular,
                    block_standard_error=stdev(complete)/sqrt(len(complete)) if len(complete) >= 2 and self.regular else None,
                    discard_step=discard_step, end_step=end)


def replica_summary(values):
    """Pointwise Student interval across independently identified replicas."""
    values = list(map(float, values))
    if len(values) < 2 or not all(map(isfinite, values)):
        raise ValueError("at least two finite replica means are needed")
    critical = (12.706205, 4.302653, 3.182446, 2.776445, 2.570582, 2.446912, 2.364624,
                2.306004, 2.262157, 2.228139, 2.200985, 2.178813, 2.160369, 2.144787,
                2.131450, 2.119905, 2.109816, 2.100922, 2.093024, 2.085963, 2.079614,
                2.073873, 2.068658, 2.063899, 2.059539, 2.055529, 2.051831, 2.048407,
                2.045230, 2.042272)
    degrees = min(len(values)-1, 30)
    center = mean(values)
    scale = max(map(abs,values))
    # Scaling avoids variance overflow and underflow on older Python versions.
    half = (critical[degrees-1]*stdev(v/scale for v in values)/sqrt(len(values)))*scale if scale else 0.
    if not all(map(isfinite,(center,half,center-half,center+half))):
        raise ValueError("replica interval exceeds the finite numeric range")
    return dict(mean=center, lower=center-half, upper=center+half, replicas=len(values), degrees=degrees)


def paired_summary(left, right):
    """Compare run means using explicit parent identities, never replica numbers."""
    groups=[]
    for rows in (left,right):
        rows=list(rows);mapping={}
        for parent,value in rows:
            if not isinstance(parent,str) or not parent:
                raise ValueError("paired comparisons require explicit parent identities")
            if parent in mapping:raise ValueError("a parent occurs twice in one condition")
            mapping[parent]=float(value)
        if not 2<=len(mapping)<=8:raise ValueError("select 2-8 independent parents per condition")
        groups.append(mapping)
    a,b=groups
    if set(a)!=set(b):raise ValueError("the two conditions do not share the same parents")
    parents=sorted(a);differences=[b[parent]-a[parent] for parent in parents]
    return dict(replica_summary(differences),parents=parents,differences=differences,direction='second minus first')


def load_samples(path, limit=1200):
    return Measurements(path).sample(limit)


def sampling_diagnostics(measurements, metadata, *, discard_step=0, end_step=None, block_steps=None):
    """Summarize recorded thermal quantities without guessing missing degrees."""
    declared = metadata.get('sampling', {})
    if not isinstance(declared, dict):
        declared = {}
    dof = declared.get('thermal_dof', metadata.get('thermal_dof'))
    if type(dof) is not int or dof <= 0:
        dof = None
    target = metadata.get('target_temperature')
    if type(target) not in (int, float) or not isfinite(target) or target <= 0:
        target = None
    keys = ('temperature', 'internal_temperature', 'full_temperature', 'com_kinetic_fraction', 'com_px', 'com_py', 'com_pz')
    end = measurements.last_step+max(measurements.cadence or 1, 1) if end_step is None else end_step
    if end <= discard_step:
        raise ValueError('sampling diagnostics need an increasing step interval')
    stats = {key: [0, 0., 0., 0.] for key in keys if key in measurements.fields}
    for raw in measurements.rows():
        if not discard_step <= int(raw['step']) < end:
            continue
        for key, state in stats.items():
            if raw.get(key) in (None, ''):
                continue
            value = float(raw[key])
            if not isfinite(value):
                raise ValueError('measurements contain a nonfinite thermal quantity')
            count, average, m2, maximum = state
            count += 1; delta = value-average; average += delta/count; m2 += delta*(value-average)
            if not isfinite(average) or not isfinite(m2):
                raise ValueError('thermal observations exceed the analysis numerical range')
            state[:] = count, average, m2, max(maximum, abs(value))
    observed = {key: dict(observations=n, mean=avg, sample_variance=max(0., m2/(n-1)) if n > 1 else None,
                         maximum_absolute=maximum) for key, (n, avg, m2, maximum) in stats.items() if n}
    try:
        expected = 2*target**2/dof if target is not None and dof is not None else None
    except OverflowError as exc:
        raise ValueError('thermal target exceeds the analysis numerical range') from exc
    if expected is not None and (not isfinite(expected) or expected <= 0):
        raise ValueError('thermal target exceeds the analysis numerical range')
    internal = observed.get('internal_temperature', {})
    variance = internal.get('sample_variance')
    return dict(thermal_dof=dof, momentum_policy=str(declared.get('momentum') or 'not recorded'),
                temperature_kind=str(declared.get('temperature_kind') or 'not recorded'), target_temperature=target,
                discard_step=discard_step, end_step=end, observed=observed,
                expected_internal_temperature_variance=expected,
                kinetic_variance_ratio=variance/expected if variance is not None and expected is not None else None,
                note='Variance ratios are sampling diagnostics; observations are correlated. They do not certify equilibration or supply independent replica counts.')


def sampling_caption(record):
    dof = record['thermal_dof']
    lines = ['Declared thermal degrees: '+(str(dof) if dof is not None else 'not recorded'),
             'Momentum policy: '+record['momentum_policy'],
             f"Selected steps [{record['discard_step']}, {record['end_step']})"]
    for key, label in (('temperature', 'Reported temperature'), ('internal_temperature', 'Internal temperature'),
                       ('full_temperature', 'Full 3N temperature'), ('com_kinetic_fraction', 'COM kinetic fraction')):
        value = record['observed'].get(key)
        lines.append(label+(': mean %.6g; maximum |value| %.6g; %d observations' % (value['mean'], value['maximum_absolute'], value['observations']) if value else ': not recorded'))
    momenta = [record['observed'][key]['maximum_absolute'] for key in ('com_px', 'com_py', 'com_pz') if key in record['observed']]
    lines.append('Maximum absolute momentum component: '+(f'{max(momenta):.6g}' if len(momenta) == 3 else 'not recorded'))
    ratio = record['kinetic_variance_ratio']
    lines.append('Internal-temperature variance / canonical 2*Ttarget^2/g: '+(f'{ratio:.6g}' if ratio is not None else 'unavailable; needs internal temperature, declared degrees and target'))
    lines.append(record['note'])
    return '\n'.join(lines)
