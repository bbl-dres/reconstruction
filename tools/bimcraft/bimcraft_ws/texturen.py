"""Drawn surfaces of the model: collects TEX of every tex_<package>.py, draws the pictures, puts them on the materials (no photograph is used).

    py texturen.py [package ...]   -> out/tex/*.jpg|png and out/tex/sheet_<package>.jpg (each picture beside its colour)
    py texturen.py glb IN.glb OUT.glb   -> copy of a package's GLB with the pictures, for render.sh
    lines(names, n)                -> `material` commands with the pictures for the native model (BIMCraft holds 32 pictures, 10 are its template's: the first n of NATIVE)
    texturise(glb, colours)        -> pictures into a GLB of BIMCraft: faces are found by the colour of their material, so every colour must be unique

TEX = {'XX Material': (function, width_m, height_m[, options])}; function() -> PIL picture, RGB or RGBA (gaps: cut-out).
options: turn degrees on level faces | phase (x, y) a corner of the picture lies here | foot z height at which its lower edge lies on walls | once (x, y) the picture is laid one single time with its lower left corner here (whole room floors) | tint True: neutral picture, takes the colour of the material |
         leaves True: tinted leaf cards, lit like a round crown | low True: low plants, lit from above | clear True: picture with alpha on glass, blended | smooth degrees: faces that meet at less are shaded round | web True: only in the web files |
         round True: picture wound round an upright shaft |
         fit True: the whole picture covers the body once, along the wall and in height (reliefs) | each True: with fit, every connected piece of the body shows the picture once, turned as it stands (capitals, rows of consoles) |
         lay [(x0, y0, x1, y1, turn), ...]: one picture for several rectangles of a floor; each starts in the corner that lies lower left when the picture is turned by 0, 90, 180 or 270 degrees (corners, borders, halves of one pattern); + 360 mirrored, a sixth value starts that many metres into the picture | band [(ax, ay, bx, by), ...]: border strips; u runs along the nearest line, v to its left, whole repeats |
         cells (columns, rows): leaf cards, every 2 triangles are a quad (0 1 2, 0 2 3) that shows one whole cell of the picture, row by row from the lower left (keep a clear margin in each cell) |
         name 'file name' when one function serves several materials
UV in metres of the building: level faces x, y; walls along the wall and z; slopes across and along the fall."""
import re
import hashlib, importlib, inspect, io, json, math, struct, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from kit import HERE, MATERIALS, OUT, cmd

T = OUT / 'tex'
hexa = lambda c: np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], float)
lin = lambda c: np.where(np.asarray(c, float) / 255 <= .04045, np.asarray(c, float) / 255 / 12.92, ((np.asarray(c, float) / 255 + .055) / 1.055) ** 2.4)
from house import PARTS as PACK


def table(only=None):
    """{material: (file stem, w, h, options, package, function)}"""
    R = {}
    for p in PACK:
        if only and p not in only or not (HERE / ('tex_%s.py' % p)).exists(): continue
        m = importlib.import_module('tex_' + p)
        for k, t in m.TEX.items():
            f, w, h = t[:3]; o = dict(t[3]) if len(t) > 3 else {}
            if k in R: print('  two pictures for', k, R[k][4], p, '- the first stays'); continue
            R[k] = (o.get('name') or '%s_%s' % (p, k[3:].lower().replace(' ', '_')), w, h, o, p, f)
    return R


