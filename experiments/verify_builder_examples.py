#!/usr/bin/env python3
"""Recalculate the published example checks from complete recorded files."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from math import cos, sqrt
from pathlib import Path

from matterweave_gui.trajectory import Trajectory


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rows(path):
    content = gzip.decompress(path.read_bytes())
    return content, [{k: float(v) for k, v in row.items()}
                     for row in csv.DictReader(io.StringIO(content.decode('ascii')))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory
    result = json.loads((root/'results.json').read_text())
    if not result['passed']:
        raise ValueError('The recorded example run did not complete')
    checked = []
    for name, example in result['examples'].items():
        errors = []
        for label, run in zip(('primary', 'half-timestep'), example['runs']):
            folder = root/name/label
            raw, values = rows(folder/'energies.csv.gz')
            assert digest(raw) == run['measurements_sha256']
            assert int(values[-1]['step']) == run['steps']
            assert len(values) == run['steps']+1 == run['observations']
            initial = values[0]['total']
            drift = max(abs(row['total']-initial) for row in values)/abs(initial)
            assert abs(drift-run['max_relative_total_energy_change']) < 1e-13
            assert digest(gzip.decompress((folder/'trajectory.dump.gz').read_bytes())) == run['trajectory_sha256']
            input_path = root/'inputs'/(name+'-'+label+'.json')
            assert digest(input_path.read_bytes()) == run['input_sha256']
            trajectory = Trajectory(folder/'trajectory.dump.gz')
            assert len(trajectory) == run['recorded_frames'] == 201
            assert len(trajectory[-1].positions) == example['particles']
            if name == 'bonded':
                error = max(abs(sqrt(sum((x-y)**2 for x, y in zip(frame.positions[0], frame.positions[1])))
                                -(1+.2*cos(2*frame.step*run['dt'])))
                            for frame in trajectory.iter_frames(range(len(trajectory))))
                assert abs(error-run['max_analytic_separation_error']) < 1e-12
                errors.append(error)
        if errors:
            assert errors[0] < result['criteria']['analytic_bond_error']
            assert errors[0]/errors[1] > 3.5
        if example.get('lammps'):
            _, native = rows(root/name/'primary/energies.csv.gz')
            native = {int(row['step']): row for row in native}
            _, reference = rows(root/name/'lammps/energies.csv.gz')
            difference = max(abs(native[int(row['step'])]['total']-row['total'])/example['particles'] for row in reference)
            assert abs(difference-example['lammps']['max_energy_difference_per_atom']) < 1e-13
            assert difference < result['criteria']['energy_difference_per_atom']
            a, b = Trajectory(root/name/'primary/trajectory.dump.gz')[-1], Trajectory(root/name/'lammps/trajectory.dump.gz')[-1]
            rms = sqrt(sum((x-y)**2 for p, q in zip(a.positions, b.positions) for x, y in zip(p, q))/(3*example['particles']))
            assert abs(rms-example['lammps']['endpoint_coordinate_rms']) < 1e-13
            assert rms < result['criteria']['endpoint_position_rms']
            assert digest((root/name/'lammps/in.example').read_bytes()) == example['lammps']['source_input_sha256']
        checked.append(name)
    print(json.dumps(dict(passed=True, examples=checked, numerical_results_recalculated=True,
                          raw_measurements_and_coordinates_verified=True)))


if __name__ == '__main__':
    main()
