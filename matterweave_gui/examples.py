"""Bundled, inspectable starting points; importing never starts a run."""

import hashlib
import json
from pathlib import Path

from .builder import _target, inspect

DATA = Path(__file__).with_name('example_data')


def catalog():
    return json.loads((DATA/'catalog.json').read_text(encoding='ascii'))


def draft(ws, value, name):
    entries = {row['id']: row for row in catalog()['examples']}
    if not isinstance(name, str) or name not in entries:
        raise ValueError('Choose fluid, copper or bonded example')
    entry = entries[name]
    path = _target(ws, value)
    data = json.loads((DATA/(name+'.json')).read_text(encoding='ascii'))
    if name == 'copper':
        source = DATA/'Cu_u3.eam'
        expected = '3436c491a4c75ea8b7141adbc6ee382a118f5fdb47f609c2a660fc1eb772599f'
        content = source.read_bytes()
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError('The bundled copper parameter file differs from its recorded checksum')
        target = ws.path(str(path.parent/'parameters/Cu_u3.eam'), must_exist=False)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != content:
                raise ValueError('The destination copper parameter file already exists with different contents')
        else:
            with target.open('xb') as stream:
                stream.write(content)
        data['potentials'][0]['file'] = 'parameters/Cu_u3.eam'
    text = json.dumps(data, indent=2)
    preview = inspect(ws, value, text, entry['convention'])
    return dict(document=text, convention=entry['convention'], preview=preview,
                description=entry['description'], name=entry['name'])
