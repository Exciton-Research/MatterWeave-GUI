"""Render real saved coordinates with the workbench's unchanged WebGL renderer."""

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import os
import shutil
import subprocess
from threading import Thread
from urllib.parse import parse_qs, urlparse

from matterweave_gui.trajectory import Trajectory
from matterweave_gui.workspace import SavedConfigurations, frame_record


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    root = args.workspace.resolve(); out = args.out.resolve()
    gui = Path(__file__).resolve().parents[1]
    if not out.is_relative_to(root):
        parser.error('Choose a new output directory inside the workspace')
    plan = json.loads(args.plan.read_text())
    readers = {}; selections = {}
    for item in plan:
        item.setdefault('time_unit', 'ps')
        if item['time_unit'] not in ('ps', 'tau'):
            parser.error('Movie time_unit must be ps or tau (reduced time)')
        name = item['name']
        if not name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in name) or name in readers:
            parser.error('Each movie needs a distinct plain name')
        source = (root/item['source']).resolve()
        if not source.is_relative_to(root) or digest(source) != item['source_sha256']:
            raise ValueError('Recorded coordinate source changed: '+str(source))
        reader = SavedConfigurations(source) if source.suffix == '.npz' else Trajectory(source)
        lookup = {step:i for i,step in enumerate(reader.steps)}
        indices = [lookup[step] for step in item['steps']]
        if len(indices) != len(item['elapsed_ps']) or any(b <= a for a,b in zip(indices,indices[1:])):
            raise ValueError('Choose ordered recorded steps and matching physical times')
        if getattr(reader, 'elapsed', None) is not None:
            if [reader.elapsed[i] for i in indices] != item['elapsed_ps']:
                raise ValueError('Physical times differ from the recorded array')
        readers[name] = reader; selections[name] = indices
    out.mkdir(parents=True, exist_ok=False)
    (out/'plan.json').write_text(json.dumps(plan, indent=2, allow_nan=False)+'\n')
    page = Path(__file__).with_name('webgl-movie.html').read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            url = urlparse(self.path)
            try:
                if url.path == '/': payload = page; kind = 'text/html'
                elif url.path == '/scene.mjs': payload = (out/'scene.mjs').read_bytes(); kind = 'text/javascript'
                elif url.path == '/plan.json': payload = (out/'plan.json').read_bytes(); kind = 'application/json'
                elif url.path == '/frame':
                    query = parse_qs(url.query); name = query['name'][0]; index = int(query['index'][0])
                    item = next(row for row in plan if row['name'] == name)
                    if not 0 <= index < len(item['steps']): raise ValueError('Frame is outside the recorded range')
                    frame = frame_record(readers[name][selections[name][index]])
                    coordinates = json.dumps(frame['positions'], separators=(',', ':'), allow_nan=False).encode('ascii')
                    payload = json.dumps(dict(index=index, source_index=selections[name][index], step=frame['step'],
                        elapsed_ps=item['elapsed_ps'][index], frame=frame,
                        positions_sha256=hashlib.sha256(coordinates).hexdigest()), allow_nan=False).encode('ascii')
                    kind = 'application/json'
                else: self.send_error(404); return
                self.send_response(200); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(payload))); self.end_headers(); self.wfile.write(payload)
            except (OSError, ValueError, KeyError, IndexError): self.send_error(400)
    server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        node = gui/'.venv/bin/node'
        if not node.is_file():
            node = shutil.which('node')
        if not node:
            raise ValueError('Node is required for optional WebGL movie rendering')
        env = dict(os.environ, MOVIE_OUT=str(out), MOVIE_GUI=str(gui))
        subprocess.run([str(node), str(Path(__file__).with_suffix('.mjs')), f'http://127.0.0.1:{server.server_port}'],
                       env=env, cwd=gui, check=True, timeout=900)
    finally:
        server.shutdown(); server.server_close(); thread.join(5)
    for item in plan:
        if digest(root/item['source']) != item['source_sha256']:
            raise ValueError('Source changed while rendering')
    print(out, flush=True)


if __name__ == '__main__':
    main()
