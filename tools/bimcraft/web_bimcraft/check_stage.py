"""Contract of the staged release: schemas, registry against the GLB, hashes, ids. py check_stage.py <stage folder>"""
import gzip
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

import jsonschema

HERE = Path(__file__).resolve().parent; REPO = HERE.parents[2]; STAGE = Path(sys.argv[1]).resolve(); MODELS = STAGE / 'models'; sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / 'tools/model-pipeline'))
from bim_registry import validate_registry  # noqa: E402
from hanging import floors_shown, from_glb, hanging  # noqa: E402

read = lambda f: json.loads(f.read_text(encoding='utf-8')); bad = []; config = read(Path(os.environ['WEB_DATA']) / 'web_config.json')


def ok(name, good, note=''):
    print('%-4s %s %s' % ('PASS' if good else 'FAIL', name, note))
    if not good: bad.append(name)


def schema(name, data):
    e = sorted(jsonschema.Draft202012Validator(read(REPO / 'docs' / name)).iter_errors(data), key=str); ok('schema ' + name, not e, '; '.join('%s: %s' % ('/'.join(map(str, q.path)), q.message[:160]) for q in e[:4]))


building, catalog = read(STAGE / 'building.json'), read(MODELS / 'catalog.json'); schema('building.schema.json', building); entry = catalog['models'][0]; file = lambda k: MODELS / entry[k]
views = read(file('metadata'))
schema('viewer-metadata.schema.json', views); bim = read(file('bim')); schema('bim-registry.schema.json', bim); docs, sizes = {}, {}
for k in ('building', 'surroundings'):
    z = file(k).read_bytes(); g = gzip.decompress(z); docs[k] = json.loads(g[20:20 + struct.unpack('<I', g[12:16])[0]]); r = read(MODELS / entry[k].replace('.glb.gz', '.report.json')); o = r['optimization']; ok('hashes ' + k, hashlib.sha256(z).hexdigest() == o['gzipSha256'] and hashlib.sha256(g).hexdigest() == r['glb']['sha256'] and len(z) < 100 * 2**20, '%.1f MB' % (len(z) / 1e6)); ok('EXT_meshopt ' + k, 'EXT_meshopt_compression' in docs[k].get('extensionsRequired', docs[k].get('extensionsUsed', [])))
try: v = validate_registry(bim, docs['building'], entry['id'], entry['sourceSha256']); ok('registry against the GLB', True, json.dumps(v))
except ValueError as e: ok('registry against the GLB', False, str(e)[:900])
ok('hash in the name of the BIM file', hashlib.sha256(file('bim').read_bytes()).hexdigest()[:16] in entry['bim'])
ids = [n['extras']['viewer_id'] for d in docs.values() for n in d['nodes'] if 'mesh' in n]; ok('unique ids', len(ids) == len(set(ids)), str(len(ids)))
if 'ifc' in entry: i = file('ifc'); r = read(i.with_suffix('.report.json')); ok('IFC belongs to these files', hashlib.sha256(i.read_bytes()).hexdigest() == r['ifczipSha256'] and not r['geometryErrors'], '%.1f MB' % (i.stat().st_size / 1e6))
else: print('note no IFC in the stage')
build = Path(os.environ['WEB_BUILD']); bodies, zones = from_glb(build / 'building.glb'), read(build / 'zones.json'); share = floors_shown(bodies, zones); ok('Dollhouse: floors of the rooms are shown', all(v >= .8 for v in share.values()), ', '.join('%s %.0f %%' % (k, v * 100) for k, v in share.items()))
air = [b for b in hanging(bodies, zones) if not any(re.search(k, b['id']) for k in config.get('hanging', {}))]; ok('Dollhouse: nothing hangs in the air', not air, '%d %s' % (len(air), [(b['id'], b['floors'][0]) for b in air[:20]]))
rooms = {r for e in bim['elements'] for r in e['roomIds']}; print('     rooms named:', len(rooms)); used = {'./' + f.relative_to(MODELS).as_posix() for f in (MODELS / entry['id']).iterdir()}; named = {entry[k] for k in ('building', 'surroundings', 'bim', 'metadata', 'ifc') if k in entry}; ok('files of the catalog exist', named <= used)
print('RESULT', 'FAIL ' + ', '.join(bad) if bad else 'PASS'); sys.exit(bool(bad))
