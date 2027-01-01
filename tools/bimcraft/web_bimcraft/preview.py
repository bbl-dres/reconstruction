"""Local preview of the staged release: py tools/bimcraft/web_bimcraft/preview.py <building> [--port 8060]   (http://localhost:8060/reconstructions/<house>/)

Serves the repository read-only on this computer; requests below the building's public/ folder are answered from work/build/web_stage/ and from nowhere else."""
import argparse
import os
import sys
from functools import partial
from http.server import ThreadingHTTPServer
from io import BytesIO
from urllib.parse import unquote, urlsplit

from place import NAME, REPO, STAGE

sys.path.insert(0, str(REPO / 'tools'))
from serve import Handler  # noqa: E402

SITE = '/reconstructions/%s/' % NAME; PUBLIC = SITE + 'public/'
TYPES = {'.json': 'application/json', '.html': 'text/html; charset=utf-8', '.md': 'text/plain; charset=utf-8', '.gz': 'application/gzip', '.ifczip': 'application/zip', '.glb': 'model/gltf-binary'}


class Preview(Handler):
    def send_head(self):
        path = unquote(urlsplit(self.path).path)
        if '/work/' in path.replace('\\', '/').lower(): self.send_error(404); return None         # evidence and sources are never served
        if not path.startswith(PUBLIC): return super().send_head()
        f = (STAGE / path[len(PUBLIC):]).resolve()
        if not f.is_relative_to(STAGE) or not f.is_file(): self.send_error(404); return None
        body = f.read_bytes(); self.vary_encoding = False; self.send_response(200); self.send_header('Content-Type', TYPES.get(f.suffix, 'application/octet-stream')); self.send_header('Content-Length', str(len(body))); self.send_header('Cache-Control', 'no-store'); self.end_headers(); return BytesIO(body)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument('--port', type=int, default=8060); a = ap.parse_args()
    if not (STAGE / 'building.json').exists(): sys.exit('nothing staged yet: run web_bimcraft.py first')
    ThreadingHTTPServer.request_queue_size = 128                   # default 5: on Windows the browser's first burst of files is then refused now and then ('Unable to open the viewer')
    ThreadingHTTPServer.allow_reuse_address = os.name != 'nt'      # on Windows two previews could share one port, and the wrong building answers
    for port in range(a.port, a.port + 20):
        try: s = ThreadingHTTPServer(('127.0.0.1', port), partial(Preview, directory=str(REPO))); break
        except OSError: print('port %d is in use' % port)
    else: sys.exit('no free port: add --port 8100')
    with s: print('preview: http://localhost:%d%s' % (port, SITE), flush=True); s.serve_forever()
