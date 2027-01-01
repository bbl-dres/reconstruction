"""Dollhouse hides outer walls and ceilings. What was fixed to them must go too, or it hangs in the air. Used by the build (settle) and by the test of the finished files (hanging).

A body is a dict: id, tri (n, 3, 3) in metres with y up, floors (list, its own storey first), role (interior | enclosure | overhead), category, text."""
import re
from collections import defaultdict, deque

import numpy as np

import envelope

TOUCH = .03                                                                 # m: closer than this counts as contact
NEAR = .40                                                                  # m: how far the wall may be that a part belongs to (reveals, linings between them)
CARRY = {'slab', 'landing', 'floor-finish', 'stair', 'foundation'}          # large level bodies of these carry all others
GROUND = {'slab', 'floor-finish', 'foundation'}                             # large ones are the ground of their storey at any height: wings of one storey may lie metres apart
LINES = {'wall-finish', 'ornament', 'wall-ornament', 'skirting'}            # long bodies along several walls: each connected piece counts for itself
FIXED = re.compile(r'mirror|sconce|wall[- ](lamp|light|clock|candle|shelf|bracket)|curtain|pelmet|valance|canopy|bell pull|tapestry|picture|painting', re.I)      # goes with the wall behind it, even if it touches the floor
WALLS = {'interior-wall', 'column', 'door', 'window', 'wall-finish', 'wall-ornament', 'skirting'}      # inner walls and what belongs to them: shown at any height
LOOSE = re.compile(r'\b(table|floor|standing|longcase|carpet|rug|runner|mat|console|chest|commode|sideboard|cabinet|desk|bed|sofa)\b|easel|on (a |the )?(table|chest|console|desk)', re.I)      # words of things that stand; what is named first counts (console under a mirror)
STANDS = {'furniture', 'chair', 'table', 'bench', 'desk', 'cabinet', 'shelving', 'sculpture', 'light-fixture', 'painting', 'curtain', 'plant', 'sign-or-clock', 'ceiling', 'ceiling-ornament', 'balustrade', 'floor-finish', 'slab', 'landing', 'stair'}      # no wall to hang something on


