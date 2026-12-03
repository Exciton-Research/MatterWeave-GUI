"""A self-contained loopback transport for the local browser workbench."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sys
from urllib.parse import parse_qs, urlparse
import webbrowser

from .workspace import Workspace

STATIC=Path(__file__).with_name('web')


class WorkbenchServer(ThreadingHTTPServer):
    daemon_threads=True

    def __init__(self,root,port=0):
        self.workspace=Workspace(root); self.token=secrets.token_urlsafe(32)
        super().__init__(('127.0.0.1',port),Handler)
        self.origin=f'http://127.0.0.1:{self.server_port}'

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
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try: self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError): pass

    def trusted(self):
        expected='127.0.0.1:'+str(self.server.server_port)
        if self.headers.get('Host')!=expected: raise PermissionError('Use the displayed loopback address')
        origin=self.headers.get('Origin')
        if origin is not None and origin!=self.server.origin: raise PermissionError('Cross-origin requests are not accepted')

    def do_GET(self):
        try:
            self.trusted(); url=urlparse(self.path); q=parse_qs(url.query); ws=self.server.workspace
            if url.path=='/':
                page=(STATIC/'index.html').read_text(encoding='ascii').replace('__TOKEN__',self.server.token)
                return self.send(200,page,'text/html; charset=utf-8')
            if url.path in ('/app.js','/scene.js','/styles.css'):
                return self.send(200,(STATIC/url.path[1:]).read_bytes(),
                    'text/css' if url.path.endswith('.css') else 'text/javascript')
            if self.headers.get('X-Workbench-Token')!=self.server.token: raise PermissionError('Workbench token required')
            if url.path=='/api/config':
                from .session import has_arrays
                return self.send(200,dict(workspace=str(ws.root),arrays=has_arrays()))
            if url.path=='/api/status': return self.send(200,ws.snapshot())
            if url.path=='/api/browse': return self.send(200,ws.browse(q.get('path',['.'])[0]))
            if url.path=='/api/frame': return self.send(200,ws.frame(int(q['index'][0]),int(q['generation'][0])))
            if url.path=='/api/studies': return self.send(200,ws.studies())
            if url.path=='/api/study-result': return self.send(200,ws.study_result(q['name'][0]))
            if url.path=='/api/download':
                path=ws.path(q['path'][0])
                if not path.is_file() or path.suffix not in ('.csv','.gz','.json','.log','.npz'):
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
            if not 0<length<=65536: raise ValueError('Invalid request length')
            data=json.loads(self.rfile.read(length)); ws=self.server.workspace
            if not isinstance(data,dict): raise ValueError('Request must be an object')
            if self.path=='/api/validate': result=ws.validate(data['path'])
            elif self.path=='/api/example': result=ws.example()
            elif self.path=='/api/start':
                result=ws.start(data['path'],data['output'],resume=bool(data.get('resume',False)),
                    steps=data.get('steps'),workers=data.get('workers',1),record_every=data.get('record_every',20))
            elif self.path=='/api/stop': ws.stop(); result=ws.snapshot()
            elif self.path=='/api/open': result=ws.open(data['path'])
            elif self.path=='/api/analysis': result=ws.analysis(data['key'],data.get('start',0),data.get('end'),data.get('block'))
            else: return self.send(404,dict(error='Unknown workbench route'))
            self.send(200,result)
        except PermissionError as error: self.send(403,dict(error=str(error)))
        except (OSError,ValueError,KeyError,TypeError) as error: self.send(400,dict(error=str(error)))


def main(argv=None):
    parser=argparse.ArgumentParser(description='MatterWeave local browser workbench')
    parser.add_argument('--workspace',type=Path,default=Path.cwd())
    parser.add_argument('--port',type=int,default=0)
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args(argv)
    if not args.workspace.is_dir(): parser.error('workspace must be an existing directory')
    if not 0<=args.port<=65535: parser.error('port must be between 0 and 65535')
    with WorkbenchServer(args.workspace,args.port) as server:
        print('MatterWeave workbench: '+server.origin,flush=True)
        print('Workspace: '+str(server.workspace.root)+'\nPress Ctrl+C to close the server and stop any active simulation.',flush=True)
        if not args.no_browser: webbrowser.open(server.origin)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
    return 0


if __name__=='__main__': sys.exit(main())
