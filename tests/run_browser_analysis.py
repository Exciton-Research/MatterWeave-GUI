"""Prepare explicitly synthetic controls for the optional Chromium parity check."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
from threading import Thread
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_curvature import report as curvature
from test_science import report as science
from matterweave_gui.webserver import WorkbenchServer
root=Path(__file__).resolve().parents[1]; case=root/'build/browser-analysis'/('check-'+str(time.time_ns()))
(root/'build/tmp').mkdir(parents=True, exist_ok=True)
workspace=case/'workspace'; workspace.mkdir(parents=True)
(workspace/'curvature.json').write_text(json.dumps(curvature()))
(workspace/'science.json').write_text(json.dumps(science()))
records=[]
for condition,dt in (('A',.002),('B',.001)):
    for replica in range(2):
        folder=workspace/f'{condition}{replica}';folder.mkdir();cadence=round(.05/dt)
        value=(1.,10.)[replica]+(2. if condition=='B' else 0.)
        (folder/'energies.csv').write_text('step,total,temperature,internal_temperature\n'+''.join(f'{i*cadence},0,{value},{value}\n' for i in range(5)))
        (folder/'run.json').write_text(json.dumps(dict(dt=dt,time_unit='ps',thermal_dof=321,target_temperature=300,units=dict(temperature='K'))))
        records.append(dict(name=folder.name,status='completed',family='copper-path',condition_id=condition,model='Cu',particles=108,ensemble='NVT',replica=replica,root_name=f'parent-{replica}',result_directory=folder.name,analysis_window=dict(discard_step=0,end_step=4*cadence,block_steps=cadence)))
(workspace/'summary.json').write_text(json.dumps(dict(cases=records,protocol_sha256='synthetic-control',failed=0,limitations='Synthetic UI controls; not experimental evidence.')))
(workspace/'A0/trajectory.xyz').write_text('2\nTimestep: 0\nH 0 0 0\nH 1 0 0\n2\nTimestep: 10\nH 0 .1 0\nH 1 -.1 0\n')
env=dict(os.environ, TMPDIR=str(root/'build/tmp'), WORKBENCH_SCREENSHOTS=str(case))
node = str(root/'.venv/bin/node') if (root/'.venv/bin/node').is_file() else shutil.which('node')
if node is None: raise RuntimeError('Install Node for the optional browser check')

server=WorkbenchServer(workspace);thread=Thread(target=server.serve_forever,daemon=True);thread.start()
try:
    print(case,flush=True)
    subprocess.run([node,str(root/'tests/browser_analysis.mjs'),server.origin],env=env,cwd=root,check=True,timeout=180)
    (root/'build/browser-analysis/latest.txt').write_text(str(case))
finally:
    server.shutdown();server.server_close();thread.join(5)
