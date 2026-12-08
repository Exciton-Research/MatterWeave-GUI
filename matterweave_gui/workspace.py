"""Local workbench state, real process events and incremental trajectory reads."""

from collections import deque
import csv
import gzip
import hashlib
import json
from math import isfinite
from pathlib import Path
from queue import Empty
from threading import RLock, Thread
from zipfile import BadZipFile, ZipFile

from .session import Session, inspect_input
from .trajectory import Snapshot, Trajectory, _read


class SavedConfigurations:
    """Read the recorded orthogonal-cell arrays in the copper evidence."""

    def __init__(self,path):
        if not has_numpy(): raise ValueError('Saved NPZ coordinates need the arrays extra')
        import numpy as np
        from matterweave import Cell
        with ZipFile(path) as archive:
            if sum(f.file_size for f in archive.infolist())>512*1024*1024:
                raise ValueError('Saved coordinate arrays exceed the 512 MiB viewer limit')
        with np.load(path,allow_pickle=False) as data:
            self.positions=data['positions']; self.steps=data['steps'].tolist()
            lengths=data['lengths']; types=data['types']
            self.elapsed=data['elapsed_ps'].tolist() if 'elapsed_ps' in data else None
        x=self.positions
        if x.ndim!=3 or x.shape[2]!=3 or not 0<x.shape[0]<=100000 or not 0<x.shape[1]<=10000 or not np.isfinite(x).all():
            raise ValueError('Unsupported saved coordinate shape')
        if len(self.steps)!=len(x) or any(not isinstance(s,int) or s<0 for s in self.steps) or any(a>=b for a,b in zip(self.steps,self.steps[1:])):
            raise ValueError('Saved coordinate steps must be increasing integers')
        if lengths.shape!=(3,) or not np.isfinite(lengths).all() or types.shape!=(x.shape[1],) or not np.isfinite(types).all():
            raise ValueError('Saved cell or particle identities differ')
        if not np.equal(types,types.astype(int)).all() or np.any(types<1): raise ValueError('Positive integer particle types required')
        if self.elapsed is not None and (len(self.elapsed)!=len(x) or not np.isfinite(self.elapsed).all() or any(a>=b for a,b in zip(self.elapsed,self.elapsed[1:]))):
            raise ValueError('Saved elapsed-time grid must increase')
        self.cell=Cell(tuple(float(v) for v in lengths)); self.labels=tuple(str(int(t)) for t in types)

    def __len__(self): return len(self.steps)

    def __getitem__(self,index):
        return Snapshot(self.steps[index],tuple(tuple(float(v) for v in p) for p in self.positions[index]),self.labels,self.cell)


def has_numpy():
    from .session import has_arrays
    return has_arrays()


class LiveTrajectory:
    """Publish complete appended frames; retain an incomplete final frame."""

    def __init__(self,path):
        self.path=Path(path); self.xyz=self.path.name.endswith('.xyz')
        self.offsets=[]; self.steps=[]; self.offset=0

    def refresh(self):
        if not self.path.exists(): return
        if self.path.stat().st_size<self.offset: raise ValueError('Trajectory was truncated')
        with self.path.open('rb') as stream:
            stream.seek(self.offset)
            while stream.peek(1):
                offset=stream.tell()
                try: frame=_read(stream,self.xyz,10000)
                except ValueError as error:
                    if 'incomplete frame' in str(error): break
                    raise
                if self.steps and frame.step<=self.steps[-1]: raise ValueError('Trajectory steps must increase')
                if len(self.steps)>=100000: raise ValueError('At most 100,000 saved frames supported')
                self.offsets.append(offset); self.steps.append(frame.step); self.offset=stream.tell()

    def __len__(self): return len(self.steps)

    def __getitem__(self,index):
        with self.path.open('rb') as stream:
            stream.seek(self.offsets[index]); return _read(stream,self.xyz,10000)


def frame_record(frame):
    return dict(step=frame.step,positions=frame.visible_positions(),labels=frame.labels,
        corners=frame.corners(),periodic=list(frame.cell.periodic) if frame.cell else None)