def pieces(tri):
    """Connected pieces of a body: number of the piece of every triangle."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    _, w = np.unique(np.round(tri.reshape(-1, 3) * 1000).astype('i8'), axis=0, return_inverse=True); T = w.reshape(-1, 3)
    c = connected_components(coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), shape=(T.max() + 1,) * 2), directed=False)[1]; k = np.unique(c[T[:, 0]], return_inverse=True)[1]; n = k.max() + 1
    if n == 1: return k
    N = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); N = N / np.maximum(np.linalg.norm(N, axis=1), 1e-15)[:, None]; order = np.argsort(k, kind='stable'); planes = defaultdict(list); join = []      # a level or upright face whose triangles share no corners is still one piece
    for i, own in enumerate(np.split(order, np.cumsum(np.bincount(k))[:-1])):
        if len(own) < 9 and (N[own] @ N[own[0]]).min() > .999: d = float(tri[own[0], 0] @ N[own[0]]); planes[tuple(np.round(N[own[0]], 2) + 0.) + (round(d, 2),)].append((i, tri[own].min((0, 1)) - .002, tri[own].max((0, 1)) + .002))
    for L in planes.values(): join += [(a[0], b[0]) for x, a in enumerate(L) for b in L[x + 1:] if (a[1] <= b[2]).all() and (b[1] <= a[2]).all()]
    if not join: return k
    a, b = np.array(join).T; return np.unique(connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False)[1][k], return_inverse=True)[1]


def point_triangle(p, t):
    """Distance of points p (n, 3) from triangles t (n, 3, 3), pair by pair."""
    a, b, c = t[:, 0], t[:, 1], t[:, 2]; n = np.cross(b - a, c - a); l = np.linalg.norm(n, axis=1); n = n / np.maximum(l, 1e-15)[:, None]; inside = l > 1e-12
    for u, v in ((a, b), (b, c), (c, a)): inside &= np.einsum('ij,ij->i', np.cross(v - u, p - u), n) >= 0
    d = np.min([point_segment(p, u, v) for u, v in ((a, b), (b, c), (c, a))], axis=0); return np.where(inside, np.minimum(d, abs(np.einsum('ij,ij->i', p - a, n))), d)


def point_segment(p, a, b):
    d = b - a; t = np.clip(np.einsum('ij,ij->i', p - a, d) / np.maximum(np.einsum('ij,ij->i', d, d), 1e-18), 0, 1); return np.linalg.norm(p - a - d * t[:, None], axis=1)


def segments(a, b, c, d):
    """Distance of the segments ab and cd, pair by pair."""
    u, v, w = b - a, d - c, a - c; A, B, C, D, E = (np.einsum('ij,ij->i', x, y) for x, y in ((u, u), (u, v), (v, v), (u, w), (v, w))); m = A * C - B * B; ok = m > 1e-14
    s = np.where(ok, (B * E - C * D) / np.where(ok, m, 1), 0); t = np.where(ok, (A * E - B * D) / np.where(ok, m, 1), 0); ok &= (s >= 0) & (s <= 1) & (t >= 0) & (t <= 1); x = np.linalg.norm(w + u * s[:, None] - v * t[:, None], axis=1)
    ends = np.min([point_segment(a, c, d), point_segment(b, c, d), point_segment(c, a, b), point_segment(d, a, b)], axis=0); return np.where(ok, np.minimum(x, ends), ends)


def pierces(a, b, t):
    """True where the segment ab goes through the triangle t."""
    e, f, d = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], b - a; h = np.cross(d, f); k = np.einsum('ij,ij->i', e, h); ok = abs(k) > 1e-15; k = np.where(ok, k, 1); s = a - t[:, 0]; u = np.einsum('ij,ij->i', s, h) / k; q = np.cross(s, e); v = np.einsum('ij,ij->i', d, q) / k; w = np.einsum('ij,ij->i', f, q) / k
    return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (w >= 0) & (w <= 1)


def distance(A, B, far, enough=0.):
    """Smallest distance of two bodies, exact; inf beyond far. Stops when it is at most enough."""
    if (np.maximum(A['lo'], B['lo']) - np.minimum(A['hi'], B['hi'])).max() > far: return np.inf
    a = A['tri'][((A['tlo'] <= B['hi'] + far) & (A['thi'] >= B['lo'] - far)).all(1)]; b = B['tri'][((B['tlo'] <= A['hi'] + far) & (B['thi'] >= A['lo'] - far)).all(1)]; best = np.inf
    if not len(a) or not len(b): return best
    al, ah, bl, bh = a.min(1), a.max(1), b.min(1), b.max(1); step = max(1, 2_000_000 // len(b))
    for i in range(0, len(a), step):
        gap = np.maximum(al[i:i + step, None] - bh[None], bl[None] - ah[i:i + step, None]).max(2); x, y = np.nonzero(gap <= min(far, best)); o = np.argsort(gap[x, y], kind='stable')
        for j in range(0, len(o), 20000):
            k = o[j:j + 20000]; p, q = a[i + x[k]], b[y[k]]
            if gap[x[k[0]], y[k[0]]] > best: break
            for m in range(3):
                n = (m + 1) % 3
                if pierces(p[:, m], p[:, n], q).any() or pierces(q[:, m], q[:, n], p).any(): return 0.
                best = min(best, point_triangle(p[:, m], q).min(), point_triangle(q[:, m], p).min(), *(segments(p[:, m], p[:, n], q[:, r], q[:, (r + 1) % 3]).min() for r in range(3)))
            if best <= enough: return best
    return best if best <= far else np.inf


def ready(bodies):
    for b in bodies: t = b['tri'] = np.asarray(b['tri'], 'f8'); b['tlo'], b['thi'] = t.min(1), t.max(1); b['lo'], b['hi'] = b['tlo'].min(0), b['thi'].max(0)
    return bodies


def level_area(b):
    """Level area that carries: what faces up; of a slab also its underside, because the export takes away a top that lies under a finish."""
    n = np.cross(b['tri'][:, 1] - b['tri'][:, 0], b['tri'][:, 2] - b['tri'][:, 0]); up = n[:, 1] / np.maximum(np.linalg.norm(n, axis=1), 1e-15); return float(max(n[up > .9, 1].sum(), -n[up < -.9, 1].sum() if b['category'] in GROUND else 0) / 2)


def plan(b):
    """Outline of the level faces of a slab, seen from above."""
    import shapely
    from shapely.ops import unary_union
    t = b['tri'][:, :, [0, 2]]; u, v = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; n = np.cross(b['tri'][:, 1] - b['tri'][:, 0], b['tri'][:, 2] - b['tri'][:, 0]); k = (abs(n[:, 1]) > .9 * np.maximum(np.linalg.norm(n, axis=1), 1e-15)) & (abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) > 1e-9); return unary_union(shapely.make_valid(shapely.polygons(t[k])))


def covers(L, floor, rooms=()):
    """Large slabs that lie over another floor of their storey (more than 2 m above it, over more than half of their area): the lid of a corridor or cellar, no ground. A gallery, mezzanine or stage is a floor, because a room of one of its storeys stands on it; a raked floor has its room between its lowest and its highest step. rooms = zones."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    G = [i for i in np.nonzero(floor)[0] if L[i]['category'] in GROUND]; out = set()
    for i in G:
        a = L[i]; low = [L[j] for j in G if L[j]['category'] != 'foundation' and L[j]['hi'][1] < a['hi'][1] - 2 and (np.minimum(a['hi'], L[j]['hi']) - np.maximum(a['lo'], L[j]['lo']))[[0, 2]].min() > 0]
        if not low or (p := plan(a)).area <= 0 or p.intersection(unary_union([plan(b) for b in low])).area <= .5 * p.area: continue
        if not any(z['inside'] and z['rings'] and z['level'] in a['floors'] and a['lo'][1] < z['floor'] < a['hi'][1] + .35 and Polygon([(x, -y) for x, y in z['rings'][0]]).buffer(0).intersection(p).area > .5 for z in rooms): out.add(i)
    return out


