"""A self-contained loopback transport for the local browser workbench."""

import argparse
import base64
import csv
import hashlib
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import secrets
import sys
from urllib.parse import parse_qs, unquote, urlparse
import webbrowser

from .workspace import Workspace
from .studies import study_catalog, study_result
from . import builder
from . import editor
from . import examples
from . import analysis_service

STATIC=Path(__file__).with_name('web')


class InlineScripts(HTMLParser):
    """Authorize only the exact inline bootstrap scripts emitted by Next.js."""
    def __init__(self,page):
        super().__init__(convert_charrefs=False)
        self.inline=False; self.script=[]; self.hashes=[]; self.feed(page)

    def handle_starttag(self,tag,attrs):
        if tag=='script': self.inline='src' not in dict(attrs); self.script=[]

    def handle_data(self,data):
        if self.inline: self.script.append(data)

    def handle_endtag(self,tag):
        if tag=='script' and self.inline:
            value=hashlib.sha256(''.join(self.script).encode('utf-8')).digest()
            self.hashes.append("'sha256-"+base64.b64encode(value).decode('ascii')+"'")
            self.inline=False


class WorkbenchServer(ThreadingHTTPServer):
    daemon_threads=True

    def __init__(self,root,port=0,frontend_origin=None):
        if frontend_origin is not None:
            value=urlparse(frontend_origin)
            if (value.scheme!='http' or value.hostname!='127.0.0.1' or not value.port
                    or value.path or value.query or value.fragment or value.username):
                raise ValueError('Development frontend origin must be http://127.0.0.1:PORT')
        self.workspace=Workspace(root); self.exports=analysis_service.Exports(self.workspace); self.token=secrets.token_urlsafe(32)
        super().__init__(('127.0.0.1',port),Handler)
        self.origin=f'http://127.0.0.1:{self.server_port}'
        self.frontend_origin=frontend_origin
        self.page=(STATIC/'index.html').read_text(encoding='utf-8')
        self.script_hashes=' '.join(InlineScripts(self.page).hashes)

    def server_close(self):
        self.workspace.close(); super().server_close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def send(self,status,payload,content_type='application/json'):
        if isinstance(payload,(dict,list)): payload=json.dumps(payload,allow_nan=False).encode('ascii')
        if isinstance(payload,str): payload=payload.encode('utf-8')
        self.send_response(status); self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' "+self.server.script_hashes+"; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try: self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError): pass

    def trusted(self):
        expected='127.0.0.1:'+str(self.server.server_port)
        if self.headers.get('Host')!=expected: raise PermissionError('Use the displayed loopback address')
        origin=self.headers.get('Origin')
        if origin is not None and origin not in (self.server.origin,self.server.frontend_origin):
            raise PermissionError('Cross-origin requests are not accepted')

    def do_GET(self):
        try:
            self.trusted(); url=urlparse(self.path); q=parse_qs(url.query); ws=self.server.workspace
            if url.path=='/':
                page=self.server.page.replace('content="__TOKEN__"','content="'+self.server.token+'"')
                return self.send(200,page,'text/html; charset=utf-8')
            if not url.path.startswith('/api/'):
                asset=(STATIC/unquote(url.path).lstrip('/')).resolve()
                if asset.is_relative_to(STATIC.resolve()) and asset.is_file() and not asset.is_symlink():
                    return self.send(200,asset.read_bytes(),mimetypes.guess_type(asset.name)[0] or 'application/octet-stream')
                return self.send(404,dict(error='Unknown workbench asset'))
            if url.path=='/api/session':
                from .session import has_arrays
                return self.send(200,dict(token=self.server.token,workspace=str(ws.root),arrays=has_arrays()))
            if self.headers.get('X-Workbench-Token')!=self.server.token: raise PermissionError('Workbench token required')
            if url.path=='/api/config':
                from .session import has_arrays
                return self.send(200,dict(workspace=str(ws.root),arrays=has_arrays()))
            if url.path=='/api/status': return self.send(200,ws.snapshot())
            if url.path=='/api/browse': return self.send(200,ws.browse(q.get('path',['.'])[0]))
            if url.path=='/api/builder/browse': return self.send(200,builder.browse(ws,q.get('path',['.'])[0]))
            if url.path=='/api/builder/examples': return self.send(200,examples.catalog())
            if url.path=='/api/frame': return self.send(200,ws.frame(int(q['index'][0]),int(q['generation'][0])))
            if url.path=='/api/studies': return self.send(200,study_catalog(ws))
            if url.path=='/api/study-result': return self.send(200,study_result(ws,q['name'][0]))
            if url.path=='/api/analysis/browse': return self.send(200,analysis_service.browse(ws,q.get('path',['.'])[0]))
            if url.path=='/api/export-status': return self.send(200,self.server.exports.status(q['id'][0]))
            if url.path=='/api/download':
                path=ws.path(q['path'][0])
                if not path.is_file() or path.suffix not in ('.csv','.gz','.json','.log','.npz','.mp4','.png','.pdf','.svg'):
                    raise ValueError('Choose a recorded data file')
                if path.stat().st_size>64*1024*1024: raise ValueError('Open this large file directly in the workspace')
                return self.send(200,path.read_bytes(),'application/octet-stream')
            self.send(404,dict(error='Unknown workbench route'))
        except PermissionError as error: self.send(403,dict(error=str(error)))
        except (OSError,ValueError,KeyError,TypeError,IndexError) as error: self.send(400,dict(error=str(error)))

    def do_POST(self):
        try:
            self.trusted()
            if not secrets.compare_digest(self.headers.get('X-Workbench-Token',''),self.server.token):
                raise PermissionError('Workbench token required')
            length=int(self.headers.get('Content-Length','0'))
            limit=3*1024*1024 if self.path.startswith('/api/builder/') else 65536
            if not 0<length<=limit: raise ValueError('Invalid request length')
            data=json.loads(self.rfile.read(length)); ws=self.server.workspace
            if not isinstance(data,dict): raise ValueError('Request must be an object')
            if self.path=='/api/validate': result=ws.validate(data['path'])
            elif self.path=='/api/builder/lattice':
                result=dict(document=json.dumps(builder.lattice(data),indent=2,allow_nan=False))
            elif self.path=='/api/builder/format':
                result=dict(document=json.dumps(builder.document(data['document']),indent=2,allow_nan=False))
            elif self.path=='/api/builder/load': result=builder.load(ws,data['path'])
            elif self.path=='/api/builder/preview': result=builder.inspect(ws,data['path'],data['document'],data.get('convention'))
            elif self.path=='/api/builder/save': result=builder.save(ws,data['path'],data['document'],data.get('convention'))
            elif self.path=='/api/builder/edit': result=editor.edit(ws,data['path'],data['document'],data['operation'],data.get('options',{}),data.get('convention'))
            elif self.path=='/api/builder/example': result=examples.draft(ws,data['path'],data['name'])
            elif self.path=='/api/builder/import': result=builder.import_structure(ws,data['path'],data['source'],data['format'],data.get('options',{}))
            elif self.path=='/api/builder/upload': result=builder.upload(ws,data['path'],data['content'])
            elif self.path=='/api/example': result=ws.example()
            elif self.path=='/api/start':
                source=ws.path(data['path'])
                units_path=source.parent/'run.json' if data.get('resume') else source.with_suffix('.json.units.json')
                convention=None; units_source=None
                if units_path.exists():
                    units_path=ws.path(str(units_path))
                    if units_path.stat().st_size>(2*1024*1024 if data.get('resume') else 4096): raise ValueError('Unit metadata is too large')
                    note=json.loads(units_path.read_text())
                    if not isinstance(note,dict): raise ValueError('Unit metadata must be an object')
                    convention=note.get('unit_convention') if data.get('resume') else note.get('convention')
                    from .units import annotation
                    annotation(convention)
                    if convention: units_source=units_path
                result=ws.start(data['path'],data['output'],resume=bool(data.get('resume',False)),
                    steps=data.get('steps'),workers=data.get('workers',1),record_every=data.get('record_every',20),
                    unit_convention=convention,units_source=units_source)
            elif self.path=='/api/stop': ws.stop(); result=ws.snapshot()
            elif self.path=='/api/open': result=ws.open(data['path'])
            elif self.path=='/api/analysis/study': result=analysis_service.study(ws,data['path'],data.get('filters'))
            elif self.path=='/api/analysis/compare': result=analysis_service.comparison(ws,data['path'],data['selected'],data['key'],data.get('window',{}),data.get('paired',False))
            elif self.path=='/api/analysis/observation': result=analysis_service.observation(ws,data['path'],data['step'])
            elif self.path=='/api/analysis/sampling': result=analysis_service.sampling(ws,data['path'],data.get('window',{}))
            elif self.path=='/api/analysis/report': result=analysis_service.report(ws,data['path'],data['kind'])
            elif self.path=='/api/analysis/export': result=self.server.exports.start(data)
            elif self.path=='/api/analysis': result=analysis_service.statistics(ws,data['key'],data.get('start',0),data.get('end'),data.get('block'))
            else: return self.send(404,dict(error='Unknown workbench route'))
            self.send(200,result)
        except PermissionError as error: self.send(403,dict(error=str(error)))
        except (OSError,ValueError,KeyError,TypeError,OverflowError,RecursionError,csv.Error) as error: self.send(400,dict(error=str(error)))


def main(argv=None):
    parser=argparse.ArgumentParser(description='MatterWeave local browser workbench')
    parser.add_argument('--workspace',type=Path,default=Path.cwd())
    parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--frontend-origin',help='Explicit loopback Next.js development origin')
    args=parser.parse_args(argv)
    if not args.workspace.is_dir(): parser.error('workspace must be an existing directory')
    if not 0<=args.port<=65535: parser.error('port must be between 0 and 65535')
    if args.frontend_origin:
        value=urlparse(args.frontend_origin)
        try: valid=value.scheme=='http' and value.hostname=='127.0.0.1' and bool(value.port) and not any((value.path,value.query,value.fragment,value.username))
        except ValueError: valid=False
        if not valid: parser.error('frontend origin must be http://127.0.0.1:PORT')
    with WorkbenchServer(args.workspace,args.port,args.frontend_origin) as server:
        print('MatterWeave workbench: '+server.origin,flush=True)
        print('Workspace: '+str(server.workspace.root)+'\nPress Ctrl+C to close the server and stop any active simulation.',flush=True)
        if not args.no_browser: webbrowser.open(server.origin)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
    return 0


if __name__=='__main__': sys.exit(main())