def draw(only=None):
    T.mkdir(parents=True, exist_ok=True); R = table(only); done = set()
    for k, (n, w, h, o, p, f) in R.items():
        if n in done: continue
        done.add(n); im = f(); assert max(im.size) <= 2048, (k, im.size)
        for x in ('.jpg', '.png'): (T / (n + x)).unlink(missing_ok=True)
        if im.mode == 'RGBA': im.save(T / (n + '.png'), optimize=True)
        else: im.convert('RGB').save(T / (n + '.jpg'), quality=88, optimize=True)
    for p in {v[4] for v in R.values()}:
        L = [(k, v) for k, v in R.items() if v[4] == p]; s = Image.new('RGB', (5 * 300, (len(L) + 4) // 5 * 330), '#ffffff'); d = ImageDraw.Draw(s)
        for i, (k, v) in enumerate(L):
            im = Image.open(file(v[0])).convert('RGBA'); im.thumbnail((290, 270)); x, y = i % 5 * 300, i // 5 * 330; s.paste(im, (x, y), im); d.rectangle((x, y + 272, x + 290, y + 292), fill=MATERIALS.get(k, ('#ffffff', 0))[0]); d.text((x + 2, y + 295), '%s  %.2f x %.2f m' % (k[3:], v[1], v[2]), fill='#000000')
        s.save(T / ('sheet_%s.jpg' % p), quality=88)
    print('pictures', len(done)); return R


def file(stem): return next((p for p in (T / (stem + '.png'), T / (stem + '.jpg')) if p.exists()), None)


NATIVE = []                                                                     # materials whose picture also goes into the native file, most important first (set by join.py)


def lines(names, n=22):
    R = table(); L = [k for k in [*NATIVE, *R] if k in R and k in names and not R[k][3].get('web') and (f := file(R[k][0])) and f.suffix == '.jpg']; pick, pics = [], set()
    for k in dict.fromkeys(L):
        if len(pics | {R[k][0]}) <= n: pick.append(k); pics.add(R[k][0])
    return [cmd('material', {'name': k, 'texture': {'kind': 'image', 'path': file(R[k][0]).as_posix(), 'size': [round(R[k][1] * 1000), round(R[k][2] * 1000)]}}) for k in pick]


def planes(f, A):
    """Direction and slope of every face in degrees. Faces of one plane get exactly one value, so that the picture runs on over all its triangles: the largest face decides for those that differ by less than 0.6 degrees, thin triangles (inexact normals) for more."""
    az = np.degrees(np.arctan2(f[:, 1], f[:, 0])) % 360; sl = np.degrees(np.arccos(np.clip(f[:, 2], -1, 1))); L = np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1); e = np.max([np.linalg.norm(A[:, i] - A[:, i - 1], axis=1) for i in range(3)], axis=0); tol = .6 + np.minimum(8, np.degrees(.0015 / np.maximum(L / np.maximum(e, 1e-9), 1e-6)))
    a, s = az.copy(), sl.copy(); left = np.ones(len(f), bool)
    for i in np.argsort(-L):
        if not left[i]: continue
        j = np.nonzero(left)[0]; d = np.abs((az[j] - az[i] + 180) % 360 - 180) * math.sin(math.radians(sl[i])); m = j[(d < tol[j]) & (np.abs(sl[j] - sl[i]) < tol[j])]; m = np.append(m, i); a[m], s[m] = az[i], sl[i]; left[m] = False
    return np.round(a * 2) / 2 % 360, np.round(s)


def pair(u, z, I):
    """Picture coordinates of a relief that fills its picture once; two equal pieces left and right of an empty middle (a pair of consoles or festoons) show it once each."""
    m = (u.min() + u.max()) / 2; q = u[I]; r = q.min(1) > m; l = q.max(1) < m; U = np.zeros((len(u), 2)); parts = [np.ones(len(u), bool)]
    if (r | l).all() and r.any() and l.any() and q[r].min() - q[l].max() > .08: parts = [u > m, u < m]
    for p in parts: U[p] = np.stack([(u[p] - u[p].min()) / np.ptp(u[p]), 1 - (z[p] - z[p].min()) / np.ptp(z[p])], 1)
    return U


def apart(X, I):
    """Picture coordinates for option `each`: one whole picture on every connected piece, along its own mean direction."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    _, k = np.unique(np.round(X, 4), axis=0, return_inverse=True); F = k.ravel()[I]; n = F.max() + 1; _, c = connected_components(coo_matrix((np.ones(2 * len(F)), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), (n, n)), directed=False); c = c[k.ravel()]; q = c[I[:, 0]]; U = np.zeros((len(X), 2))
    for j in np.unique(q): A, B, D = (X[I[q == j][:, i]] for i in range(3)); f = np.cross(B - A, D - A).sum(0); a = math.atan2(f[1], f[0]); m = c == j; u = X[m, 1] * math.cos(a) - X[m, 0] * math.sin(a); z = X[m, 2]; U[m] = np.stack([(u - u.min()) / max(np.ptp(u), 1e-6), 1 - (z - z.min()) / max(np.ptp(z), 1e-6)], 1)
    return U


def rounded(P, I, crease, group=None):
    """Normals per corner: mean of the faces round the point that meet at less than `crease` degrees (and belong to the same group). Returns new P, normals, faces, old corner of each new one."""
    A = P[I].astype(float); f = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]); L = np.linalg.norm(f, axis=1); n = f / np.maximum(L, 1e-12)[:, None]; _, w = np.unique(np.round(P, 4), axis=0, return_inverse=True); w = w.ravel()[I].ravel(); o = np.argsort(w, kind='stable'); F = o // 3; cut = np.r_[0, np.nonzero(np.diff(w[o]))[0] + 1, len(o)]; N = np.zeros((len(o), 3)); c = math.cos(math.radians(crease)); g = np.zeros(len(I), int) if group is None else group
    for a, b in zip(cut, cut[1:]): k = F[a:b]; m = (n[k] @ n[k].T > c) & (g[k][:, None] == g[k][None]); m[np.arange(b - a), np.arange(b - a)] = True; N[o[a:b]] = m @ f[k]
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]; old = I.ravel(); q = np.c_[old, np.round(N * 512).astype(int)]; _, i, inv = np.unique(q, axis=0, return_index=True, return_inverse=True); return P[old[i]], N[i].astype('f4'), inv.reshape(-1, 3).astype('<u4'), old[i]


def shaft(P, M, I, w, h):
    """Option `round`: picture wound round upright shafts, one axis per connected body. Returns new P, normals, faces, uv."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    _, k = np.unique(np.round(P, 4), axis=0, return_inverse=True); k = k.ravel(); F = k[I]; n = k.max() + 1; _, c = connected_components(coo_matrix((np.ones(2 * len(F)), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), (n, n)), directed=False)
    X = np.c_[P[:, 0], -P[:, 2], P[:, 1]].astype(float)[I]; q = c[F[:, 0]]; m = q.max() + 1; lo, hi = np.full((m, 3), 1e9), np.full((m, 3), -1e9)
    for j in range(3): np.minimum.at(lo, q, X[:, j]); np.maximum.at(hi, q, X[:, j])
    d = X[..., :2] - ((lo + hi) / 2)[q][:, None, :2]; mid = d.mean(1); r = ((hi - lo)[q][:, :2].max(1) / 2); t = np.arctan2(mid[:, 1], mid[:, 0])[:, None]; a = t + (np.arctan2(d[..., 1], d[..., 0]) - t + np.pi) % (2 * np.pi) - np.pi; k_ = np.maximum(1, np.round(2 * np.pi * r / w))[:, None]
    U = np.stack([a / (2 * np.pi) * k_ + (lo[q][:, :1] * 1.7) % 1, -X[..., 2] / h], -1).reshape(-1, 2); return P[I].reshape(-1, 3), M[I].reshape(-1, 3), np.arange(I.size, dtype='<u4').reshape(-1, 3), U


def laid(P, M, I, w, h, L):
    """Option `lay`: every triangle takes the rectangle nearest to its middle; a sixth value is the place in the picture (metres from its left edge) where the rectangle starts. Returns new P, normals, faces, uv."""
    X = np.c_[P[:, 0], -P[:, 2]].astype(float)[I]; c = X.mean(1); R = np.array([(*q, 0)[:6] for q in L], float); d = np.maximum(np.maximum(R[:, 0] - c[:, None, 0], c[:, None, 0] - R[:, 2]), np.maximum(R[:, 1] - c[:, None, 1], c[:, None, 1] - R[:, 3])); r = R[d.argmin(1)]; a = (r[:, 4] // 90).astype(int) % 4; f = r[:, 4] >= 360
    o = np.stack([np.where((a == 1) | ((a == 2) & ~f) | ((a == 0) & f), r[:, 2], r[:, 0]), np.where(a >= 2, r[:, 3], r[:, 1])], 1); e = np.array([(1, 0), (0, 1), (-1, 0), (0, -1)], float); D = X - o[:, None]; U = np.stack([((D * e[a][:, None]).sum(2) * np.where(f, -1, 1)[:, None] + r[:, 5:]) / w, 1 - (D * e[(a + 1) % 4][:, None]).sum(2) / h], -1).reshape(-1, 2)
    return P[I].reshape(-1, 3), M[I].reshape(-1, 3), np.arange(I.size, dtype='<u4').reshape(-1, 3), U


def banded(P, M, I, w, h, L):
    """Option `band`: u runs along the nearest line a-b, v to its left; the picture is stretched so that whole repeats fill the line. Returns new P, normals, faces, uv."""
    X = np.c_[P[:, 0], -P[:, 2]].astype(float)[I]; c = X.mean(1); R = np.array(L, float); e = R[:, 2:] - R[:, :2]; l = np.hypot(*e.T); e = e / l[:, None]; q = c[:, None] - R[None, :, :2]; s = (q * e).sum(2); n = q[..., 1] * e[:, 0] - q[..., 0] * e[:, 1]; k = np.maximum(np.maximum(-s, s - l), np.maximum(-n, n - h)).argmin(1); D = X - R[k][:, None, :2]; E = e[k][:, None]; U = np.stack([(D * E).sum(2) * (np.maximum(1, np.round(l / w)) / l)[k][:, None], 1 - (D[..., 1] * E[..., 0] - D[..., 0] * E[..., 1]) / h], -1).reshape(-1, 2)
    return P[I].reshape(-1, 3), M[I].reshape(-1, 3), np.arange(I.size, dtype='<u4').reshape(-1, 3), U


def ribbons(P, M, I, asp):
    """Option `strip`: flat ribbons of quads (strings, archivolts, frames, also closed): the picture runs along every connected ribbon in whole repeats, one repeat = asp x width of the ribbon, its upper edge on the higher (on a ceiling: left of the way up) side. Returns new P, normals, faces, uv."""
    X = np.c_[P[:, 0], -P[:, 2], P[:, 1]].astype(float); _, k = np.unique(np.round(X, 4), axis=0, return_inverse=True); F = k.ravel()[I]; Q = np.zeros((k.max() + 1, 3)); Q[k.ravel()] = X; edge = {}; U = np.zeros((len(I), 3, 2)); done = np.zeros(len(I), bool)
    for i, f in enumerate(F.tolist()):
        for e in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])): edge.setdefault(frozenset(e), []).append(i)
    near = [[] for _ in F]
    for e, l in edge.items():
        if len(l) == 2: near[l[0]].append((l[1], e)); near[l[1]].append((l[0], e))
    order = sorted(range(len(F)), key=lambda i: len(near[i])); size = lambda e: float(np.linalg.norm(np.subtract(*Q[list(e)])))
    for s in order:
        if done[s]: continue
        T, E, i = [s], [], s; done[s] = True
        while True:
            n = [(j, e) for j, e in near[i] if not done[j]]
            if not n: break
            i, e = n[0]; T.append(i); E.append(e); done[i] = True
        loop = [e for j, e in near[T[-1]] if j == T[0] and len(T) > 3]
        if loop and sum(map(size, E[::2])) < sum(map(size, E[1::2] + loop)): T = T[1:] + T[:1]; E = E[1:] + loop + E[:1]; loop = [E.pop()]                      # a quad = two triangles on one diagonal
        n = len(T) // 2; quad = [set(F[T[2 * q]].tolist()) | set(F[T[2 * q + 1]].tolist()) for q in range(n)]; D = [set(E[2 * q]) for q in range(n)]; R = [None] * (n + 1)
        for q in range(1, n): R[q] = set(E[2 * q - 1])
        if n == 1: a, b = D[0]; c, d = quad[0] - D[0]; R[0] = {a, c} if size((a, c)) < size((a, d)) else {a, d}
        else: R[0] = set(loop[0]) if loop else quad[0] - R[1]
        R[n] = set(loop[0]) if loop else quad[-1] - R[n - 1]; L = [next(iter(R[0]))]
        for q in range(n): d = D[q]; p = L[-1]; o = next(iter(d & R[q + 1] - R[q]), None); l = next(iter(R[q + 1] - {o})) if p in d else o; L.append(l)
        H = [next(iter(r - {l})) for r, l in zip(R, L)]; A, B = Q[L], Q[H]; m = (A + B) / 2; t = np.gradient(m, axis=0) if not loop else np.roll(m[:-1], -1, 0)[[*range(n), 0]] - m; w = np.linalg.norm(A - B, axis=1).mean(); S = np.r_[0, np.cumsum(np.linalg.norm(np.diff(m, axis=0), axis=1))]
        f = X[I[T]]; N = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0]).sum(0) if not loop else np.cross(*(f[0, 1:] - f[0, 0])); g = (0, 1) if loop else slice(None); up = 1 if (np.cross(t[g if isinstance(g, slice) else [0]], (A - B)[g if isinstance(g, slice) else [0]]).sum(0) @ N) > 0 else -1
        turn = ((A - B)[:, 2].sum() * up < -1e-6) if abs(N[2]) < .5 * np.linalg.norm(N) else (m[-1, 2] - m[0, 2] < -1e-6); c = max(1, round(S[-1] / (w * asp))); v = 0 if (up > 0) != turn else 1
        for q in range(n):
            for i in T[2 * q:2 * q + 2]:
                for z, p in enumerate(F[i].tolist()): e = q if p in R[q] else q + 1; u = S[e] / S[-1] * c; U[i, z] = (c - u if turn else u, v if p == L[e] else 1 - v)
    return P[I].reshape(-1, 3), M[I].reshape(-1, 3), np.arange(I.size, dtype='<u4').reshape(-1, 3), U.reshape(-1, 2)


