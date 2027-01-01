"""Plants on stairs: leaves and stems inside the walking space (0.05 to 2.1 m above the treads) of every outdoor stair.
py plant_check.py [file.glb, default out/export/All.glb]   prints stair, plant, covered part of the stair; exit 1 when a plant covers more than 0.10 m2 of the inner run."""
import json, struct, sys
from house import ID, PRE
import kit  # noqa: F401  (finds tools/bimcraft)
import words
from pathlib import Path
import numpy as np
from shapely import STRtree, make_valid
from shapely.geometry import Polygon
from shapely.ops import unary_union

f = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('out') / 'export/All.glb'
b = f.read_bytes(); n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n]); B = b[28 + n:]
if not any('viewer_category' in (o.get('extras') or {}) for o in j['nodes']):              # a GLB of a package or of join.py export: the categories stand in its .bimc
    q = f.with_suffix('.bimc'); q = q if q.exists() else Path(__file__).with_name('out') / (ID + '.bimc'); m = json.loads(q.read_text(encoding='utf-8')); nm = {v['guid']: v['name'] for v in m['library'].values()}
    for o in j['nodes']:
        e = m['elements'].get(str((o.get('extras') or {}).get('id')))
        if e:
            p = {nm.get(k): v for k, v in (e.get('params') or {}).items()}; w = str(p.get('XX_WorkSet') or '')[:2]; fam = nm.get(e.get('family')) or ''; c = e['category']
            K = words.codes(fam, p.get('XX_ElementCode')); of = lambda *k: K and all(x.startswith(k) for x in K)      # the element code first, then the element word of the family, then the old words
            o['extras'].update(viewer_category='plant' if of('E35', 'E36.1') or w == '41' and not K else 'stair' if c == 'stair' or of('E20.1', 'E20.2', 'E32.1') or not K and c == 'component' and ('Stair' in fam or 'Steps' in fam or 'Perron' in fam) else 'door' if c == 'component' and of('E11', 'E15') else c, viewer_element_id=p.get('XX_RegistryId') or o.get('name'), viewer_family_name=fam)
DT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32, 5122: np.int16, 5120: np.int8}


def acc(i):
    a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]; k = {'SCALAR': 1, 'VEC3': 3}[a['type']]; t = np.dtype(DT[a['componentType']]); o = v.get('byteOffset', 0) + a.get('byteOffset', 0); st = v.get('byteStride') or t.itemsize * k
    q = np.lib.stride_tricks.as_strided(np.frombuffer(B, np.uint8, st * (a['count'] - 1) + t.itemsize * k, o), (a['count'], t.itemsize * k), (st, 1)).copy().view(t).reshape(-1, k).astype(float)
    return q / np.iinfo(t).max if a.get('normalized') else q


def mat(o):
    if 'matrix' in o: return np.array(o['matrix']).reshape(4, 4).T
    M = np.eye(4); x, y, z, w = o.get('rotation', (0, 0, 0, 1)); R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M[:3, :3] = R * np.array(o.get('scale', (1, 1, 1))); M[:3, 3] = o.get('translation', (0, 0, 0)); return M


W = {}
def walk(i, M):
    M = M @ mat(j['nodes'][i]); W[i] = M
    for c in j['nodes'][i].get('children', []): walk(c, M)


for r in j['scenes'][j.get('scene', 0)]['nodes']: walk(r, np.eye(4))
T = {}
for i, o in enumerate(j['nodes']):
    x = o.get('extras', {})
    if 'mesh' not in o or i not in W or x.get('viewer_category') not in ('stair', 'plant') or x.get('viewer_model_scope') == 'building': continue
    for p in j['meshes'][o['mesh']]['primitives']:
        q = acc(p['attributes']['POSITION']) @ W[i][:3, :3].T + W[i][:3, 3]; k = acc(p['indices'])[:, 0].astype(int)
        T.setdefault((x['viewer_category'], x.get('viewer_element_id') or o['name']), []).append(q[k].reshape(-1, 3, 3))
T = {k: np.concatenate(v) for k, v in T.items()}; bad = 0
flat = lambda t: Polygon(t[:, [0, 2]])
for (c, s), t in sorted(T.items()):
    if c != 'stair' or 'rail' in s or 'cheek' in s: continue
    m = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); a = np.linalg.norm(m, axis=1); up = t[(np.abs(m[:, 1]) > .95 * a) & (a > 1e-5)]
    P = [flat(q) for q in up]; Y = up[:, :, 1].mean(1); tree = STRtree(P); run = unary_union([p.buffer(.002) for p in P]); inner = run.buffer(-.15); lo, hi = up.min((0, 1)), up.max((0, 1))
    for (c2, g), u in T.items():
        if c2 != 'plant' or (u.max((0, 1)) < lo).any() or (u.min((0, 1)) > hi + [0, 2.1, 0]).any(): continue
        hit = []
        for q in u:
            y = q[:, 1].mean(); d = flat(q).buffer(.001)
            for h in tree.query(d, 'intersects'):
                top = max(Y[k] for k in tree.query(P[h].centroid, 'intersects'))
                if .05 < y - top < 2.1: hit.append(d.intersection(P[h]))
        if hit:
            w = make_valid(unary_union(hit)); full, mid = w.area, w.intersection(inner).area; bad += mid > .1; print('%-46s %-36s %5.2f m2 of %5.2f, inner run %5.2f' % (s.removeprefix(PRE), g.removeprefix(PRE), full, run.area, mid))
print(f, 'stairs with a plant in the way:', bad); sys.exit(bool(bad))
