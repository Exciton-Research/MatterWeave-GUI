#!/usr/bin/env python3
"""Reproduce the three builder examples, timestep controls and recorded movies."""

import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

import numpy as np

from matterweave.runfile import read_run
from matterweave_gui import builder, examples
from matterweave_gui.media import export_movie, render_frame, selected_indices
from matterweave_gui.trajectory import Trajectory
from matterweave_gui.workspace import Workspace

KB = 8.617343e-5
MVV2E = 1.0364269e-4
ENERGY_MATCH = 1e-5
POSITION_MATCH = 5e-4


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def finish(ws, timeout=300):
    deadline = monotonic()+timeout
    while monotonic() < deadline:
        state = ws.snapshot()
        if not state['active'] and state['status'] == 'completed':
            return state
        if state['status'] == 'failed':
            raise RuntimeError(state['error'])
        sleep(.02)
    raise RuntimeError('Simulation did not finish within the example time limit')


def records(path):
    with Path(path).open() as stream:
        return [{k: float(v) for k, v in row.items() if k != 'stage' and v != ''}
                for row in csv.DictReader(stream)]


def source_run(lmp, name, source, folder):
    """Write the same initial state and NVE Hamiltonian for the pinned source."""
    folder.mkdir()
    run = read_run(source)
    state = run.state
    copper = name == 'copper'
    bonds = [(0, 1)] if name == 'bonded' else []
    atom_style = 'full' if bonds else 'atomic'
    with (folder/'system.data').open('x') as stream:
        stream.write('Builder example, identical initial state\n\n')
        stream.write(f'{len(state.positions)} atoms\n1 atom types\n')
        if bonds:
            stream.write('1 bonds\n1 bond types\n')
        for axis, edge in zip('xyz', state.cell.lengths):
            stream.write(f'0 {edge:.17g} {axis}lo {axis}hi\n')
        mass = state.masses[0]/MVV2E if copper else state.masses[0]
        stream.write(f'\nMasses\n\n1 {mass:.17g}\n\nAtoms # {atom_style}\n\n')
        for i, position in enumerate(state.positions):
            prefix = f'{i+1} 1 1 0' if bonds else f'{i+1} 1'
            stream.write(prefix+' '+' '.join(f'{v:.17g}' for v in position)+'\n')
        stream.write('\nVelocities\n\n')
        for i, velocity in enumerate(state.velocities):
            stream.write(str(i+1)+' '+' '.join(f'{v:.17g}' for v in velocity)+'\n')
        if bonds:
            stream.write('\nBonds\n\n1 1 1 2\n')
    commands = [f'units {"metal" if copper else "lj"}', f'atom_style {atom_style}', 'boundary p p p', 'read_data system.data']
    if copper:
        potential = (source.parent/'parameters/Cu_u3.eam').resolve()
        relative = os.path.relpath(potential, folder)
        commands += ['pair_style eam', f'pair_coeff * * "{relative}"']
    elif bonds:
        commands += ['pair_style zero 2.5', 'pair_coeff * *', 'bond_style harmonic', 'bond_coeff 1 1 1']
    else:
        model = run.potentials[0]
        commands += [f'pair_style lj/cut {model.cutoff:.17g}', f'pair_coeff * * {model.epsilon:.17g} {model.sigma:.17g}', 'pair_modify shift yes']
    commands += ['neighbor 0.3 bin', 'neigh_modify every 1 delay 0 check yes', 'fix integrate all nve',
                 f'timestep {run.dt:.17g}', 'thermo 5', 'thermo_style custom step pe ke etotal temp press',
                 'compute_modify thermo_temp extra/dof 0', 'thermo_modify norm no format float %.17g',
                 'dump coordinates all custom 5 trajectory.dump id type xu yu zu',
                 'dump_modify coordinates sort id format float %.17g', f'run {run.steps}']
    (folder/'in.example').write_text('\n'.join(commands)+'\n', encoding='ascii')
    env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    with (folder/'screen.log').open('w') as stream:
        subprocess.run([str(lmp), '-in', 'in.example', '-log', 'source.log'], cwd=folder,
                       stdout=stream, stderr=subprocess.STDOUT, env=env, check=True)
    rows, reading = [], False
    for line in (folder/'source.log').read_text().splitlines():
        if line.strip().startswith('Step') and 'PotEng' in line:
            reading = True
            continue
        fields = line.split()
        if reading and len(fields) == 6:
            try:
                rows.append(list(map(float, fields)))
            except ValueError:
                reading = False
        elif reading:
            reading = False
    if not rows or int(rows[-1][0]) != run.steps:
        raise RuntimeError('The reference log lacks its completed endpoint')
    with (folder/'energies.csv').open('x', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['step', 'potential', 'kinetic', 'total', 'temperature', 'pressure'])
        for row in rows:
            if copper:
                row[4] *= KB
                row[5] /= 1.6021765e6
            writer.writerow(row)
    return records(folder/'energies.csv')


