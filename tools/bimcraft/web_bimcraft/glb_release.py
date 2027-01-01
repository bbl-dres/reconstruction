"""Generic parts of a web release: read GLBs, share repeated geometry, clean terrain, write GLBs, compress, check texts, pack.

No building names, paths or state in here: everything comes in as a parameter (web_bimcraft.py holds what is special to this building).
Frame: glTF, metres, Y up.
"""
import gzip
import hashlib
import io
import json
import math
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
DTYPE = {5126: '<f4', 5125: '<u4', 5123: '<u2', 5121: 'u1'}
IDENTITY = np.eye(4).T.reshape(-1).tolist()


def sha(path, algo='sha256'):
    with open(path, 'rb') as f: return hashlib.file_digest(f, algo).hexdigest()


def letters(n):
    """Running number written with consonants only (b, c, d ...): never a word, and never read as a private number by forbidden()."""
    A = 'bcdfghjklmnpqrstvwxz'; t = ''
    while True:
        t = A[n % 20] + t; n = n // 20 - 1
        if n < 0: return t


def slug(t): return re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-') or 'part'


def pictures(m):
    """Every place of a material that names a picture: colour first, then metal and roughness, relief, shade, glow."""
    p = m.get('pbrMetallicRoughness', {}); return [q for q in (p.get('baseColorTexture'), p.get('metallicRoughnessTexture'), m.get('normalTexture'), m.get('occlusionTexture'), m.get('emissiveTexture')) if q]


# ---------------------------------------------------------------- reading
class Source:
    """Several GLB files of one frame as one list of nodes with one table of materials and pictures."""
    def __init__(self, files):
        self.materials, self.pictures, self.nodes, known, pics = [], [], [], {}, {}
        for path in files:
            raw = Path(path).read_bytes(); n = struct.unpack('<I', raw[12:16])[0]; g, b = json.loads(raw[20:20 + n]), raw[28 + n:]; tex, mm = [], []
            assert not g.get('skins') and not g.get('animations')

            def view(i): v = g['bufferViews'][i]; o = v.get('byteOffset', 0); return b[o:o + v['byteLength']]

            def acc(i):
                a = g['accessors'][i]; v = g['bufferViews'][a['bufferView']]; w = WIDTH[a['type']]; assert 'byteStride' not in v or v['byteStride'] == w * np.dtype(DTYPE[a['componentType']]).itemsize
                return np.frombuffer(b, DTYPE[a['componentType']], a['count'] * w, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, w)
            for t in g.get('textures', []):
                im = g['images'][t['source']]; d = view(im['bufferView']); h = hashlib.sha256(d).hexdigest()
                if h not in pics: pics[h] = len(self.pictures); self.pictures.append((d, im.get('mimeType', 'image/jpeg')))
                tex.append(pics[h])
            for m in g['materials']:
                m = json.loads(json.dumps(m))
                for q in pictures(m): q['index'] = tex[q['index']]                         # index of the picture, until the writer gives it a texture
                k = json.dumps(m, sort_keys=True)
                if k not in known: known[k] = len(self.materials); self.materials.append(m)
                mm.append(known[k])
            for nd in g['nodes']:
                if 'mesh' not in nd: continue
                assert not any(k in nd for k in ('matrix', 'translation', 'rotation', 'scale')); pr = []
                for q in g['meshes'][nd['mesh']]['primitives']:
                    P, F = acc(q['attributes']['POSITION']), acc(q['indices']).reshape(-1, 3).astype('i8'); F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]; m = mm[q['material']]
                    uv = 'TEXCOORD_0' in q['attributes'] and bool(pictures(self.materials[m]))
                    if len(F): pr.append((m, P, acc(q['attributes']['NORMAL']), acc(q['attributes']['TEXCOORD_0']) if uv else None, F))
                self.nodes.append((nd['extras'], pr))


def bounds(prims): P = [p[1][p[4]].reshape(-1, 3) for p in prims]; return np.min([q.min(0) for q in P], 0).astype('f8'), np.max([q.max(0) for q in P], 0).astype('f8')