def scalar_rows(path,limit=1200):
    """Bounded full-run display; the download retains every recorded row."""
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rt',encoding='ascii',newline='') as stream:
        count=sum(1 for _ in csv.DictReader(stream))
    stride=max(1,(count+limit-1)//limit); rows=[]
    with opener(path,'rt',encoding='ascii',newline='') as stream:
        for i,row in enumerate(csv.DictReader(stream)):
            if i%stride and i!=count-1: continue
            value={k:float(v) for k,v in row.items() if k and k!='stage' and v not in ('',None)}
            if not all(isfinite(v) for v in value.values()): raise ValueError('Nonfinite saved measurement')
            rows.append(value)
    return rows,count


def recorded_copper_metadata(folder,metadata,workspace_root=None):
    """Use the recorded copper producer's unit convention after a CSV hash check."""
    env=folder.parent.parent/'environment.json'; receipt=folder/'complete.json'
    if workspace_root is not None and any(not p.resolve().is_relative_to(workspace_root)
            for p in (env,receipt)):
        return metadata
    if metadata.get('units') or not env.exists() or not receipt.exists(): return metadata
    environment=json.loads(env.read_text()); record=json.loads(receipt.read_text())
    protocol=environment.get('protocol',{}); case=record.get('case',{})
    constants=protocol.get('units',{})
    if case.get('name')!=folder.name or 'copper' not in protocol.get('study','').lower() or not {
            'kb_eV_per_K','GPa_per_eV_per_A3','lammps_bar_per_eV_per_A3'}.issubset(constants):
        return metadata
    csv_path=next((folder/n for n in ('energies.csv','energies.csv.gz') if (folder/n).exists()),None)
    if csv_path is None: return metadata
    expected=record.get('sha256',{}).get(csv_path.name)
    checksum=hashlib.sha256()
    with csv_path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''): checksum.update(block)
    if checksum.hexdigest()!=expected: raise ValueError('Recorded copper measurements differ from their receipt')
    units=dict(potential='eV',kinetic='eV',temperature='K',volume='A^3',wxy='eV',wyy='eV')
    units.update({key:'GPa' for key in ('pxx','pyy','pzz','pxy','pxz','pyz')})
    return dict(metadata,units=units,time_unit='ps',unit_source=str(env),dt=case.get('dt_ps'),
        status='completed' if record.get('passed') else metadata.get('status','saved'),
        source='Recorded copper protocol and verified measurement receipt')