def movie(trajectory, destination, title, dt, time_unit):
    receipt = export_movie(trajectory, destination, fps=24, max_frames=201,
                           title=title, dt=dt, time_unit=time_unit)
    frames = Trajectory(trajectory)
    chosen = selected_indices(len(frames), 60)
    images = [render_frame(frame, title=title, dt=dt, time_unit=time_unit).resize((480, 320))
              for frame in frames.iter_frames(chosen)]
    images[0].save(destination.with_suffix('.gif'), save_all=True, append_images=images[1:],
                   duration=80, loop=0, optimize=True)
    images[len(images)//2].save(destination.with_suffix('.png'))
    return dict(frames=len(receipt['frame_indices']), gif_frames=len(images),
                trajectory_sha256=receipt['trajectory_sha256'], interpolation=False)


def summary_plot(folder, result):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    figure, axes = plt.subplots(3, 2, figsize=(10, 10), constrained_layout=True)
    for index, name in enumerate(('fluid', 'copper', 'bonded')):
        row = result['examples'][name]
        for run, label in zip(row['runs'], ('primary', 'half-timestep')):
            values = records(folder/name/label/'energies.csv')
            time = np.array([v['step']*run['dt'] for v in values])
            energy = np.array([v['total'] for v in values])
            axes[index, 0].plot(time, (energy-energy[0])/row['particles'], label=label, linewidth=1)
        axes[index, 0].set_title(row['name'])
        axes[index, 0].set_ylabel('Change in total energy / atom'+(' (eV)' if name == 'copper' else ' (reduced)'))
        axes[index, 0].legend()
        if name == 'bonded':
            trajectory = Trajectory(folder/name/'primary/trajectory.dump')
            frames = list(trajectory.iter_frames(range(len(trajectory))))
            time = np.array([v.step*row['runs'][0]['dt'] for v in frames])
            distance = [np.linalg.norm(np.subtract(v.positions[1], v.positions[0])) for v in frames]
            axes[index, 1].plot(time, distance, label='recorded')
            axes[index, 1].plot(time, 1+.2*np.cos(2*time), '--', label='analytic')
            axes[index, 1].set_ylabel('Bond separation (reduced length)')
            axes[index, 1].legend()
        else:
            values = records(folder/name/'primary/energies.csv')
            time = [v['step']*row['runs'][0]['dt'] for v in values]
            factor = 1/KB if name == 'copper' else 1
            axes[index, 1].plot(time, [v['temperature']*factor for v in values], linewidth=1)
            axes[index, 1].set_ylabel('Temperature (K)' if name == 'copper' else 'Temperature (reduced)')
        for axis in axes[index]:
            axis.set_xlabel('Time (ps)' if name == 'copper' else 'Time (reduced)')
            axis.grid(alpha=.2)
    figure.suptitle('Short builder examples: numerical controls, no equilibration claim')
    figure.savefig(folder/'summary.png', dpi=160)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='new directory for all raw runs and results')
    parser.add_argument('--lmp', type=Path, help='existing LAMMPS executable for matched comparisons')
    parser.add_argument('--media', action='store_true', help='render MP4/GIF/PNG from the recorded coordinates')
    args = parser.parse_args()
    args.out = args.out.resolve()
    if args.lmp:
        args.lmp = args.lmp.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    workspace = Workspace(args.out)
    result = dict(passed=False, examples={}, software_scope='Short reproducible demonstrations, not equilibrium or real-material validation.',
                  program_sha256=sha(__file__), criteria=dict(energy_difference_per_atom=ENERGY_MATCH,
                  endpoint_position_rms=POSITION_MATCH, analytic_bond_error=1e-4))
    if args.lmp:
        result['lammps_executable_sha256'] = sha(args.lmp)
    try:
        for name in ('fluid', 'copper', 'bonded'):
            item = examples.draft(workspace, f'inputs/{name}.json', name)
            saved = builder.save(workspace, f'inputs/{name}.json', item['document'], item['convention'])
            source = args.out/saved['path']
            data = json.loads(source.read_text())
            runs = []
            for label, factor in [('primary', 1), ('half-timestep', 2)]:
                candidate = dict(data, dt=data['dt']/factor, steps=data['steps']*factor)
                control = builder.save(workspace, f'inputs/{name}-{label}.json', json.dumps(candidate), item['convention'])
                # These control inputs share the original directory and parameter path.
                workspace.start(control['path'], f'{name}/{label}', steps=candidate['steps'], record_every=5*factor,
                                unit_convention=item['convention'])
                state = finish(workspace)
                folder = args.out/f'{name}/{label}'
                values = records(folder/'energies.csv')
                energy = np.array([row['total'] for row in values])
                if energy[0] == 0:
                    raise ValueError('These relative-energy demonstrations require nonzero initial total energy')
                drift = float(np.max(np.abs(energy-energy[0]))/abs(energy[0]))
                trajectory = Trajectory(folder/'trajectory.dump')
                record = dict(steps=candidate['steps'], dt=candidate['dt'], physical_duration=candidate['steps']*candidate['dt'],
                              recorded_frames=len(trajectory), observations=state['recorded_observations'],
                              max_relative_total_energy_change=drift, input_sha256=sha(args.out/control['path']),
                              trajectory_sha256=sha(folder/'trajectory.dump'), measurements_sha256=sha(folder/'energies.csv'))
                if name == 'bonded':
                    errors = []
                    for frame in trajectory.iter_frames(range(len(trajectory))):
                        separation = np.linalg.norm(np.subtract(frame.positions[1], frame.positions[0]))
                        expected = 1+.2*np.cos(2*frame.step*candidate['dt'])
                        errors.append(abs(separation-expected))
                    record['max_analytic_separation_error'] = float(max(errors))
                runs.append(record)
            primary = args.out/name/'primary'
            row = dict(name=item['name'], particles=saved['particles'], convention=item['convention'], runs=runs)
            if name == 'bonded':
                row['analytic_error_ratio_primary_over_half'] = runs[0]['max_analytic_separation_error']/runs[1]['max_analytic_separation_error']
                assert runs[0]['max_analytic_separation_error'] < 1e-4
                assert row['analytic_error_ratio_primary_over_half'] > 3.5
            if args.lmp:
                reference = source_run(args.lmp, name, source, args.out/name/'lammps')
                native = {int(v['step']): v for v in records(primary/'energies.csv')}
                difference = max(abs(native[int(v['step'])]['total']-v['total'])/saved['particles'] for v in reference)
                native_last = Trajectory(primary/'trajectory.dump')[-1]
                source_last = Trajectory(args.out/name/'lammps/trajectory.dump')[-1]
                rms = float(np.sqrt(np.mean((np.array(native_last.positions)-np.array(source_last.positions))**2)))
                row['lammps'] = dict(completed_steps=int(reference[-1]['step']), max_energy_difference_per_atom=difference,
                                     endpoint_coordinate_rms=rms, matched=True,
                                     temperature_convention='3N degrees of freedom; source extra/dof 0',
                                     source_input_sha256=sha(args.out/name/'lammps/in.example'))
                assert difference < ENERGY_MATCH, row
                assert rms < POSITION_MATCH, row
            if args.media:
                row['media'] = movie(primary/'trajectory.dump', args.out/(name+'.mp4'), item['name'],
                                     data['dt'], 'ps' if name == 'copper' else 'reduced time')
            for folder in (primary, args.out/name/'half-timestep'):
                for filename in ('energies.csv', 'trajectory.dump'):
                    (folder/(filename+'.gz')).write_bytes(gzip.compress((folder/filename).read_bytes(), mtime=0))
            result['examples'][name] = row
            print(json.dumps(dict(example=name, **row)), flush=True)
        if args.media:
            summary_plot(args.out, result)
        result['passed'] = True
    finally:
        workspace.close()
        (args.out/'results.json').write_text(json.dumps(result, indent=2)+'\n', encoding='ascii')


if __name__ == '__main__':
    main()