def split_glass(prims, materials):
    return [p for p in prims if materials[p[0]].get('alphaMode') != 'BLEND'], [p for p in prims if materials[p[0]].get('alphaMode') == 'BLEND']


def small_png(data, colours=192):
    """A PNG with a palette, where that is clearly smaller and cannot be told apart: mean change of the visible picture under 2 %, outline the same for 99 % of the points. Else the data as they are."""
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    if im.mode not in ('RGB', 'RGBA'): return data
    q = im.quantize(colours, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE); o = io.BytesIO(); q.save(o, 'PNG', optimize=True); a, b = (np.asarray(k.convert('RGBA')).astype('f4') for k in (im, q)); s = a[..., 3] > 0
    return o.getvalue() if o.tell() < .8 * len(data) and s.any() and abs(a - b)[s][:, :3].mean() < 5 and ((a[..., 3] > 127) == (b[..., 3] > 127)).mean() > .99 else data


def box_prim(lo, hi, line=None, half=.03):
    """A plain box as a primitive without material: between two corners, or (line = two plan points x, z) an upright panel along a line from height lo to height hi."""
    if line is None: X = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    else:
        a, b = np.array(line, 'f8'); n = (b - a) / np.linalg.norm(b - a); n = np.array([-n[1], n[0]]) * half; X = [(p[0], y, p[1]) for p, y in ((a - n, lo), (a + n, lo), (a - n, hi), (a + n, hi), (b - n, lo), (b + n, lo), (b - n, hi), (b + n, hi))]
    X = np.array(X, 'f8'); c = X.mean(0); P, N, F = [], [], []
    for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        k = X[list(q)]; n = np.cross(k[1] - k[0], k[2] - k[0]); n /= max(np.linalg.norm(n), 1e-12); o = len(P)
        if n @ (k.mean(0) - c) < 0: k, n = k[::-1], -n
        P += list(k); N += [n] * 4; F += [(o, o + 1, o + 2), (o, o + 2, o + 3)]
    return None, np.array(P, '<f4'), np.array(N, '<f4'), None, np.array(F, 'i8')