def neighbours(b, lo, hi, far): return np.nonzero(((lo <= b['hi'] + far) & (hi >= b['lo'] - far)).all(1))[0]


def hanging(bodies, zones=()):
    """Kept bodies that have no way to a kept floor of their own storey through contact with other kept bodies of that storey. zones = rooms as in zones.json."""
    keep = [b for b in bodies if b['role'] == 'interior' and b['floors']]; out = []; by = defaultdict(list)
    for b in keep: [by[f].append(b) for f in b['floors']]
    for f, L in by.items():
        lo, hi = np.array([b['lo'] for b in L]), np.array([b['hi'] for b in L]); floor = np.array([b['category'] in CARRY and level_area(b) > 2 for b in L]); foot = hi[floor, 1].min() if floor.any() else 0; lid = covers(L, floor, zones); held = floor & (np.array([b['category'] in GROUND and i not in lid for i, b in enumerate(L)]) | (hi[:, 1] < foot + 2)); todo = deque(np.nonzero(held)[0])
        while todo:
            i = todo.popleft(); b = L[i]
            for j in neighbours(b, lo, hi, TOUCH):
                if not held[j] and distance(L[j], b, TOUCH, TOUCH) <= TOUCH: held[j] = True; todo.append(j)
        out += [b for b, h in zip(L, held) if not h and b['floors'][0] == f]
    return out


