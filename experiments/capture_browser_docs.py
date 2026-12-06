"""Capture the current browser UI against real retained scientific results.

Requires Node, Playwright/Chromium and both sibling source checkouts. Outputs
are kept in a new directory; this script does not replace published evidence.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread

from matterweave_gui.webserver import WorkbenchServer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = args.out.resolve()
    if not out.is_relative_to(root):
        parser.error('output must be a new directory inside the GUI checkout')
    out.mkdir(parents=True, exist_ok=False)
    scratch = root/'build/tmp'; scratch.mkdir(parents=True, exist_ok=True)
    node = root/'.venv/bin/node'
    if not node.is_file():
        node = shutil.which('node')
    if not node:
        parser.error('Node is required for documentation capture')
    env = dict(os.environ, TMPDIR=str(scratch), CAPTURE_OUT=str(out),
               CAPTURE_WORKSPACE=str(root.parent))
    server = WorkbenchServer(root.parent)
    thread = Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        subprocess.run([str(node), str(root/'experiments/capture_browser_docs.mjs'), server.origin],
                       cwd=root, env=env, check=True, timeout=360)
    finally:
        server.shutdown(); server.server_close(); thread.join(5)
    print(out)


if __name__ == '__main__':
    main()