# ---------------------------------------------------------------- writing
class Writer:
    # Numbers are rounded before equal corners are joined: the file packs far better, and nothing visible moves (positions by 0.06 mm at most, directions by 0.4 degrees, patterns by an eighth of a thousandth of their size)
    STEP, TURN, PATTERN = 8192, 128, 4096

    def __init__(self, title, generator, source, credit, material_name, glass=None, finish=None):
        self.d = dict(asset=dict(version='2.0', generator=generator, copyright=credit), scene=0, scenes=[dict(name=title, nodes=[])], nodes=[], meshes=[], materials=[], accessors=[], bufferViews=[], buffers=[{}])
        self.b, self.src, self.mname, self.glass, self.mats, self.tex, self.finish = bytearray(), source, material_name, glass or {}, {}, {}, finish      # finish(material, bytes of its picture or None): last word on a material

    def view(self, data, target=None):
        self.b += b'\0' * (-len(self.b) % 4); v = dict(buffer=0, byteOffset=len(self.b), byteLength=len(data)); self.b += data
        if target: v['target'] = target
        self.d['bufferViews'].append(v); return len(self.d['bufferViews']) - 1

    def acc(self, a, typ, target, box=False):
        q = dict(bufferView=self.view(a.tobytes(), target), componentType={'float32': 5126, 'uint16': 5123, 'uint32': 5125}[a.dtype.name], count=int(a.shape[0]), type=typ)
        if box: q.update(min=a.min(0).tolist(), max=a.max(0).tolist())
        self.d['accessors'].append(q); return len(self.d['accessors']) - 1

    def material(self, i):
        """Index in the written file; i = index of the source or a finished material (dict)."""
        k = json.dumps(i, sort_keys=True) if isinstance(i, dict) else i
        if k in self.mats: return self.mats[k]
        m = json.loads(json.dumps(i if isinstance(i, dict) else self.src.materials[i])); pbr = m.setdefault('pbrMetallicRoughness', {}); q = pbr.get('baseColorTexture'); picture = self.src.pictures[q['index']][0] if q else None
        for q in pictures(m):
            if q['index'] not in self.tex:
                data, mime = self.src.pictures[q['index']]; data = small_png(data) if mime == 'image/png' else data; self.d.setdefault('samplers', [dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)])
                self.d.setdefault('images', []).append(dict(bufferView=self.view(data), mimeType=mime, name='pattern %d' % (len(self.d.get('images', [])) + 1))); self.tex[q['index']] = len(self.d.setdefault('textures', [])); self.d['textures'].append(dict(source=len(self.d['images']) - 1, sampler=0))
            q['index'] = self.tex[q['index']]
        if m.get('name') in self.glass: pbr['baseColorFactor'] = list(self.glass[m['name']])
        if not isinstance(i, dict): m['name'] = self.mname(m.get('name', ''))
        if self.finish: self.finish(m, picture)
        self.mats[k] = len(self.d['materials']); self.d['materials'].append(m); return self.mats[k]

    def mesh(self, name, prim, centre=0, rigid=None):
        """Welded mesh of one primitive (equal corners once, unused ones dropped). Returns (index, triangles) or None."""
        m, P, N, U, F = prim; r = lambda a, k: np.round(a.astype('f8') * k) / k; C = [r(P - np.asarray(centre, 'f8'), self.STEP), r(N, self.TURN)] + ([r(U, self.PATTERN)] if U is not None else []); Q = np.ascontiguousarray(np.concatenate(C, 1).astype('<f4')) + 0.0
        R = np.ascontiguousarray(Q[F.reshape(-1)]); _, idx, inv = np.unique(R.view('V%d' % (4 * Q.shape[1])).reshape(-1), return_index=True, return_inverse=True); o = np.argsort(idx); rank = np.empty(len(o), 'i8'); rank[o] = np.arange(len(o))
        S = R[idx[o]].copy(); G = rank[inv.reshape(-1)].reshape(-1, 3); G = G[(G[:, 0] != G[:, 1]) & (G[:, 1] != G[:, 2]) & (G[:, 0] != G[:, 2])]
        if not len(G): return None
        n = S[:, 3:6]; l = np.linalg.norm(n, axis=1, keepdims=True); S[:, 3:6] = np.round(np.where(l > 1e-9, n / np.maximum(l, 1e-9), (0, 1, 0)).astype('f8') * 8192) / 8192      # of length 1 within 0.0002, and short numbers
        a = dict(POSITION=self.acc(S[:, :3].astype('<f4'), 'VEC3', 34962, True), NORMAL=self.acc(S[:, 3:6].astype('<f4'), 'VEC3', 34962))
        if U is not None: a['TEXCOORD_0'] = self.acc(S[:, 6:8].astype('<f4'), 'VEC2', 34962)
        self.d['meshes'].append(dict(name='%s-%s' % (name, letters(len(self.d['meshes']))), primitives=[dict(attributes=a, indices=self.acc(G.reshape(-1).astype('<u2' if len(S) < 65535 else '<u4'), 'SCALAR', 34963), material=self.material(m), mode=4)])); return len(self.d['meshes']) - 1, len(G)

    def node(self, name, mesh, extras, matrix=None):
        nd = dict(name=name, mesh=mesh, extras=extras)
        if matrix is not None and matrix != IDENTITY: nd['matrix'] = matrix
        self.d['nodes'].append(nd); self.d['scenes'][0]['nodes'].append(len(self.d['nodes']) - 1)

    def write(self, path, extras):
        self.b += b'\0' * (-len(self.b) % 4); self.d['buffers'] = [dict(byteLength=len(self.b))]; self.d['scenes'][0]['extras'] = extras; j = json.dumps(self.d, separators=(',', ':'), ensure_ascii=False).encode(); j += b' ' * (-len(j) % 4)
        with open(path, 'wb') as f: f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + len(self.b)) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(self.b), b'BIN\0')); f.write(self.b)


# ---------------------------------------------------------------- shared geometry
def kabsch(Q, P):
    """Proper rigid motion Q -> P (both centred) and its largest residual."""
    U, _, V = np.linalg.svd(Q.T @ P); D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(V.T @ U.T)); R = V.T @ D @ U.T; return R, float(np.abs(Q @ R.T - P).max())



