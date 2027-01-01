"""Check the materials of a web model or a bim.json against the material library (tools/materials/materials.csv).

python materials_check.py building.glb [surroundings.glb] [bim.json] [--map material_map.csv] [--json out.json] [--lines N]

Reads plain, compressed and gzipped GLB files. The id of a material comes from extras.materialId, then from the map of the building,
then from its name. Without --map the script looks for work/build/material_map.csv in the building folder of the file.
Finds: names that are not in the library, colours outside the range, opaque window glass, bare metal without metalness, wrong
roughness and pictures that are too coarse. A value with a reason in the map is listed as accepted.
Exit code: 0 nothing found, 1 findings.
"""
import argparse, collections, gzip, json, math, pathlib, shutil, struct, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'materials')]
import materials
from requirements_check import NotTested, load, path, pool, run, show
import numpy as np

DTYPE = {5120: 'i1', 5121: 'u1', 5122: '<i2', 5123: '<u2', 5125: '<u4', 5126: '<f4'}
WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
SAMPLE, PIECES = 4000, 60       # triangles for each piece and pieces for each material: enough for the size of a picture


def read_glb(data):
    if data[:2] == b'\x1f\x8b': data = gzip.decompress(data)
    if data[:4] != b'glTF': raise ValueError('not a GLB file')
    n = struct.unpack('<I', data[12:16])[0]; return json.loads(data[20:20 + n]), memoryview(data)[28 + n:]


def view(doc, binary, i): v = doc['bufferViews'][i]; o = v.get('byteOffset', 0); return binary[o:o + v['byteLength']]


def accessor(doc, binary, i):
    a = doc['accessors'][i]; v = doc['bufferViews'][a['bufferView']]; d = np.dtype(DTYPE[a['componentType']]); w = WIDTH[a['type']]; step = v.get('byteStride') or d.itemsize * w; o = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    r = np.ndarray((a['count'], w), d, binary, o, (step, d.itemsize)); return r / np.iinfo(d).max if a.get('normalized') else r


def picture_sizes(doc, binary):
    """{material: width of its picture in metres}, median over the area."""
    parts = collections.defaultdict(list); seen = set()
    for node in doc.get('nodes', []):
        if 'mesh' not in node or node['mesh'] in seen: continue
        seen.add(node['mesh']); scale = node.get('scale', [1, 1, 1])[0] if 'matrix' not in node else math.dist(node['matrix'][:3], (0, 0, 0))
        for p in doc['meshes'][node['mesh']]['primitives']:
            m = p.get('material')
            if m is None or 'TEXCOORD_0' not in p['attributes'] or 'baseColorTexture' not in doc['materials'][m].get('pbrMetallicRoughness', {}) or len(parts[m]) >= PIECES: continue
            P, U = accessor(doc, binary, p['attributes']['POSITION']), accessor(doc, binary, p['attributes']['TEXCOORD_0']); n = doc['accessors'][p['indices']]['count'] if 'indices' in p else len(P)
            index = accessor(doc, binary, p['indices'])[:, 0] if 'indices' in p else np.arange(n); T = index[:n // 3 * 3].reshape(-1, 3); T = T[::max(1, len(T) // SAMPLE)]; A, B = P[T].astype(float) * scale, U[T].astype(float)
            d1, d2, u1, u2 = A[:, 1] - A[:, 0], A[:, 2] - A[:, 0], B[:, 1] - B[:, 0], B[:, 2] - B[:, 0]; det = u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]; area = np.linalg.norm(np.cross(d1, d2), axis=1); ok = (abs(det) > 1e-9) & (area > 1e-4)
            if ok.any(): parts[m].append((np.linalg.norm((d1[ok] * u2[ok, 1:] - d2[ok] * u1[ok, 1:]) / det[ok, None], axis=1), area[ok]))
    out = {}
    for m, q in parts.items():
        if q: s, w = (np.concatenate(x) for x in zip(*q)); o = np.argsort(s); out[m] = float(s[o][np.searchsorted(np.cumsum(w[o]), w.sum() / 2)])
    return out


def geometry(file, doc, binary):
    """The file with readable geometry; None if it is compressed and node is not there."""
    if not any('EXT_meshopt_compression' in v.get('extensions', {}) for v in doc.get('bufferViews', [])): return doc, binary
    if not shutil.which('node'): return None
    with tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d) / 'plain.glb'; done = subprocess.run(['node', str(HERE.parent / 'model-pipeline/meshopt_decode.mjs'), str(file), str(out)], capture_output=True, text=True)
        return read_glb(out.read_bytes()) if done.returncode == 0 else None


