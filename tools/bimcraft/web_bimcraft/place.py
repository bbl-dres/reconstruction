"""Which building the export works for, where its files are, and the version of the export.

The code stands once, here. A building keeps only its data in reconstructions/<id>/work/build/web_bimcraft/: web_config.json, texts.py, views.json, routes.json,
web_public/ and, only where its native model needs it, building.py. The building is named in the command (first word), in WEB_BUILDING, or by the folder the command runs in."""
import ctypes
import hashlib
import json
import os
import sys
import time
from pathlib import Path

VERSION = '1.4.15'                                                           # raise it with every change that can change a release, and write a line in README.md, "Versions"
KIT = Path(__file__).resolve().parent; REPO = KIT.parents[2]; HOUSES = REPO / 'reconstructions'
sys.dont_write_bytecode = True
home = lambda name: Path(os.environ.get('WEB_DATA') or HOUSES / name / 'work/build/web_bimcraft').resolve()


def building():
    """Id of the building; takes it out of the command line."""
    said = next((a for a in sys.argv[1:] if not a.startswith('-') and '/' not in a and '\\' not in a and (HOUSES / a).is_dir()), None)
    if said: sys.argv.remove(said)
    here = Path.cwd().resolve(); name = said or os.environ.get('WEB_BUILDING') or (here.relative_to(HOUSES).parts[0] if here != HOUSES and here.is_relative_to(HOUSES) else None)
    if not name: sys.exit('name the building:  py %s <id of the building> ...' % Path(sys.argv[0]).name)
    f = home(name) / 'web_config.json'
    if not f.exists(): sys.exit('%s does not exist: the building has no data for this export' % f)
    if json.loads(f.read_text(encoding='utf-8')).get('kit') != int(VERSION.split('.')[0]): sys.exit('%s is not written for version %s of the export ("kit": %s is missing); nothing was changed' % (f, VERSION, VERSION.split('.')[0]))
    return name


def record():
    """What made a release: version and fingerprint of the shared files (line ends do not count). Goes into the report of every GLB."""
    h = hashlib.sha256(); [h.update(f.name.encode() + b'\0' + f.read_bytes().replace(b'\r\n', b'\n')) for f in sorted(KIT.glob('*.py')) + sorted(KIT.glob('*.mjs'))]
    return dict(name='tools/bimcraft/web_bimcraft', version=VERSION, sha256=h.hexdigest(), materialsSha256=hashlib.sha256((REPO / 'tools/materials/materials.csv').read_bytes().replace(b'\r\n', b'\n')).hexdigest())


NAME = building(); HERE = home(NAME); WORK = HOUSES / NAME / 'work'; PUBLIC = WORK.parent / 'public'; WS = WORK / 'build/bimcraft_ws'
_at = lambda name, default: Path(os.environ.get('WEB_' + name) or default).resolve()      # another place for a trial run
OUT, TMP, STAGE = _at('SOURCE', WS / 'out'), _at('BUILD', HERE / 'web_build'), _at('STAGE', WORK / 'build/web_stage'); IN = TMP / 'in'


def room_for(gb, wait=240):
    """Waits until this computer has gb of free memory (several programs share it); goes on after `wait` seconds with a note."""
    if os.name != 'nt': return
    class S(ctypes.Structure): _fields_ = [('n', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ('total', 'free', 'tpage', 'fpage', 'tvirt', 'fvirt', 'ext')]
    t = time.time(); said = False
    while time.time() - t < wait:
        s = S(); s.n = ctypes.sizeof(S); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        if min(s.free, s.fpage) > gb * 2 ** 30: return
        if not said: print('waiting for memory: %.1f GB free' % (min(s.free, s.fpage) / 2 ** 30), flush=True); said = True
        time.sleep(1.5)
    print('memory still short, going on')