def rigid(Q, P):
    """Rotation, shift and largest residual Q -> P; a pure shift, where that fits, without a trace of turning."""
    s = P - Q; t = np.round(s.mean(0) * Writer.STEP) / Writer.STEP; r = float(np.abs(s - t).max())
    if r < .75 / Writer.STEP: return np.eye(3), t, r
    q, p = Q.mean(0), P.mean(0); R, r = kabsch(Q - q, P - p); return R, p - R @ q, r


class Shapes:
    """Finds elements that are the same body in another place, so that one mesh serves them all."""
    def __init__(self, tolerance=2e-4): self.groups, self.tol, self.worst = defaultdict(list), tolerance, 0.

    @staticmethod
    def middle(A): return np.round(A.mean(0) * Writer.STEP) / Writer.STEP     # on the same grid as the corners: faces of different elements in one plane stay in one plane

    def find(self, key, prims, loose=False):
        """(group or None, centre, matrix of the placement); patterns laid in building metres (uv) stay where they are. loose (plants): compared by the middles and sizes of the triangles in their order, pattern and normals come from the first one."""
        if loose:
            T3 = np.concatenate([p[1][p[4]] for p in prims]).astype('f8'); A = T3.mean(1); c = self.middle(A); size = np.linalg.norm(np.cross(T3[:, 1] - T3[:, 0], T3[:, 2] - T3[:, 0]), axis=1); k = ('loose', key, tuple((p[0], len(p[4])) for p in prims)); T = np.eye(4); T[:3, 3] = c
            for g in self.groups[k]:
                if len(A) < 4 or abs(size - g['size']).max() > 1e-3 * size.max(): continue
                R, t, r = rigid(g['A'], A - c)
                if r < self.tol: self.worst = max(self.worst, r); T[:3, :3] = R; T[:3, 3] = c + t; return g, c, T
            g = dict(A=A - c, size=size, prims=prims, new=True); self.groups[k].append(g); return g, c, T
        A = np.concatenate([p[1] for p in prims]).astype('f8'); fixed = any(p[3] is not None for p in prims); c = np.zeros(3) if fixed else self.middle(A); k = (key, tuple((p[0], len(p[1]), len(p[4])) for p in prims)); T = np.eye(4); T[:3, 3] = c
        if not fixed:
            for g in self.groups[k]:
                if not all(np.array_equal(p[4], q[4]) for p, q in zip(prims, g['prims'])): continue
                R, t, r = rigid(g['A'], A - c)
                if r < self.tol: self.worst = max(self.worst, r); T[:3, :3] = R; T[:3, 3] = c + t; return g, c, T
        g = dict(A=A - c, prims=prims, new=True)
        if not fixed: self.groups[k].append(g)
        return g, c, T


# ---------------------------------------------------------------- terrain
def terrain_surface(items):
    """Terrain solids: keep the ground surface and the walls at open edges, drop the undersides and the walls between neighbours. items = lists of primitives, changed in place."""
    key = lambda P: np.round(P.astype('f8') * 1000).astype('i8'); edge = Counter(); parts = []; before = after = 0
    for pr in items:
        for j, (m, P, N, U, F) in enumerate(pr):
            Q = P[F].astype('f8'); n = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]); l = np.linalg.norm(n, axis=1); ny = n[:, 1] / np.where(l > 0, l, 1); up, side = ny > .02, abs(ny) <= .02; K = key(P)
            for f in F[up]:
                a = [tuple(K[i]) for i in f]
                for u, v in ((a[0], a[1]), (a[1], a[2]), (a[2], a[0])): edge[(u, v) if u < v else (v, u)] += 1
            parts.append((pr, j, F, up, side, K))
    rim = set()
    for (u, v), c in edge.items():
        if c == 1: a, b = (u[0], u[2]), (v[0], v[2]); rim.add((a, b) if a < b else (b, a))
    for pr, j, F, up, side, K in parts:
        keep = up.copy()
        for i in np.nonzero(side)[0]: e = sorted({(K[k][0], K[k][2]) for k in F[i]}); keep[i] = len(e) == 2 and (e[0], e[1]) in rim
        before += len(F); after += int(keep.sum()); m, P, N, U, _ = pr[j]; pr[j] = (m, P, N, U, F[keep])
    return dict(before=before, after=after, openEdges=len(rim))