class Materials:
    """All inputs of the check. web = [(file, name, id or None, known, values)]"""
    def __init__(self, glbs=(), bim=None, names=None):
        self.lib = materials.Library(); self.bim = bim or {}; self.names = names or {}; self.web = []; self.reasons = []; self.unread = []
        for file in glbs:
            file = pathlib.Path(file); doc, binary = read_glb(file.read_bytes()); plain = geometry(file, doc, binary); sizes = picture_sizes(*plain) if plain else {}; pictures = {}
            if not plain: self.unread.append(file.name)
            used = {p.get('material') for m in doc.get('meshes', []) for p in m['primitives']}
            for i, m in enumerate(doc.get('materials', [])):
                if i not in used: continue
                p = m.get('pbrMetallicRoughness', {}); f = p.get('baseColorFactor', [1, 1, 1, 1]); mean, cover, width = [1, 1, 1], 1.0, None
                if 'baseColorTexture' in p:
                    t = p['baseColorTexture']['index']
                    if t not in pictures: pictures[t] = materials.picture(bytes(view(doc, binary, doc['images'][doc['textures'][t]['source']]['bufferView'])))
                    mean, cover, width = pictures[t]
                name = m.get('name', ''); said = m.get('extras', {}).get('materialId'); mid = said if said in self.lib.ids else None if said else self.lib.id_of(name, self.names)
                self.web.append((file.name, name, mid, bool(mid) or not said and self.lib.known(name, self.names), dict(colour=[a * b for a, b in zip(f, mean)], roughness=p.get('roughnessFactor', 1), metalness=p.get('metallicFactor', 1), opacity=f[3] * cover if m.get('alphaMode') == 'BLEND' else 1.0, pixels=width / sizes[i] if width and sizes.get(i) else None)))


def library_ids(m):
    """Material ids in bim.json exist, and the category of the type fits."""
    said = [(e, path(e, 'properties.materialId')) for e in pool(m.bim, 'elements')]; said = [(e, i) for e, i in said if i]; types = {t.get('id'): t.get('materialCategory') for t in pool(m.bim, 'types')}; out = []
    if not said: raise NotTested('no material ids in bim.json')
    for e, i in said:
        if i not in m.lib.ids: out.append(f'{e.get("id")}: "{i}" is not in the library'); continue
        has, want = types.get(e.get('typeId')), m.lib.get(i)['Category']
        if has and 'unknown' not in (has, want) and has != want: out.append(f'{e.get("id")}: {i} is {want}, the type says {has}')
    return out


OWN = {'too light': 'Colour', 'too dark': 'Colour', 'hue': 'Colour', 'roughness': 'Roughness', 'metalness': 'Metalness', 'metal without metalness': 'Metalness', 'opacity': 'Opacity', 'opaque glass': 'Opacity'}


def explained(kind, value, row):
    """The map gives a reason and this very value. A wish of the map that is not carried out yet stays a finding."""
    key = OWN.get(kind); want = row.get(key) if key and row.get('Reason') else None
    if not want: return False
    if key == 'Colour': return max(abs(a - b) for a, b in zip(materials.from_hex(want), value['colour'])) < .03
    return abs(float(want) - value[key.lower()]) < .02


def web_values(m):
    """Colour, roughness, metalness, opacity and picture of every material in the web file."""
    if not m.web: raise NotTested('needs a GLB file')
    out = []; m.reasons = []
    for file, name, mid, known, v in m.web:
        if not mid:
            if not known: out.append(f'{name or "(no name)"}: not in the library and not in the map')
            continue
        found = m.lib.judge(mid, **v); row = m.names.get(materials.plain(name), {})
        for fine in (True, False):
            some = [x for x in found if explained(x[0], v, row) == fine]
            if some: (m.reasons if fine else out).append(f'{name}: {"; ".join(f"{k} ({t})" for k, t in some)} [{mid}]' + (f' – {row["Reason"]}' if fine else ''))
    return out


def check(glbs=(), bim=None, names=None, req=None):
    m = Materials(glbs, bim, names); return run((req or load()).rules, 'materials_check', globals(), m), m


def find_map(file):
    for p in pathlib.Path(file).resolve().parents:
        q = p / 'work/build/material_map.csv'
        if q.is_file(): return q
        if p.parent.name == 'reconstructions': return None


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('files', nargs='+'); p.add_argument('--map'); p.add_argument('--json'); p.add_argument('--lines', type=int, default=30); a = p.parse_args()
    glbs = [f for f in a.files if not f.endswith('.json')]; bims = [f for f in a.files if f.endswith('.json')]; where = a.map or find_map(a.files[0])
    rows, m = check(glbs, json.loads(pathlib.Path(bims[0]).read_text(encoding='utf-8-sig')) if bims else None, materials.read_map(where) if where else None)
    print(f'Library: {len(m.lib.ids)} materials. Map: {where or "none"}. {len(m.web)} materials in the web files.'); show(rows, a.lines)
    if m.reasons: print(f'{len(m.reasons)} values outside the range have a reason in the map:', *m.reasons[:a.lines], sep='\n       ')
    if m.unread: print('Size of the pictures not tested, node is missing:', ', '.join(m.unread))
    if a.json: pathlib.Path(a.json).write_text(json.dumps(dict(rules=rows, reasons=m.reasons), ensure_ascii=False, indent=1), encoding='utf-8')
    return 1 if any(r['findings'] for r in rows) else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