def floors_shown(bodies, zones):
    """Level -> share of the area of its rooms with a floor that Dollhouse shows. zones = zones.json of the export: level, rings (x, y of the model), inside (not in the open air, not in a small building)."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    flat = defaultdict(list); rooms = defaultdict(list)
    for b in bodies:
        if b['role'] != 'interior' or b['category'] not in CARRY: continue
        t = b['tri'][:, :, [0, 2]] * (1, -1); n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        for f in b['floors']: flat[f].append(t[n > 1e-6])
    for z in zones:
        if z['rings'] and z['inside']: rooms[z['level']].append(Polygon(z['rings'][0], z['rings'][1:]).buffer(0))
    out = {}
    for f, R in rooms.items():
        R = unary_union(R); T = np.concatenate(flat[f]) if flat[f] else np.zeros((0, 3, 2))
        if R.area > 1: out[f] = unary_union(shapely.polygons(T)).buffer(.03).intersection(R).area / R.area if len(T) else 0.
    return out


def backs(b, host):
    """Share of a flat or upright body that lies close to a wall: tells the wall behind a picture from the wall at its side."""
    P = np.concatenate([b['tri'].mean(1), b['tri'].reshape(-1, 3)]); P = P[np.linspace(0, len(P) - 1, min(len(P), 240)).astype(int)]; t = host['tri'][((host['tlo'] <= b['hi'] + .15) & (host['thi'] >= b['lo'] - .15)).all(1)]
    if not len(t): return 0.
    if len(t) > 3000: t = t[np.linspace(0, len(t) - 1, 3000).astype(int)]
    d = point_triangle(np.repeat(P, len(t), 0), np.tile(t, (len(P), 1, 1))).reshape(len(P), -1).min(1); return float((d < .10).mean())


def fixed(b):
    if b['category'] in CARRY: return False                                 # the floor of a picture gallery is no picture
    x, y = FIXED.search(b['text']), LOOSE.search(b['text']); return not (y and y.start() < x.start()) if x else b['category'] == 'painting' and not y


def settle(bodies, zones=(), rooms=()):
    """Changes the role of kept bodies that would hang in the air. First come the outer walls themselves: envelope.py looks at both sides of every upright part (rooms: see there). Returns ([(body, new role, why)], bodies that still hang)."""
    ready(bodies); before = {id(b): b['role'] for b in bodies}; told = envelope.sides(bodies, rooms) if rooms else []; lo, hi = np.array([b['lo'] for b in bodies]), np.array([b['hi'] for b in bodies]); moved = told
    def turn(b, role, why): moved.append((b, role, why)); b['role'] = role
    for b in bodies:                                                        # 1. fixed to a wall
        if b['role'] != 'interior' or not fixed(b): continue
        H = [h for i in neighbours(b, lo, hi, .15) if (h := bodies[i]) is not b and h['category'] not in STANDS and not FIXED.search(h['text']) and h['role'] != 'overhead']; S = sorted(((backs(b, h), h['role'] == 'enclosure', k) for k, h in enumerate(H)), reverse=True)
        if S and S[0][0] > .05 and S[0][1]: turn(b, 'enclosure', 'fixed to ' + H[S[0][2]]['id'])
    for _ in range(4):                                                      # 2. without a way to a floor: goes with what it hangs on
        L = hanging(bodies, zones); n = len(moved)
        for b in L:
            near = min(((distance(b, h, NEAR, 0), h['role'] == 'overhead', k) for k in neighbours(b, lo, hi, NEAR) if (h := bodies[k])['role'] != 'interior'), default=(np.inf, 0, 0))
            if near[0] <= NEAR: turn(b, bodies[near[2]]['role'], 'hangs on ' + bodies[near[2]]['id'])
        if len(moved) == n: break
    for b in L:                                                             # 3. nothing shown carries a part that envelope.py wanted to show: it stays hidden after all
        if (was := before.get(id(b), 'interior')) != 'interior': turn(b, was, 'nothing shown carries it')
    return moved, [b for b in L if b['role'] == 'interior']


def from_glb(path):
    """The bodies of a finished building file that is not compressed; long bodies along several walls in pieces."""
    import json
    import struct
    b = open(path, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20 + n]); B = b[28 + n:]; out = []; made = {}; whole = defaultdict(list)
    def read(i):
        a = J['accessors'][i]; v = J['bufferViews'][a['bufferView']]; w = {'SCALAR': 1, 'VEC3': 3}[a['type']]; t = np.dtype({5126: '<f4', 5125: '<u4', 5123: '<u2', 5121: 'u1'}[a['componentType']]); o = v.get('byteOffset', 0) + a.get('byteOffset', 0); s = v.get('byteStride') or w * t.itemsize
        return np.ndarray((a['count'], w), t, B, o, (s, t.itemsize))
    def mesh(i):
        if i not in made: made[i] = np.concatenate([read(p['attributes']['POSITION']).astype('f8')[read(p['indices'])[:, 0].reshape(-1, 3)] for p in J['meshes'][i]['primitives']])
        return made[i]
    for q in J['nodes']:
        x = q.get('extras') or {}
        if 'mesh' not in q or x.get('viewer_model_scope') != 'building' or x.get('viewer_role') == 'collision': continue
        T = mesh(q['mesh'])
        if 'matrix' in q: m = np.array(q['matrix']).reshape(4, 4).T; T = T @ m[:3, :3].T + m[:3, 3]
        own = dict(id=x.get('viewer_element_id') or x['viewer_id'], role=x['viewer_cutaway_role'], category=x['viewer_category'], floors=x['viewer_floor_ids'], inside=x.get('viewer_environment') == 'interior', text='%s %s' % (x.get('viewer_source_name'), x.get('viewer_type_name')))
        if x['viewer_category'] in LINES and x['viewer_cutaway_role'] == 'interior': k = pieces(T); out += [dict(own, tri=T[k == i]) for i in range(k.max() + 1)]
        else: whole[own['id'], own['role']].append(dict(own, tri=T))
    return ready(out + [dict(v[0], tri=np.concatenate([b['tri'] for b in v])) for v in whole.values()])      # an element is one body