# ---------------------------------------------------------------- Dollhouse: linings of the outer walls
def lining(prims, distance, deep, top=1e9):
    """Splits primitives into what stays in Dollhouse and what lines an outer wall and goes with it. distance(xyz) = distance behind the inner face of the outer walls (0 outside);
    connected parts that lie wholly above top (cornices) go with the ceiling, i.e. count as lining too.
    Returns [(primitive, lines an outer wall)]."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    out = []
    for m, P, N, U, F in prims:
        b = distance(P)[F]
        if b.max() <= deep: out.append(((m, P, N, U, F), True)); continue
        if b.min() > deep and P[F][..., 1].max() < top: out.append(((m, P, N, U, F), False)); continue
        _, w = np.unique(np.round(P.astype('f8') * 1000).astype('i8'), axis=0, return_inverse=True); T = w.reshape(-1)[F]; c = connected_components(coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), shape=(T.max() + 1,) * 2), directed=False)[1][T[:, 0]]
        far = np.zeros(c.max() + 1); np.maximum.at(far, c, b.max(1)); foot = np.full(c.max() + 1, 1e9); np.minimum.at(foot, c, P[F][..., 1].min(1)); size = np.linalg.norm(np.ptp(P[F][..., [0, 2]], axis=1), axis=1); long = size > 2 * deep      # longer than the zone is deep: runs along the outer wall
        off = (size > 3.3 * deep) & (distance(P[F].mean(1)) <= deep) | (far[c] <= deep) | (foot[c] > top) | ((b.max(1) <= deep) & (long | (np.ptp(b, axis=1) <= .15)))
        n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]).astype('f8'); a = np.linalg.norm(n, axis=1); n /= np.maximum(a, 1e-15)[:, None]; key = np.c_[c, np.round(n, 2), np.round((P[F[:, 0]] * n).sum(1), 2)] + 0.
        face = np.unique(key, axis=0, return_inverse=True)[1].reshape(-1); few = np.bincount(face) <= 8; part = np.bincount(face, a * off) > .5 * np.bincount(face, a) + 1e-9; off = np.where(few[face], part[face], off)      # a plain face goes or stays as a whole, never one triangle of it
        for s, f in ((~off, False), (off, True)):
            if s.any(): out.append(((m, P, N, U, F[s]), f))
    return out


# ---------------------------------------------------------------- release files
def forbidden(files, patterns, limit=100 * 2**20):
    """No local paths, private record ids or file names in anything that ships: texts of JSON files, GLB headers and plain text files."""
    bad = []
    for f in files:
        b = f.read_bytes()
        if f.stat().st_size >= limit: bad.append((f.name, 'over 100 MiB'))
        if f.suffix == '.ifczip':
            import io, zipfile
            z = zipfile.ZipFile(io.BytesIO(b)); b = z.read(z.namelist()[0])
        b = gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b; g = b[:4] == b'glTF'; t = (b[20:20 + struct.unpack('<I', b[12:16])[0]] if g else b).decode('utf-8')
        if f.suffix == '.ifczip': t = '\n'.join(k for k in set(re.findall(r"'([^'\n]*)'", t)) if not re.fullmatch(r'[0-3][0-9A-Za-z_$]{21}', k))      # names and texts only, not the numbers and not the GlobalIds
        elif g or f.suffix == '.json':
            texts, stack = [], [json.loads(t)]
            while stack:
                q = stack.pop(); stack += list(q.values()) if isinstance(q, dict) else q if isinstance(q, list) else []
                if isinstance(q, str): texts.append(q)
            t = '\n'.join(texts)
        for r in patterns:
            h = re.findall(r, t)
            if h: bad.append((f.name, r, len(h), h[:3]))
    return bad


def map_system(name):
    """Checks that a coordinate system can hold a model: projected, metres, axes east and north. Returns its pyproj record."""
    from pyproj import CRS
    try: c = CRS.from_user_input(name)
    except Exception: raise SystemExit('coordinate system %r is not known; write it as "EPSG:2056"' % name)
    A = c.axis_info[:2]
    if not c.is_projected or any(abs(k.unit_conversion_factor - 1) > 1e-9 for k in A) or sorted(k.direction for k in A) != ['east', 'north']: raise SystemExit('coordinate system %s (%s) cannot be used: it must be a projected system in metres with axes east and north' % (name, c.name))
    return c


def to_wgs84(crs, E, N):
    """(latitude, longitude, grid convergence in degrees) of a point: for sun and display. The convergence is positive where true north lies west of grid north."""
    from pyproj import Geod, Transformer
    c = map_system(crs); lon, lat = Transformer.from_crs(c, 'EPSG:4326', always_xy=True).transform(E, N); back = Transformer.from_crs('EPSG:4326', c, always_xy=True)
    if not (math.isfinite(lon) and math.isfinite(lat)): raise SystemExit('the origin %s, %s lies outside %s (%s)' % (E, N, crs, c.name))
    (x0, y0), (x1, y1) = back.transform(lon, lat), back.transform(lon, lat + 1e-3); true = Geod(ellps='WGS84').inv(lon, lat, lon, lat + 1e-3)[2]; scale = math.hypot(x1 - x0, y1 - y0) / true
    if abs(scale - 1) > .005: raise SystemExit('coordinate system %s (%s) cannot be used here: a metre on the map is %.3f m on the ground' % (crs, c.name, 1 / scale))
    return lat, lon, math.degrees(math.atan2(x0 - x1, y1 - y0))


def georeference(model_id, crs, origin_E, origin_N, height, x_axis_from_east, status, vertical):
    """model_georeference.json: x_axis_from_east = direction of the model's x axis, degrees counter-clockwise from grid east. Returns (record, latitude, longitude, ENU -> model degrees).
    The control points are calculated from the origin: they show how to convert, they do not test the position (that do the reference points)."""
    lat, lon, convergence = to_wgs84(crs, origin_E, origin_N); enu = round(-x_axis_from_east + convergence, 4) + 0.; a = math.radians(x_axis_from_east); ctl = []
    for name, (x, y, z) in (('model origin', (0, 0, 0)), ('20 m along model x', (20, 0, 0)), ('20 m along model y (glTF -z)', (0, 20, 0)), ('10 m above the origin', (0, 0, 10))):
        ctl.append(dict(name=name, gltf=[x, z, -y], projected=[round(origin_E + x * math.cos(a) - y * math.sin(a), 3), round(origin_N + x * math.sin(a) + y * math.cos(a), 3)], height_m=round(z + height, 3)))
    return dict(schemaVersion=1, modelId=model_id, status=status, frame='East, North, Up (ENU)', origin_wgs84=[round(lon, 6), round(lat, 6), height], architectural_rotation_degrees=enu,
                projected=dict(crs=crs, crs_name=map_system(crs).name, origin_E=round(origin_E, 3), origin_N=round(origin_N, 3), model_x_from_grid_east_degrees=round(x_axis_from_east, 4)), vertical=dict(datum=vertical, origin_height_m=height), control_points=ctl), round(lat, 6), round(lon, 6), enu


def write_json(path, value, compact=False):
    path.write_text(json.dumps(value, ensure_ascii=False, **(dict(separators=(',', ':')) if compact else dict(indent=2))) + '\n', encoding='utf-8')


def compress(glb, record):
    """Meshopt and gzip by the shared pipeline (tools/model-pipeline must be on sys.path). record = the asset's report before compression. Returns the delivery file (.glb.gz) and its report."""
    from optimize_models import optimize_asset
    write_json(glb.with_suffix('.report.json'), record)
    for old in glb.parent.glob(glb.stem + '-meshopt-*'): old.unlink()          # written only by this function
    d, r = optimize_asset(glb); z = d if d.suffix == '.gz' else d.with_name(d.name + '.gz'); r['asset'] = z.name; r['optimization']['deliveryEncoding'] = 'gzip'; return z, r