# polish by material name: (roughness, metal); everything else is matt
SHEEN = ((r'weathered|street|garden|paving|step|context', (.85, 0)), (r'glass|mirror', (.12, 0)), (r'gild|gold leaf', (.42, .40)), (r'bronze|brass', (.45, .5)), (r'marble', (.32, 0)), (r'mosaic|terrazzo', (.28, 0)), (r'parquet|oak boards', (.34, 0)), (r'tiles white|wall tiles|lacquer', (.42, 0)),
         (r'parquet|walnut|panelling|varnish|furniture', (.5, 0)))


def texturise(path, colours=None, out=None):
    """colours = {material: '#rrggbb'} of the project, default the kit's. Returns the faces per material."""
    b0 = open(path, 'rb').read(); n = struct.unpack('<I', b0[12:16])[0]; g = json.loads(b0[20:20 + n]); b = b0[28 + n:]; C = {k: v.lower() for k, v in (colours or {k: c for k, (c, _) in MATERIALS.items()}).items()}; R = table(); hit = {}
    for k, t in R.items():
        if k not in C or not file(t[0]): continue
        twin = [q for q, c in C.items() if q != k and c == C[k]]
        if twin: print('  no picture for', k, ': same colour as', twin); continue
        for i, m in enumerate(g.get('materials', [])):
            nm = (m.get('name') or '').lower()
            if nm == C[k] or nm == k.lower() or (nm[:7] == C[k] and 'clear' in nm): hit[i] = (k, *t)
    by = {c: k for k, c in C.items()}
    for i, m in enumerate(g.get('materials', [])): n_ = hit[i][0] if i in hit else by.get((m.get('name') or '').lower()[:7], m.get('name') or ''); r, me = next((v for p, v in SHEEN if re.search(p, n_, re.I)), (.85, 0)); m.setdefault('pbrMetallicRoughness', {}).update(roughnessFactor=r, metallicFactor=me)
    DT = {5126: '<f4', 5125: '<u4', 5123: '<u2', 5121: 'u1'}; N = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}; count = {}; acc, at, rows = [], [0] * 4, [[], [], [], []]
    def get(i): a = g['accessors'][i]; v = g['bufferViews'][a['bufferView']]; w = N[a['type']]; return np.frombuffer(b, np.dtype(DT[a['componentType']]), a['count'] * w, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, w)
    def put(a, v, lim=False):
        acc.append({'bufferView': v, 'byteOffset': at[v], 'componentType': 5126 if a.dtype.kind == 'f' else 5125, 'count': len(a), 'type': {1: 'SCALAR', 2: 'VEC2', 3: 'VEC3'}[a.shape[1]], **({'min': [float(x) for x in a.min(0)], 'max': [float(x) for x in a.max(0)]} if lim else {})})
        d = a.tobytes(); rows[v].append(d); at[v] += len(d); return len(acc) - 1
    assert not any(k in n for n in g['nodes'] for k in ('matrix', 'translation', 'rotation', 'scale'))
    for me in g['meshes']:
        opt = lambda q: (hit.get(q.get('material')) or (0,) * 4 + ({},))[4]; crown = [q for q in me['primitives'] if opt(q).get('leaves')]                                   # leaves are lit like the round crown they form, not like single plates
        if crown: Z = np.concatenate([get(q['attributes']['POSITION']) for q in crown]); mid = (Z.min(0) + Z.max(0)) / 2 - [0, .15 * np.ptp(Z[:, 1]), 0]
        for q in me['primitives']:
            P, M, I = get(q['attributes']['POSITION']), get(q['attributes']['NORMAL']), get(q['indices']).astype('<u4').reshape(-1, 3); t = hit.get(q.get('material')); U = None; o = opt(q)
            if o.get('smooth'): P, M, I, _ = rounded(P, I, o['smooth'])
            if o.get('cells'):                                                  # leaf cards: every 2 triangles are a quad (0 1 2, 0 2 3); successive quads show the cells of the picture, row by row from the lower left
                nx, ny = o['cells']; V = I.reshape(-1, 6)[:, [0, 1, 2, 5]]; n_ = len(V); P, M = P[V].reshape(-1, 3), M[V].reshape(-1, 3); k = np.arange(n_) % (nx * ny); c_, r_ = k % nx, k // nx
                U = np.stack([np.stack([(c_ + i) / nx, 1 - (r_ + j) / ny], 1) for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))], 1).reshape(-1, 2); I = (np.arange(n_)[:, None, None] * 4 + np.array([[0, 1, 2], [0, 2, 3]])).reshape(-1, 3).astype('<u4'); count[t[0]] = count.get(t[0], 0) + len(I)
            elif o.get('fit'):
                X = np.c_[P[:, 0], -P[:, 2], P[:, 1]].astype(float); A, B, D = (X[I[:, k]] for k in range(3)); n_ = np.cross(B - A, D - A); f = n_.sum(0); f = n_[np.argmax(np.hypot(n_[:, 0], n_[:, 1]))] if np.linalg.norm(f) < .05 * np.abs(n_).sum() else f; a = math.atan2(f[1], f[0]); u = X[:, 1] * math.cos(a) - X[:, 0] * math.sin(a); z = X[:, 2]; U = apart(X, I) if o.get('each') else pair(u, z, I); count[t[0]] = count.get(t[0], 0) + len(I)
            elif o.get('lay'): P, M, I, U = laid(P, M, I, t[2], t[3], o['lay']); count[t[0]] = count.get(t[0], 0) + len(I)
            elif o.get('band'): P, M, I, U = banded(P, M, I, t[2], t[3], o['band']); count[t[0]] = count.get(t[0], 0) + len(I)
            elif o.get('strip'): P, M, I, U = ribbons(P, M, I, t[2]); count[t[0]] = count.get(t[0], 0) + len(I)
            elif o.get('round'): P, M, I, U = shaft(P, M, I, t[2], t[3]); count[t[0]] = count.get(t[0], 0) + len(I)
            elif t and 'TEXCOORD_0' not in q['attributes']:
                w_, h_ = t[2], t[3]; X = np.c_[P[:, 0], -P[:, 2], P[:, 1]].astype(float); A, B, D = (X[I[:, k]] for k in range(3)); f = np.cross(B - A, D - A); f /= np.maximum(np.linalg.norm(f, axis=1), 1e-12)[:, None]
                up = np.abs(f[:, 2]) < .02; w = np.degrees(np.arctan2(f[:, 1], f[:, 0])) % 360; f[np.where(up, (w >= 179.75) & (w < 359.75), f[:, 2] < 0)] *= -1; az, sl = planes(f, X[I])      # upright walls: one sense for the whole wall, whatever the last digit of the normal
                key = np.round(az * 2).astype(np.int64) * 100 + sl.astype(np.int64); u, inv = np.unique(I.astype(np.int64) * 100000 + key[:, None], return_inverse=True); v, k = u // 100000, u % 100000; P, M, X = P[v], M[v], X[v]; a = np.radians((k // 100) / 2); s = np.radians(k % 100); l = (k % 100) == 0
                e1 = np.c_[-np.sin(a), np.cos(a), 0 * a]; e2 = np.c_[-np.cos(a) * np.cos(s), -np.sin(a) * np.cos(s), np.sin(s)]; w = math.radians(o.get('turn', 0)); e1[l], e2[l] = (math.cos(w), math.sin(w), 0), (-math.sin(w), math.cos(w), 0); X = X - [*(o.get('once') or o.get('phase') or (0, 0)), 0]; X = np.where(((k % 100) >= 62)[:, None], X - [0, 0, o.get('foot', 0)], X)
                V = np.where((k % 100) >= 62, X[:, 2] / np.maximum(np.sin(s), .5), (X * e2).sum(1)); U = np.c_[(X * e1).sum(1) / w_, -V / h_]
                if o.get('once'): U[:, 1] += 1                                    # lower left corner of the picture at `once`; glTF counts v from above
                else: U -= np.floor(U.min(0))
                I = inv.reshape(-1, 3).astype('<u4'); count[t[0]] = count.get(t[0], 0) + len(I)
            if o.get('leaves'): M = P - mid; M = M / np.maximum(np.linalg.norm(M, axis=1), 1e-6)[:, None]; A, B, D = (P[I[:, k]].astype(float) for k in range(3)); h = (np.cross(B - A, D - A) * M[I].mean(1)).sum(1) < 0; I = I.copy(); I[h] = I[h][:, [0, 2, 1]]      # cards face outwards: a viewer turns the light on the back of a face
            elif o.get('low'): M = P - P.mean(0); M = M / np.maximum(np.linalg.norm(M, axis=1), 1e-6)[:, None] * .5 + [0, 1, 0]; M = M / np.linalg.norm(M, axis=1)[:, None]
            q['attributes'] = {'POSITION': put(P.astype('<f4'), 0, True), 'NORMAL': put(M.astype('<f4'), 1), **({'TEXCOORD_0': put(U.astype('<f4'), 2)} if U is not None else {})}; q['indices'] = put(I.reshape(-1, 1), 3)
    buf = bytearray(); g['accessors'], g['bufferViews'] = acc, []
    for i, r in enumerate(rows): g['bufferViews'].append({'buffer': 0, 'byteOffset': len(buf), 'byteLength': max(at[i], 4), 'target': 34963 if i == 3 else 34962, **({'byteStride': (12, 12, 8)[i]} if i < 3 else {})}); buf += b''.join(r) or b'\0' * 4
    pics = {}; g['images'], g['textures'], g['samplers'] = [], [], [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 10497, 'wrapT': 10497}, {'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}]
    for i, t in hit.items():
        f, o = file(t[1]), t[4]; key = t[1], bool(o.get('once'))
        if key not in pics:
            d = f.read_bytes(); pics[key] = len(g['textures']); g['bufferViews'].append({'buffer': 0, 'byteOffset': len(buf), 'byteLength': len(d)}); buf += d + b'\0' * (-len(d) % 4); g['images'].append({'bufferView': len(g['bufferViews']) - 1, 'mimeType': 'image/png' if f.suffix == '.png' else 'image/jpeg'}); g['textures'].append({'source': len(g['images']) - 1, 'sampler': int(key[1])})
        m, F = g['materials'][i], [1.0, 1.0, 1.0]; m['name'] = t[0]
        if o.get('tint') or o.get('leaves'):
            a = np.asarray(Image.open(f).convert('RGBA')).reshape(-1, 4); F = np.minimum(1, lin(hexa(C[t[0]])) / lin(a[a[:, 3] > 128, :3]).mean(0)).round(4).tolist()
        if o.get('clear'): m.update(alphaMode='BLEND', doubleSided=True)
        elif f.suffix == '.png': m.update(alphaMode='MASK', alphaCutoff=.35, doubleSided=True)
        m['pbrMetallicRoughness'].update(baseColorTexture={'index': pics[key]}, baseColorFactor=[*F, 1.0])
    for k in ('images', 'textures'):
        if not g[k]: del g[k]
    g['buffers'] = [{'byteLength': len(buf)}]; j = json.dumps(g, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4)
    with open(out or path, 'wb') as h: h.write(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + len(buf)) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(buf), b'BIN\0')); h.write(buf)
    return count


if __name__ == '__main__':
    if sys.argv[1:2] == ['glb']:                                                # colours: the kit's and those the package defines beside its GLB
        C = {k: c for k, (c, _) in MATERIALS.items()}; q = Path(sys.argv[2]).with_suffix('.txt')
        for l in q.read_text(encoding='utf-8').splitlines() if q.exists() else []:
            if l.startswith('material '): m = json.loads(l[9:]); C[m['name']] = m.get('color') or C.get(m['name'], '#000001')
        print('faces with a picture', texturise(sys.argv[2], C, sys.argv[3]))
    else: draw(sys.argv[1:] or None)