class Workspace:
    def __init__(self,root):
        self.root=Path(root).resolve(); self.lock=RLock(); self.session=Session()
        self.samples=deque(maxlen=1200); self.logs=deque(maxlen=200)
        self.current=None; self.metadata={}; self.trajectory=None; self.indexing=False
        self.error=None; self.status='idle'; self.generation=0; self.closed=False; self.expected=None
        self.observations=0
        self.first_step=None
        self.worker=Thread(target=self._events,daemon=True); self.worker.start()

    def path(self,value,must_exist=True):
        if not isinstance(value,str) or not value: raise ValueError('Choose a workspace path')
        path=(self.root/value).resolve()
        if not path.is_relative_to(self.root): raise ValueError('Path must stay inside the workspace')
        if must_exist and not path.exists(): raise ValueError('Path does not exist in the workspace')
        return path

    def relative(self,path): return str(Path(path).relative_to(self.root))

    def browse(self,value='.'):
        folder=self.path(value)
        if not folder.is_dir(): raise ValueError('Choose a directory')
        items=[]
        for path in sorted(folder.iterdir(),key=lambda p:(not p.is_dir(),p.name.lower())):
            if path.name.startswith('.') or path.is_symlink(): continue
            if path.is_dir() or path.suffix in ('.json','.npz'):
                items.append(dict(name=path.name,path=self.relative(path),directory=path.is_dir()))
            if len(items)>=500: break
        return dict(path=self.relative(folder),parent=self.relative(folder.parent) if folder!=self.root else None,items=items)

    def validate(self,value):
        path=self.path(value); info=inspect_input(path)
        return dict(particles=info.particles,steps=info.steps,periodic=info.periodic,
            needs_arrays=info.needs_arrays,stages=info.stages)

    def example(self):
        source=Path(__file__).with_name('web')/'fluid.json'
        folder=self.path('inputs',must_exist=False); folder.mkdir(exist_ok=True)
        target=self.path(self.relative(folder/'model-fluid.json'),must_exist=False)
        if target.exists() and target.read_bytes()!=source.read_bytes():
            raise ValueError('inputs/model-fluid.json already exists with different contents')
        if not target.exists():
            with target.open('xb') as stream: stream.write(source.read_bytes())
        return dict(path=self.relative(target),**self.validate(self.relative(target)))

    def start(self,value,output,**options):
        with self.lock:
            if self.session.active: raise ValueError('A simulation is already running')
            source=self.path(value); target=self.path(output,must_exist=False)
            if target==self.root: raise ValueError('Choose a new output directory')
            expected=options.get('steps')
            if expected is None and not options.get('resume'): expected=inspect_input(source).steps
            self.session.start(source,target,**options)
            self.generation+=1; self.current=target; self.metadata=dict(self.session.manifest)
            self.trajectory=LiveTrajectory(target/self.metadata['trajectory'])
            self.samples.clear(); self.logs.clear(); self.error=None; self.status='running'
            self.observations=0
            self.first_step=None
            self.expected=expected
        return self.snapshot()

    def stop(self):
        with self.lock:
            self.session.stop()
            if self.session.active: self.status='stopping'

    def _events(self):
        while not self.closed or self.session.active:
            try: kind,value=self.session.events.get(timeout=.1)
            except Empty: continue
            with self.lock:
                if kind=='frame':
                    try:
                        row={k:float(v) for k,v in value.items() if k and k!='stage' and v not in ('',None)}
                        if not all(isfinite(v) for v in row.values()): raise ValueError('Nonfinite live measurement')
                        self.samples.append(row)
                        if self.first_step is None: self.first_step=row['step']
                        self.observations+=1
                    except ValueError as error: self.error=str(error)
                elif kind in ('done','error'):
                    self.metadata=dict(self.session.manifest)
                    self.status='failed' if kind=='error' else 'stopped' if self.metadata.get('stop_requested') else 'completed'
                    if kind=='error': self.error=value
                    self.logs.append(str(value))

    def open(self,value):
        with self.lock:
            if self.session.active: raise ValueError('Stop the running simulation before opening saved results')
            folder=self.path(value)
            if not folder.is_dir(): raise ValueError('Choose a result directory')
            candidates=[folder/n for n in ('energies.csv','energies.csv.gz') if (folder/n).is_file()]
            if not candidates: raise ValueError('This directory has no recorded energies.csv')
            candidates=[self.path(self.relative(p)) for p in candidates]
            metadata=json.loads(self.path(self.relative(folder/'run.json')).read_text()) if (folder/'run.json').is_file() else {}
            self.generation+=1; generation=self.generation; self.current=folder; self.metadata=metadata
            self.samples.clear(); self.logs.clear(); self.error=None; self.trajectory=None
            self.observations=0
            self.first_step=None
            self.indexing=True; self.status='indexing'; self.expected=None

        def load():
            try:
                recorded=recorded_copper_metadata(folder,metadata,self.root)
                rows,count=scalar_rows(candidates[0])
                name=metadata.get('trajectory')
                paths=[self.path(self.relative(folder/name))] if isinstance(name,str) else [folder/n for n in
                    ('trajectory.dump','trajectory.dump.gz','trajectory.xyz','trajectory.xyz.gz') if (folder/n).exists()]
                paths=[self.path(self.relative(p)) for p in paths]
                trajectory=Trajectory(paths[0]) if paths else SavedConfigurations(self.path(
                    self.relative(folder/'configurations.npz'))) if (folder/'configurations.npz').exists() else None
                with self.lock:
                    if generation!=self.generation: return
                    self.metadata=recorded
                    self.samples.extend(rows); self.metadata['recorded_observations']=count
                    self.observations=count
                    self.first_step=rows[0].get('step') if rows else None
                    self.trajectory=trajectory; self.status=recorded.get('status','saved')
                    self.indexing=False
            except (OSError,ValueError,TypeError,KeyError,ImportError,EOFError,BadZipFile) as error:
                with self.lock:
                    if generation==self.generation:
                        self.error=str(error); self.indexing=False; self.status='failed'
        Thread(target=load,daemon=True).start()
        return self.snapshot()

    def snapshot(self):
        with self.lock:
            if isinstance(self.trajectory,LiveTrajectory):
                try: self.trajectory.refresh()
                except (OSError,ValueError) as error: self.error=str(error)
            return dict(status=self.status,active=self.session.active,error=self.error,
                output=self.relative(self.current) if self.current else None,metadata=dict(self.metadata),
                samples=list(self.samples),logs=list(self.logs),indexing=self.indexing,
                frame_steps=list(self.trajectory.steps) if self.trajectory is not None else [],
                expected_steps=self.expected,recorded_observations=self.observations,
                first_step=self.first_step,generation=self.generation)

    def frame(self,index,generation):
        with self.lock:
            if generation!=self.generation: raise ValueError('Result changed; request the current frame')
            if self.trajectory is None or not 0<=index<len(self.trajectory): raise ValueError('Frame is not recorded yet')
            result=dict(generation=self.generation,index=index,**frame_record(self.trajectory[index]))
            if isinstance(self.trajectory,SavedConfigurations) and self.trajectory.elapsed is not None:
                result['elapsed_ps']=self.trajectory.elapsed[index]
            return result

    def analysis(self,key,start,end,block):
        from .results import Measurements
        with self.lock:
            if self.current is None or self.session.active: raise ValueError('Choose a completed result first')
            path=next((self.current/n for n in ('energies.csv','energies.csv.gz') if (self.current/n).exists()),None)
            if path is None: raise ValueError('Recorded measurements are no longer available')
            path=self.path(self.relative(path))
        return Measurements(path,require_total=False).statistics(key,discard_step=start,end_step=end,block_steps=block)

    def study_file(self,path):
        return path.resolve().is_relative_to(self.root) and path.is_file()

    def engine_checkout(self):
        for candidate in (self.root/'modules/matterweave',self.root/'matterweave',self.root):
            engine=candidate.resolve()
            if engine.is_relative_to(self.root) and any(self.study_file(engine/folder/'copper-precision-protocol.json')
                    for folder in ('benchmarks/protocols','paper')):
                return engine
        return None

    def studies(self):
        """Read recorded reports without turning counts into independent replicas."""
        engine=self.engine_checkout()
        if engine is None: return dict(studies=[])
        result=[]
        for name in ('copper-precision','copper-sampling','copper-ensemble'):
            protocol=engine/'benchmarks/protocols'/(name+'-protocol.json')
            if not self.study_file(protocol): protocol=engine/'paper'/(name+'-protocol.json')
            if not self.study_file(protocol): continue
            p=json.loads(protocol.read_text()); raw=(engine/'build'/name/'raw').resolve()
            completed=None
            if raw.is_relative_to(self.root) and raw.is_dir():
                completed=sum(self.study_file(path) for path in raw.glob('*/complete.json'))
            reports=engine/'benchmarks/results'/name
            result.append(dict(name=name,protocol=self.relative(protocol),study=p['study'],
                replicas=p.get('replicas'),counts=p.get('counts'),completed_local=completed,
                new_independent_parents=p.get('counts',{}).get('independent_npt_parents',
                    p.get('counts',{}).get('independent_parents',p.get('source',{}).get('new_independent_parents'))),
                available_reports=[self.relative(reports/n) for n in ('analysis.json','verification.json') if self.study_file(reports/n)],
                stopping=p.get('stopping'),scope=p.get('scope')))
        return dict(studies=result)

    def study_result(self,name):
        if name not in ('copper-precision','copper-sampling'):
            raise ValueError('Choose a supported recorded comparison report')
        engine=self.engine_checkout()
        if engine is None: raise ValueError('MatterWeave checkout is not in this workspace')
        path=engine/'benchmarks/results'/name/'analysis.json'
        if not self.study_file(path):
            return dict(name=name,diagnostics=[],interactions=[],status='No complete published analysis yet')
        report=json.loads(path.read_text()); diagnostics=[]; interactions=[]
        for row in report.get('diagnostics',[]):
            if name=='copper-precision':
                d=row['result']; label=row['kind']; context=[row.get(k,'') for k in ('model','sampler','particles','state')]
            else:
                label=row['name']; context=row['context']; estimate=row['estimate']; margin=row['margin_GPa']
                d=dict(estimate=estimate,comparison='within_margin' if row['within_margin'] else
                    'resolved_difference' if estimate['lower']>margin or estimate['upper'] < -margin else 'inconclusive')
            diagnostics.append(dict(label=label,context=context,**d))
        if name=='copper-precision':
            for row in report['paths']:
                if row['window']!='primary': continue
                interactions.append(dict(model=row['model'],sampler=row['sampler'],particles=row['particles'],
                    result=row['microscopic']['contrasts']['interaction']['total'],
                    components=row['microscopic']['contrasts']['interaction']['components']))
        return dict(name=name,source=self.relative(path),diagnostics=diagnostics,interactions=interactions,
            status='Recorded pointwise comparisons; no global convergence certificate')

    def close(self):
        self.session.stop(); self.closed=True
        if self.session.thread: self.session.thread.join(timeout=10)
