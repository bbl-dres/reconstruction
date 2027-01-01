"""Walk test: is there a floor under every room, and can the visitor of the viewer reach it?

python walk_check.py <building folder or stage> [--rooms zones.json] [--start NAME or x,y,z] [--private] [--json out.json]

The folder holds building.json and models/ (catalog, building, surroundings, bim.json), as in reconstructions/<id>/public.
What is solid comes from the code of the viewer (walk_world.mjs), so doors, furniture and terrain count as they do for visitors.
Room outlines are read from bim.json; --rooms adds outlines from the zones.json of the export, for models made before bim.json had
rooms. Without either, the outlines are taken from the floors that name a room.
Results speak of rooms that are not open to visitors only by storey and place; --private also gives their ids. Keep that file in work/.
  floors  points without a solid upward face under a room or in a doorway, places where a visitor falls, holes in the ground of the model
  reach   rooms the visitor cannot walk to from the entrance, and what is in the way
  gaps    parts of a storey between the rooms and walls that are no room (more than 1.5 m²)
The JSON file has a "look" for every fall: put it after index.html? of the building to stand in front of the place.
Exit code: 0 nothing found, 1 findings. Lengths in metres, coordinates of the model (z up).
"""
import argparse, collections, concurrent.futures, contextlib, json, math, os, pathlib, re, subprocess, sys, tempfile, time

import numpy as np
import shapely
from scipy import ndimage
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

HERE = pathlib.Path(__file__).resolve().parent
STEP, SLOPE = .32, .6                    # highest step and flattest normal the visitor stands on (viewer/js/walking.js)
G, FINE, DZ = .1, .05, .05               # grid of standing points, grid and height of the obstacles around them
SAMPLE = 2                               # the floor test looks at every second standing point: 0.20 m
NEAR, FALL, EDGE = .35, .6, 1.           # a floor may lie this far from the height of its room; deeper than FALL is a fall, outside only deeper than EDGE
MARGIN, TILE = 8., 20.
RISE = .2                                # on a stair the head needs this much more: such places are tried with the real visitor
SLIM = .13, 1.4                          # where not even a body of this radius and height passes there is a wall, not a narrow passage
FIXED, DOOR, FURNITURE, LIMIT, TIGHT, HIGH = 1, 2, 4, 8, 16, 32
WORDS = {DOOR: 'door that is solid (role door)', FURNITURE: 'furniture', LIMIT: 'invisible limit', TIGHT: 'passage too narrow or too low', HIGH: 'step too high'}
KIND = {'door': DOOR, 'furniture': FURNITURE, 'collision': LIMIT}


# ---------------------------------------------------------------- the model
class World:
    """Solid triangles, rooms and standing points of one building."""

    def __init__(self, folder, rooms=None, start=None):
        self.folder = pathlib.Path(folder); self.temp = tempfile.TemporaryDirectory(prefix='walk-'); out = pathlib.Path(self.temp.name)
        self.node = subprocess.Popen(['node', str(HERE / 'walk_world.mjs'), str(self.folder), str(out)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        if not json.loads(self.node.stdout.readline() or '{}').get('ready'): raise SystemExit('The viewer code could not read this model, see above.')
        info = json.loads((out / 'world.json').read_text(encoding='utf-8')); self.model, self.radius, self.height, self.meshes = info['model'], info['radius'], info['height'], info['meshes']
        T = np.fromfile(out / 'triangles.f32', 'f4').reshape(-1, 3, 3); self.mesh = np.repeat(np.arange(len(self.meshes)), [m['count'] for m in self.meshes])
        N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]).astype('f8'); size = np.linalg.norm(N, axis=1); keep = size > 1e-10
        self.T, self.mesh, self.nz = T[keep], self.mesh[keep], (N[:, 2] / np.maximum(size, 1e-12))[keep]
        self.solid = np.array([m['solid'] for m in self.meshes])[self.mesh]; self.kind = np.array([KIND.get(m['role'], FIXED) for m in self.meshes])[self.mesh]; self.stairs = np.array([m['role'] == 'stair' or m['category'] in ('stair', 'landing', 'ramp') for m in self.meshes])
        self.bim = json.loads((self.folder / 'models' / info['bim']).read_text(encoding='utf-8')); self.config = json.loads((self.folder / 'building.json').read_text(encoding='utf-8'))
        self.storeys = {s['id']: s.get('elevation') for s in self.bim['storeys']}; self.base = self._base(); self.rooms = self._rooms(rooms); self.start = self._start(start); self._stand()

    def walk(self, start, way):
        """Send the real visitor of the viewer along a way."""
        self.node.stdin.write(json.dumps(dict([('from', [float(v) for v in start]), ('to', [[float(v) for v in p[:2]] for p in way])])) + '\n'); self.node.stdin.flush(); return json.loads(self.node.stdout.readline())

    def close(self):
        self.node.stdin.close(); self.node.wait(20); self.node.stdout.close(); self.temp.cleanup()

    def reached(self):
        if self.walked is None: reach(self)
        return self.walked

    def visited(self):
        """Where the visitor can stand: what he reaches, and the rooms he cannot enter at all yet."""
        there = self.reached().copy()
        for r in self.rooms:
            n = self.inside(r); n = n[self.block[n] == 0]
            if not self.walked[n].any(): there[n] = True
        return there

    def _start(self, given):
        starts = self.config.get('walkStarts') or {}
        if given and given not in starts: return np.array([float(v) for v in given.split(',')])
        name = given or next((k for k, v in starts.items() if re.search('entrance|eingang|court|platz', k + ' ' + v.get('label', ''), re.I)), next(iter(starts), None))
        if name is None: raise SystemExit('No standing point in building.json (walkStarts): give one with --start x,y,z.')
        x, z, y = starts[name]['position']; return np.array([x, -y, z])

    def _rooms(self, file):
        L = []
        def add(i, storey, floor, public, shape, height=None, source='bim'):
            shape = shape.buffer(0)
            if shape.area > .2 and floor is not None: L.append(dict(id=i, storey=storey, floor=float(floor), public=public is not False, shape=shape, height=height or 3., source=source))
        for r in self.bim.get('rooms') or []:
            if r.get('polygon') and r.get('kind') not in ('void',): add(r['id'], r['storeyId'], r.get('floorZ', self.storeys.get(r['storeyId'])), r.get('public'), Polygon(r['polygon'], r.get('holes') or []), r.get('clearHeight'))
        if file:                                                                     # outlines of the export, drawn 0.30 m inside the room
            own = list(L)
            for z in json.loads(pathlib.Path(file).read_text(encoding='utf-8')):
                g = shape_of(z['rings']).buffer(.3, join_style=2)
                if g.area and unary_union([r['shape'] for r in own if abs(r['floor'] - z['floor']) < .5]).intersection(g).area < .5 * g.area: add(z.get('id') or z.get('number') or f'{z["level"]} {len(L)}', z['level'], z['floor'], z['public'], g, source='export')
        if not L:
            up = (self.nz > SLOPE) & self.solid; by = collections.defaultdict(list)
            for k, m in enumerate(self.meshes):
                if m['solid'] and m['category'] in ('floor-finish', 'slab', 'landing') and len(m['rooms']) == 1: by[m['rooms'][0]].append(k)
            for name, own in by.items():
                t = self.T[up & np.isin(self.mesh, own)]
                if not len(t): continue
                z = t[:, :, 2].mean(1); flat = shapely.polygons(np.concatenate([t[:, :, :2], t[:, :1, :2]], 1)); area = shapely.area(flat); floor = float(z[np.argsort(z)][np.searchsorted(np.cumsum(area[np.argsort(z)]), area.sum() / 2)]); near = np.abs(z - floor) < 1.
                add(name, self.meshes[own[0]]['storeys'][0] if self.meshes[own[0]]['storeys'] else '', floor, True, unary_union(shapely.make_valid(flat[near])).buffer(.05).buffer(-.05), source='floors')
        return L

    def _base(self):
        """Height of the wide plate that closes the ground from below, if there is one: who lands there has fallen out of the model."""
        low = self.T[self.solid][:, :, 2].min(); T = self.T[self.solid & (self.nz > .999)].astype('f8'); T = T[T[:, :, 2].max(1) < low + 1.1]; a, b = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; return low + 1.1 if (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / 2 > 2000 else -np.inf

    # ------------------------------------------------------------ standing points
    def _stand(self):
        S = [r['shape'].bounds for r in self.rooms] + [(self.start[0], self.start[1]) * 2]; lo = np.min([b[:2] for b in S], 0) - MARGIN; hi = np.max([b[2:] for b in S], 0) + MARGIN
        self.o = lo + .0137; self.nx, self.ny = (np.ceil((hi - lo) / G).astype(int)); up = self.solid & (self.nz > .5)
        cell, z, tri = columns(self.T[up], self.o, G, self.nx, self.ny); tri = np.flatnonzero(up)[tri]; order = np.lexsort((z, cell)); self.fc, self.fz, self.ft = cell[order], z[order], tri[order]      # every upward face over every grid point
        keep = self.fz > self.base; self.fc, self.fz, self.ft = self.fc[keep], self.fz[keep], self.ft[keep]
        # one standing point per floor: of faces less than a step apart the upper one counts
        last = np.r_[(self.fc[1:] != self.fc[:-1]) | (self.fz[1:] - self.fz[:-1] > STEP), True] & (self.nz[self.ft] > SLOPE)
        self.c, self.z, self.t = self.fc[last], self.fz[last], self.ft[last]; self.block = np.zeros(len(self.c), 'u1'); self.falls = []; self.walked = None
        self.first = np.searchsorted(self.fc, np.arange(self.nx * self.ny + 1)); self.at = np.searchsorted(self.c, np.arange(self.nx * self.ny + 1)); self._obstacles()

    def xy(self, cell): return self.o + np.stack([cell % self.nx + .5, cell // self.nx + .5], -1) * G

    def below(self, cell, z):
        """Highest upward face at or under a height, -inf if there is none."""
        out = np.full(len(cell), -np.inf); a, b = self.first[cell], self.first[cell + 1]
        for k in range(int((b - a).max(initial=0))):
            i = np.flatnonzero(a + k < b); v = self.fz[a[i] + k]; good = v <= z[i]; out[i[good]] = np.maximum(out[i[good]], v[good])
        return out

    def _obstacles(self):
        """What is in the way of a body at every standing point, tile by tile, and where the next step leads into a fall."""
        n = int(round(TILE / G)); pad = 8; f = int(round(G / FINE)); r = self.radius; w = (n + 2 * pad) * f; q = int(math.ceil(r / FINE)); steep = self.solid & ~((self.nz > .5) & np.array([m['role'] == 'terrain' for m in self.meshes])[self.mesh])
        ring = [(i, j, math.hypot(i + .5, j + .5) * FINE) for i in range(-q - 1, q + 1) for j in range(-q - 1, q + 1)]; ring = sorted((p for p in ring if p[2] <= r), key=lambda p: -p[2])
        def mask(d, r, high): c = math.sqrt(max(r * r - d * d, 0)); a, b = int((STEP + r - c) / DZ) + 2, int((high - r + c) / DZ) - 1; return sum(1 << k for k in range(a, b + 1))
        bounds = np.concatenate([self.T.min(1), self.T.max(1)], 1); px, py = self.c % self.nx, self.c // self.nx
        def tile(tx, ty):
            mine = np.flatnonzero((px >= tx) & (px < tx + n) & (py >= ty) & (py < ty + n))
            if not len(mine): return []
            o = self.o + (np.array([tx, ty]) - pad) * G; side = w * FINE; z0 = self.z[mine].min() - 1; levels = int((self.z[mine].max() + 3 - z0) / DZ) // 64 + 2; hard_at, hard_z = [], []
            near = np.flatnonzero(steep & (bounds[:, 0] < o[0] + side) & (bounds[:, 3] > o[0]) & (bounds[:, 1] < o[1] + side) & (bounds[:, 4] > o[1]) & (bounds[:, 5] > z0) & (bounds[:, 2] < z0 + (levels - 1) * 64 * DZ)); space, busy = {}, {}
            for P, of in samples(self.T[near], FINE * .9):
                k = np.floor((P - [*o, z0]) / [FINE, FINE, DZ]).astype('i8'); good = ((k >= 0) & (k < [w, w, (levels - 1) * 64])).all(1); k = k[good]; kinds = self.kind[near][of[good]]
                head = kinds == FIXED; hard_at.append((k[head, 1] * w + k[head, 0]) * levels * 64 + k[head, 2]); hard_z.append(P[good][head, 2])
                for kind in np.unique(kinds):
                    if kind not in space: space[kind] = np.zeros((w * w * levels), 'u8')
                    g = k[kinds == kind]; np.bitwise_or.at(space[kind], (g[:, 1] * w + g[:, 0]) * levels + (g[:, 2] >> 6), np.left_shift(np.uint64(1), (g[:, 2] & 63).astype('u8')))
            def blocked(x, y, z, kind, radius=r, high=self.height):
                """x, y = grid points from the corner of the tile"""
                hit = np.zeros(len(x), bool)
                if kind not in space: return hit
                if kind not in busy: busy[kind] = ndimage.maximum_filter(space[kind].reshape(w, w, levels).any(2), 2 * q + 3)
                a = space[kind]; u, v = x * f + f // 2, y * f + f // 2; b = np.floor((z - z0) / DZ).astype('i8'); word, bit = b >> 6, (b & 63).astype('u8'); rest = np.flatnonzero(busy[kind][v, u])
                for step, (i, j, d) in enumerate(p for p in ring if p[2] <= radius):
                    k = ((v[rest] + j) * w + u[rest] + i) * levels + word[rest]; s = bit[rest]; got = (a[k] >> s) | np.where(s > 0, a[k + 1] << ((np.uint64(64) - s) & np.uint64(63)), np.uint64(0)); hit[rest] |= (got & np.uint64(mask(d, radius, high))) != 0
                    if not len(rest): break
                    if step % 4 == 0: rest = rest[~hit[rest]]
                return hit
            def touches(x, y, z, more):
                """Does the head touch something fixed? The grid above forgives up to 0.10 m; here the height is exact, for the points it leaves free. more = extra height: who climbs a step lifts the head before the feet stand on it."""
                hit = np.zeros(len(x), bool); at, top = (np.concatenate(v) if v else np.zeros(0) for v in (hard_at, hard_z))
                if not len(at) or not len(x): return hit
                order = np.lexsort((top, at)); at, top = at[order], top[order]; first = np.r_[True, at[1:] != at[:-1]]; at, top = at[first], top[first]; u, v, b = x * f + f // 2, y * f + f // 2, np.floor((z - z0) / DZ).astype('i8')
                for i, j, d in ring:
                    end = self.height - r + math.sqrt(max(r * r - d * d, 0)); cell = ((v + j) * w + u + i) * levels * 64 + b
                    for k in range(int(end / DZ) - 2, int((end + RISE) / DZ) + 2):
                        n = np.minimum(np.searchsorted(at, cell + k), len(at) - 1); hit |= (at[n] == cell + k) & (top[n] < z + end + more - .01)
                return hit
            x, y, z = px[mine] - tx + pad, py[mine] - ty + pad, self.z[mine]; b = np.zeros(len(mine), 'u1'); hard = blocked(x, y, z, FIXED, *SLIM); b[hard] = FIXED; rest = np.flatnonzero(~hard); b[rest[blocked(x[rest], y[rest], z[rest], FIXED)]] |= TIGHT; rest = np.flatnonzero(b == 0); b[rest[touches(x[rest], y[rest], z[rest], RISE * self.stairs[self.mesh[self.t[mine[rest]]]])]] |= TIGHT
            for kind in (DOOR, FURNITURE, LIMIT): b[rest[blocked(x[rest], y[rest], z[rest], kind)]] |= kind
            self.block[mine] = b; out = []; free = np.flatnonzero(b == 0)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                go = free
                for k in range(1, 5):
                    i, j = px[mine[go]] + dx * k, py[mine[go]] + dy * k; ok = (i >= 0) & (i < self.nx) & (j >= 0) & (j < self.ny); go, i, j = go[ok], i[ok], j[ok]; go = go[self.below(j * self.nx + i, z[go] + NEAR) < z[go] - FALL]
                for kind in (FIXED, DOOR, FURNITURE, LIMIT): go = go[~blocked(x[go] + 3 * dx, y[go] + 3 * dy, z[go], kind)]
                if len(go): over = (py[mine[go]] + 3 * dy) * self.nx + px[mine[go]] + 3 * dx; out.append(np.c_[mine[go], over, z[go] - self.below(over, z[go])])
            return out
        with concurrent.futures.ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool: parts = list(pool.map(lambda p: tile(*p), [(tx, ty) for ty in range(0, self.ny, n) for tx in range(0, self.nx, n)]))
        self.falls = [f for part in parts for f in part]
        self.falls = np.concatenate(self.falls) if self.falls else np.zeros((0, 3))

    def links(self, low=0., high=STEP, of=None):
        """Pairs of neighbouring standing points whose heights differ by more than low and at most high."""
        A, B = [], []; x, y = self.c % self.nx, self.c // self.nx; use = np.arange(len(self.c)) if of is None else np.flatnonzero(of)
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            n = use[(x[use] + dx < self.nx) & (y[use] + dy >= 0) & (y[use] + dy < self.ny)]; there = self.c[n] + dy * self.nx + dx; a, b = self.at[there], self.at[there + 1]
            for k in range(int((b - a).max(initial=0))):
                i = np.flatnonzero(a + k < b); m = a[i] + k; dz = np.abs(self.z[m] - self.z[n[i]]); good = (dz <= high) & ((dz > low) | (low == 0))
                if of is not None: good &= of[m]
                A.append(n[i][good]); B.append(m[good])
        return np.concatenate(A), np.concatenate(B)

    def inside(self, room, low=-NEAR, high=NEAR):
        """Standing points in a room, near the height of its floor."""
        n = self.cells(room['shape']); a, b = self.at[n], self.at[n + 1]; L = []
        for k in range(int((b - a).max(initial=0))): i = a[a + k < b] + k; L.append(i[(self.z[i] >= room['floor'] + low) & (self.z[i] <= room['floor'] + high)])
        return np.concatenate(L) if L else np.zeros(0, int)

    def cells(self, shape, every=1):
        """Grid points inside an outline."""
        a = np.floor((np.array(shape.bounds[:2]) - self.o) / G).astype(int); b = np.ceil((np.array(shape.bounds[2:]) - self.o) / G).astype(int); i, j = (np.arange(max(a[k], 0), min(b[k] + 1, (self.nx, self.ny)[k])) for k in range(2)); i, j = i[i % every == 0], j[j % every == 0]
        I, J = (v.ravel() for v in np.meshgrid(i, j)); shapely.prepare(shape); return (J * self.nx + I)[shapely.contains_xy(shape, self.o[0] + (I + .5) * G, self.o[1] + (J + .5) * G)]

    def room_at(self, x, y, z, reach=0.):
        """The room at a place, or the nearest one within reach."""
        near = [(r['shape'].distance(Point(x, y)), abs(r['floor'] - z), k) for k, r in enumerate(self.rooms) if abs(r['floor'] - z) < 1.2]; near = [q for q in near if q[0] <= reach]; return self.rooms[min(near)[2]] if near else None


def shape_of(rings):
    """Rings with even-odd filling."""
    g = Polygon()
    for r in rings:
        if len(r) > 3: g = g.symmetric_difference(Polygon(r).buffer(0))
    return g


def spread(count):
    """0..n-1 for every n of a list, one after the other, and the index of the list."""
    of = np.repeat(np.arange(len(count)), count); return np.arange(len(of)) - np.repeat(np.cumsum(count) - count, count), of


def chunks(count, limit=1_500_000):
    total = np.cumsum(count); a = 0
    while a < len(count): b = max(a + 1, int(np.searchsorted(total, (total[a - 1] if a else 0) + limit))); yield slice(a, b); a = b


def columns(T, o, g, nx, ny):
    """Vertical lines through the middle of every grid cell: the cell, height and triangle of every hit. Works row by row, so long thin triangles cost little."""
    T = T.astype('f8'); C, Z, K = [], [], []; q = (T[:, :, :2] - o) / g - .5; N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); lo = np.maximum(np.ceil(q[:, :, 1].min(1) - 1e-2), 0).astype('i8'); rows = np.maximum(np.minimum(np.floor(q[:, :, 1].max(1) + 1e-2), ny - 1).astype('i8') - lo + 1, 0)
    rows[(np.abs(N[:, 2]) < 1e-12) | (q[:, :, 0].max(1) < -1e-2) | (q[:, :, 0].min(1) > nx - 1 + 1e-2)] = 0; use = np.flatnonzero(rows)
    for part in chunks(rows[use]):
        k, of = spread(rows[use[part]]); t = use[part][of]; j = lo[t] + k; a, b = np.full(len(t), np.inf), np.full(len(t), -np.inf)
        for e in range(3):
            p, r = q[t, e], q[t, (e + 1) % 3]; high = r[:, 1] - p[:, 1]; flat = np.abs(high) < 1e-9; f = (j - p[:, 1]) / np.where(flat, 1, high); near = 1.1e-2 / np.maximum(np.abs(high), 1e-9); hit = ~flat & (f > -near) & (f < 1 + near); x = p[:, 0] + np.clip(f, 0, 1) * (r[:, 0] - p[:, 0]); a = np.where(hit, np.minimum(a, x), a); b = np.where(hit, np.maximum(b, x), b)
        some = a <= b; t, j, a, b = t[some], j[some], np.maximum(np.ceil(a[some] - 1e-2), 0).astype('i8'), np.minimum(np.floor(b[some] + 1e-2), nx - 1).astype('i8'); n = np.maximum(b - a + 1, 0)
        for some in chunks(n):
            k, of = spread(n[some]); i, row, m = a[some][of] + k, j[some][of], t[some][of]; p, v = T[m, 0], N[m]; C.append(row * nx + i); K.append(m); Z.append(p[:, 2] - (v[:, 0] * (o[0] + (i + .5) * g - p[:, 0]) + v[:, 1] * (o[1] + (row + .5) * g - p[:, 1])) / v[:, 2])
    return (np.concatenate(q) if q else np.zeros(0, d) for q, d in ((C, 'i8'), (Z, 'f8'), (K, 'i8')))


def samples(T, step):
    """Points on triangles, no further apart than step: rows from the longest side to the opposite corner."""
    if not len(T): return
    T = T.astype('f8'); L = np.linalg.norm(np.roll(T, -1, 1) - T, axis=2); k = L.argmax(1); i = np.arange(len(T)); a, b, c = T[i, k], T[i, (k + 1) % 3], T[i, (k + 2) % 3]; long = L[i, k]; high = np.linalg.norm(np.cross(b - a, c - a), axis=1) / long; rows = np.ceil(high / step).astype('i8') + 1
    for part in chunks((rows * (long / step / 2 + 2)).astype('i8')):
        own = i[part]; r, of = spread(rows[own]); t = own[of]; v = r / np.maximum(rows[t] - 1, 1); n = np.ceil(long[t] * (1 - v) / step).astype('i8') + 1; s, of = spread(n); t, v = t[of], v[of][:, None]; u = (s / np.maximum(n[of] - 1, 1))[:, None]; yield (a[t] * (1 - u) + b[t] * u) * (1 - v) + c[t] * v, t


def clusters(xyz, reach=.35):
    """Groups of points that lie close together."""
    if not len(xyz): return []
    k = np.floor(xyz / [reach, reach, 1.]).astype('i8'); u, inv = np.unique(k, axis=0, return_inverse=True); inv = inv.ravel(); D = {tuple(v): n for n, v in enumerate(u)}; A, B = [], []
    for v, n in D.items():
        for d in ((1, 0, 0), (0, 1, 0), (1, 1, 0), (1, -1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1), (-1, 0, 1), (0, -1, 1)):
            m = D.get((v[0] + d[0], v[1] + d[1], v[2] + d[2]))
            if m is not None: A.append(n); B.append(m)
    n, label = connected_components(coo_matrix((np.ones(len(A)), (A, B)), (len(u), len(u))), directed=False); label = label[inv]; order = np.argsort(label, kind='stable'); return np.split(order, np.cumsum(np.bincount(label, minlength=n))[:-1])


def place(p): return [round(float(v), 2) for v in p]


def look(a, b, floor):
    """Address of a view of the viewer (after the ?): the visitor stands at a and looks towards b. Forward from there leads into the fall."""
    p = lambda q: f'{q[0]:.2f},{floor + 1.65:.2f},{-q[1]:.2f}'; d = np.array(b[:2], float) - a[:2]; return f'view=walk&pos={p(a)}&target={p(np.array(a[:2]) + d / max(np.linalg.norm(d), 1e-6) * 5)}'


# ---------------------------------------------------------------- the checks
def floors(w, smallest=.12):
    """Rooms and doorways without a solid floor, places where a visitor falls, and holes in the ground of the model."""
    out = []; area = (G * SAMPLE) ** 2; off = w.falls[w.visited()[w.falls[:, 0].astype('i8')]].astype('f8'); edge, fz = w.xy(off[:, 1].astype('i8')), w.z[off[:, 0].astype('i8')]
    hidden = (~w.solid | (w.nz < -.5)) & (np.abs(w.nz) > .5); hc, hz, ht = columns(w.T[hidden], w.o, G, w.nx, w.ny); ht = np.flatnonzero(hidden)[ht]
    under = w.solid[ht] & (w.nz[ht] < -.5); order = np.lexsort((hz[under], hc[under])); under = hc[under][order], hz[under][order]
    def next_above(cells, z, c, h):
        out = np.full(len(cells), np.inf); a, b = np.searchsorted(c, cells), np.searchsorted(c, cells, 'right')
        for k in range(int((b - a).max(initial=0))): i = np.flatnonzero(a + k < b); v = h[a[i] + k]; out[i] = np.where(v > z, np.minimum(out[i], v), out[i])
        return out
    flat = np.array([m['role'] == 'floor' for m in w.meshes])
    for r in w.rooms:
        cell = w.cells(r['shape'], SAMPLE)
        if not len(cell): cell = w.cells(r['shape'])
        if not len(cell): continue
        got = w.below(cell, np.full(len(cell), r['floor'] + 1.)); bad = got < r['floor'] - NEAR
        # a flight of stairs through the room is no hole, the opening beside it is one
        a, b = w.first[cell], w.first[cell + 1]; own = np.array([r['id'] in m['rooms'] for m in w.meshes])
        for k in range(int((b - a).max(initial=0))): i = np.flatnonzero(a + k < b); t = w.ft[a[i] + k]; bad[i[w.stairs[w.mesh[t]] & (np.abs(w.fz[a[i] + k] - r['floor']) < 5)]] = False
        # a floor that goes down or up in steps (a chamber, a gallery with rows of seats): the floor of the room itself lower down, or a floor above that is too low to walk under
        for k in range(int((b - a).max(initial=0))): i = np.flatnonzero(a + k < b); m = w.mesh[w.ft[a[i] + k]]; z = w.fz[a[i] + k] - r['floor']; bad[i[flat[m] & ((z > -1.5) & (z <= 0) & own[m] | (z > 0) & (z < 2.3))]] = False
        # inside a pillar or wall the next face above is its top, not a ceiling
        k = np.flatnonzero(bad); bad[k[next_above(cell[k], r['floor'] + .3, w.fc, w.fz) < next_above(cell[k], r['floor'] + .3, *under)]] = False
        if not bad.any(): continue
        x, y = cell[bad] % w.nx // SAMPLE, cell[bad] // w.nx // SAMPLE; M = np.zeros((np.ptp(y) + 3, np.ptp(x) + 3), int); M[y - y.min() + 1, x - x.min() + 1] = 1; label, n = ndimage.label(M, np.ones((3, 3))); label = label[y - y.min() + 1, x - x.min() + 1]
        for k in range(1, n + 1):
            own = cell[bad][label == k]; size = len(own) * area; P = w.xy(own)
            if size < smallest: continue
            depth = r['floor'] - got[bad][label == k]
            hole = shapely.multipoints(P).buffer(.35); steps = int((shapely.contains_xy(hole, *edge.T) & (np.abs(fz - r['floor']) < .8)).sum())
            if not steps and size < 1: continue                                     # a slit that nobody can get into
            if not steps and np.median(depth) > 1 and has_stair(w, hole.buffer(.35), r['floor']): continue      # the well of a stair with a railing
            near = np.isin(hc, own) & (np.abs(hz - r['floor']) < NEAR); why = 'no floor modelled'
            if near.sum() > len(own) / 3:
                m = w.meshes[w.mesh[np.bincount(ht[near]).argmax()]]; why = f'the floor faces down ({m["id"]})' if m['solid'] else f'the floor is not solid, role {m["role"]} ({m["id"]})'
            out.append(dict(check='floors', kind='hole in room', room=r['id'], public=r['public'], storey=r['storey'], at=place([*P[np.linalg.norm(P - P.mean(0), axis=1).argmin()], r['floor']]), area=round(size, 2), share=round(len(own) / len(cell), 2), drop=None if np.isinf(np.median(depth)) else round(float(np.median(depth)), 2), falls=steps > 0, why=why))
    out += doorways(w)
    return out + falls(w) + ground(w)


def falls(w):
    """Places where the visitor steps off a floor: everywhere he can walk to, and in the closed rooms."""
    if not len(w.falls): return []
    walked = w.reached(); use = w.visited()[w.falls[:, 0].astype('i8')]; n, over, drop = w.falls[use, 0].astype('i8'), w.falls[use, 1].astype('i8'), w.falls[use, 2]; out = []; P = np.c_[w.xy(over), w.z[n]]
    for own in clusters(P):
        void = np.isinf(drop[own]).mean() > .5; own = own[np.isinf(drop[own]) == void]; order = own[np.linalg.norm(P[own] - P[own].mean(0), axis=1).argsort()]; seen = None
        for k in order[np.linspace(0, len(order) - 1, min(4, len(order))).astype(int)]:      # the real visitor walks over the edge
            start = np.r_[w.xy(w.c[n[k]]), w.z[n[k]]]; way = P[k, :2] - start[:2]; res = w.walk(start, [start[:2] + way * 3])
            if res['stood'] and res['lowest'] < start[2] - FALL * .8: seen = k; break
        p = P[order[0] if seen is None else seen]; r = w.room_at(*p, .8)
        if seen is None or r is None and not void and np.median(drop[own]) < EDGE: continue
        out.append(dict(check='floors', kind='fall out of the model' if void else 'fall inside' if r else 'open edge outside', room=r and r['id'], public=not r or r['public'], storey=r['storey'] if r else 'outside', at=place(p), length=round(len(np.unique(n[own])) * G, 1), drop=None if void else round(float(np.median(drop[own])), 2), walked=bool(walked[n[seen]]), look=look(w.xy(w.c[n[seen]]), p, p[2])))
    return out


def on_steps(w, P, z0):
    """Points of a doorway with steps under them that come up to its floor."""
    out = np.zeros(len(P), bool)
    for k, m in enumerate(w.meshes):
        if m['category'] != 'stair' or not m['solid']: continue
        T = w.T[w.mesh == k]
        if not len(T) or not z0 - NEAR <= T[..., 2].max() < z0 + .3: continue
        T = T[T[..., 2].max(1) > z0 - 1.5][..., :2]
        if len(T): out[shapely.STRtree(shapely.polygons(T)).query(shapely.points(P), predicate='intersects')[0]] = True
    return out


def doorways(w):
    """Floor under every door leaf and across the depth of the wall."""
    out = []; there = w.visited(); near = lambda c: any(there[n] and abs(w.z[n] - z0) < 1 for q in c for n in range(w.at[q], w.at[q + 1]))
    for e in w.bim['elements']:
        if e['category'] != 'door' or not e.get('bounds'): continue
        (x0, z0, y1), (x1, z1, y0) = e['bounds']; y0, y1 = -y0, -y1; long, thin = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
        if z1 - z0 < 1.6 or thin > .6 or long > 4: continue                         # a turned or open leaf says nothing about the wall, and a long element is no door
        g = box(x0 + .1, y0 - .15, x1 - .1, y1 + .15) if x1 - x0 > y1 - y0 else box(x0 - .15, y0 + .1, x1 + .15, y1 - .1); cell = w.cells(g) if not g.is_empty and long > .5 else []
        if not len(cell): continue
        got = w.below(cell, np.full(len(cell), z0 + 1.)); bad = got < z0 - NEAR
        if bad.any(): bad[bad] = ~on_steps(w, w.xy(cell[bad]), z0)
        if bad.sum() * G * G < .06: continue
        if not near(w.cells(g.buffer(.5))): continue
        P = w.xy(cell[bad]); p = [*P[len(P) // 2], z0]; r = w.room_at(*p, 1.); drop = z0 - np.median(got[bad]); out.append(dict(check='floors', kind='hole in doorway', room=r and r['id'], public=not r or r['public'], storey=e['primaryStorey'], at=place(p), area=round(bad.sum() * G * G, 2), drop=None if np.isinf(drop) else round(float(drop), 2), element=e['id']))
    return out


def held(w):
    """The area round the start that the invisible limit at the edge of the ground encloses, None without such a limit. Ground beyond it is only looked at."""
    X = w.T[np.isin(w.mesh, [k for k, m in enumerate(w.meshes) if m['role'] == 'collision'])].astype('f8')
    if not len(X): return None
    _, at = np.unique(X.reshape(-1, 3).round(2), axis=0, return_inverse=True); at = at.reshape(-1, 3); n = at.max() + 1; part = connected_components(coo_matrix((np.ones(len(at) * 2), (at[:, :2].T.ravel(), at[:, 1:].T.ravel())), (n, n)))[1][at[:, 0]]; size = [np.ptp(X[part == k][:, :, :2], axis=(0, 1)).prod() for k in range(part.max() + 1)]
    Q = X[part == int(np.argmax(size))][:, :, :2]; lines = [shapely.LineString(t[list(e)]) for t in Q for e in ((0, 1), (1, 2), (2, 0)) if np.hypot(*(t[e[0]] - t[e[1]])) > .01]
    area = [p for p in shapely.get_parts(unary_union(shapely.get_parts(shapely.polygonize([unary_union(lines)])))) if p.distance(Point(*w.start[:2])) < .5]; return area[0] if area and area[0].area > 100 else None


def ground(w, g=.5):
    """Holes in the ground up to the edge of the model square into which the visitor really falls."""
    site = np.isin(w.mesh, [k for k, m in enumerate(w.meshes) if m['role'] == 'terrain']) & w.solid
    if not site.any(): return []
    P = w.T[site][:, :, :2]; P = P[np.ptp(P, 1).max(1) > .01]; lo, hi = P.min((0, 1)) + .01, P.max((0, 1)) - .01; nx, ny = np.floor((hi - lo) / g).astype(int); up = w.solid & (w.nz > .2); cell, z, k = columns(w.T[up], lo, g, nx, ny); good = z > w.base
    top, soil = np.full((2, nx * ny), -np.inf); np.maximum.at(top, cell[good], z[good]); good &= site[up][k]; ring = held(w); np.maximum.at(soil, cell[good], z[good]); label, n = ndimage.label(np.isinf(top.reshape(ny, nx))); soil = soil.reshape(ny, nx); top = top.reshape(ny, nx); out = []; at = lambda j, i: lo + (np.array([i, j]) + .5) * g
    for k, where in enumerate(ndimage.find_objects(label), 1):
        own = label[where] == k; size = own.sum() * g * g
        if size < .5: continue
        if ring is not None and not shapely.intersects_xy(ring, *(lo + (np.argwhere(own) + [where[0].start + .5, where[1].start + .5])[:, ::-1] * g).T).any(): continue
        cells = np.argwhere(own) + [where[0].start, where[1].start]; rim = [q for q in cells if any(not (0 <= q[0] + a < ny and 0 <= q[1] + b < nx) or np.isfinite(top[q[0] + a, q[1] + b]) for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0)))]; seen = None
        for j, i in (rim[v] for v in np.linspace(0, len(rim) - 1, min(24, len(rim))).astype(int)):          # the real visitor walks into it from the ground beside it
            for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                y, x = j + 3 * a, i + 3 * b
                if not (0 <= y < ny and 0 <= x < nx) or np.isinf(soil[y, x]): continue
                res = w.walk([*at(y, x), soil[y, x]], [at(j - 3 * a, i - 3 * b)])
                if res['stood'] and res['lowest'] < soil[y, x] - 4: seen = (j, i, soil[y, x]), look(at(y, x), at(j, i), soil[y, x]); break
            if seen: break
        if seen: out.append(dict(check='floors', kind='hole in ground', room=None, public=True, storey='outside', at=place([*at(*seen[0][:2]), seen[0][2]]), look=seen[1], area=round(float(size), 1), rim=bool(where[0].start == 0 or where[1].start == 0 or where[0].stop == ny or where[1].stop == nx)))
    return out


def reach(w, tries=5):
    """Flood fill from the entrance; blocked places are tried with the real visitor before they count."""
    n = len(w.c); free = w.block == 0; soft = (w.block & FIXED) == 0; A, B = w.links(of=soft); both = free[A] & free[B]; _, comp = connected_components(coo_matrix((np.ones(both.sum()), (A[both], B[both])), (n, n)), directed=False)
    P = w.xy(w.c); up = w.start[2] + .6 - w.z; near = np.flatnonzero(free & (up >= 0) & (up < 2.5) & (np.linalg.norm(P - w.start[:2], axis=1) < 3))      # as spawn() in walking.js
    if not len(near): raise SystemExit(f'Nobody can stand at the entrance {place(w.start)}.')
    first = near[(np.linalg.norm(P[near] - w.start[:2], axis=1) + up[near] * .2).argmin()]
    # small graph: every free area is one point, every blocked point between them stays
    H1, H2 = w.links(STEP, .8, soft); u, small = np.unique(np.where(free, comp, n + np.arange(n)), return_inverse=True); m = len(u); a = np.r_[small[A], small[H1]]; b = np.r_[small[B], small[H2]]; is_soft = np.zeros(m, bool); is_soft[small[soft & ~free]] = True
    weight = np.zeros(m); weight[small[soft & ~free]] = np.where(w.block[soft & ~free] & TIGHT, 3., .5);      # a door is a likelier way in than a slit
    high = np.r_[np.zeros(len(A), bool), np.ones(len(H1), bool)]
    keep = a != b; a, b, high = a[keep], b[keep], high[keep]; ends = np.r_[A, H1][keep], np.r_[B, H2][keep]; extra = np.zeros(m); joined = []; home = small[first]
    I, J = np.r_[a, b], np.r_[b, a]; order = np.lexsort((J, I)); I, J = I[order], J[order]; begin = np.flatnonzero(np.r_[True, (I[1:] != I[:-1]) | (J[1:] != J[:-1])]); I, J = I[begin], J[begin]; row = np.searchsorted(I, np.arange(m + 1)); slot = lambda p, q: row[p] + np.searchsorted(J[row[p]:row[p + 1]], q)
    def ways():
        cost = .001 + weight[a] + weight[b] + high * 15 + extra[a] + extra[b]; data = np.minimum.reduceat(np.r_[cost, cost][order], begin) if len(begin) else cost; more = []
        for p, q in (*joined, *((q, p) for p, q in joined)):
            k = slot(p, q)
            if k < row[p + 1] and J[k] == q: data[k] = 1e-6
            else: more.append((p, q))
        g = csr_matrix((data, J, row), (m, m)); more = sorted(set(more))
        if more: g = g + csr_matrix((np.full(len(more), 1e-6), tuple(np.array(more).T)), (m, m))
        return dijkstra(g, indices=home, return_predecessors=True)
    def reached():
        got = {home}; grow = True
        while grow: grow = False; [(got.update(p), grow := True) for p in joined if (p[0] in got) != (p[1] in got)]
        return got
    edge = {}
    for k in range(len(a)): edge.setdefault((a[k], b[k]), k)
    def step_of(p, q):
        k = edge.get((p, q))
        if k is not None: return ends[0][k], ends[1][k], high[k]
        k = edge.get((q, p)); return (ends[1][k], ends[0][k], high[k]) if k is not None else (None, None, False)
    points = [w.inside(r, -NEAR, .8) for r in w.rooms]; flat = np.array([m['role'] == 'floor' for m in w.meshes])
    for k, r in enumerate(w.rooms):                                             # a gallery whose lowest row is full of seats: the steps of its floor above count too
        if free[points[k]].sum() * G * G < .05 * r['shape'].area: more = w.inside(r, .8, 2.3); points[k] = np.unique(np.r_[points[k], more[flat[w.mesh[w.t[more]]]]])
    stand = [p[free[p]] for p in points]; main = [np.unique(small[p], return_counts=True) if len(p) else None for p in stand]; tested = set()
    def missing(dist, limit=np.inf):
        """Rooms that are not reached yet, each with the free area in it that is nearest to the entrance."""
        got = reached(); L = [(k, q[0][np.argmin(dist[q[0]])]) for k, q in enumerate(main) if q is not None and not set(q[0][q[1] >= min(5, q[1].max())]) & got]; return [(k, goal) for k, goal in L if dist[goal] < limit], got
    def barrier(goal, before, got):
        """First blocked stretch on the cheapest way to a free area: the areas before and after it, the points along it and what is there."""
        path = [goal]
        while path[-1] != home: path.append(before[path[-1]])
        path.reverse(); i = max(q for q, v in enumerate(path) if v in got); line, reason, last = [], 0, path[i]
        for p, q in zip(path[i:], path[i + 1:]):
            s, t, up = step_of(p, q)
            if s is None: break
            line += [s, t]; reason |= HIGH * bool(up) | int(w.block[s]) | int(w.block[t]); last = q
            if not is_soft[q]: break
        return path[i], last, line, reason
    def passes(s, line):
        """Does the real visitor get along a blocked stretch? First from the last free point; on the way up also with a run-up, because nobody starts right in front of a step."""
        a, b = line[0], line[-1]; way = [*P[line[1:-1:2]], P[b]]; starts = [a]; ahead = P[b] - P[a]; far = np.linalg.norm(ahead)
        if w.z[b] > w.z[a] + .05 and far:
            back = P - P[a]; d = np.linalg.norm(back, axis=1); n = np.flatnonzero((small == s) & free & (d > .3) & (d < .9) & (np.abs(w.z - w.z[a]) < 2 * STEP)); side = back[n] @ ahead / far / d[n]; starts += [n[k] for k in np.argsort(side)[:60:20]]
        for k in starts:
            res = w.walk([*P[k], w.z[k]], way if k == a else [P[a], *way])
            if res['arrived'] and abs(res['at'][2] - w.z[b]) < .3: return True
        return False
    for _ in range(25):
        dist, before = ways(); todo, got = missing(dist, 30. * tries); new = False
        for k, goal in todo:
            s, t, line, reason = barrier(goal, before, got); key = (s, t, *sorted(set(line)))
            if not line or key in tested: continue
            tested.add(key); new = True
            if passes(s, line): joined.append((s, t)); continue
            for q in {small[v] for v in line}:
                if is_soft[q]: extra[q] += 30
            if not any(is_soft[small[v]] for v in line): extra[t] += 15
        if not new: break
    got = reached(); w.walked = np.isin(small, list(got)) & free; out = []; extra[:] = 0; dist, before = ways(); todo = dict(missing(dist)[0])
    for k, r in enumerate(w.rooms):
        if main[k] is not None and k not in todo and np.isfinite(dist[main[k][0]]).any(): continue
        q = dict(check='reach', room=r['id'], public=r['public'], storey=r['storey'], at=place([*r['shape'].representative_point().coords[0], r['floor']]), area=round(r['shape'].area, 1))
        if not len(points[k]): out.append(dict(q, kind='no floor to stand on')); continue
        if main[k] is None: kinds = np.bitwise_or.reduce(w.block[points[k]]); out.append(dict(q, kind='no space to stand: ' + (', '.join(v for b, v in WORDS.items() if kinds & b and b != TIGHT) or 'too narrow or too low'))); continue
        if k not in todo: out.append(dict(q, kind='no opening')); continue
        _, _, line, reason = barrier(todo[k], before, got); at = [*P[line].mean(0), float(w.z[line].mean())]; reason &= ~FIXED
        if reason & (DOOR | HIGH): reason &= ~TIGHT
        out.append(dict(q, kind=', '.join(v for b, v in WORDS.items() if reason & b), place=place(at), element=nearest(w, at, reason), rise=round(float(np.abs(np.diff(w.z[line])).max()), 2) if reason & HIGH else None))
    return out


def nearest(w, p, reason):
    """The solid thing of this kind next to a place."""
    if not reason & (DOOR | FURNITURE | LIMIT): return None
    use = np.flatnonzero(w.solid & ((w.kind & reason & (DOOR | FURNITURE | LIMIT)) > 0)); T = w.T[use]; lo, hi = T.min(1), T.max(1); z = p[2] + 1; d = np.hypot(*(np.maximum(np.maximum(lo[:, :2] - p[:2], p[:2] - hi[:, :2]), 0).T)) + 10 * np.maximum(np.maximum(lo[:, 2] - z, z - hi[:, 2] - 1), 0)
    return w.meshes[w.mesh[use[d.argmin()]]]['id'] if len(d) else None


def gaps(w, smallest=1.5):
    """Parts of a storey inside the outer walls that are neither room nor wall."""
    out = []
    for storey in dict.fromkeys(r['storey'] for r in w.rooms):
        rooms = [r for r in w.rooms if r['storey'] == storey]; z = collections.Counter(round(r['floor'], 1) for r in rooms).most_common(1)[0][0] + 1.; own = unary_union([r['shape'] for r in w.rooms if r in rooms or r['floor'] < z < r['floor'] + r['height']]); mine = unary_union([r['shape'] for r in rooms]).buffer(2); wall = walls(w, z)
        whole = unary_union([own.buffer(.02), wall]).buffer(.6, join_style=2).buffer(-.6, join_style=2); whole = unary_union([Polygon(p.exterior) for p in getattr(whole, 'geoms', [whole]) if p.area > 4 and p.intersects(mine)]); left = whole.difference(unary_union([own, wall]).buffer(.01)).buffer(-.3, join_style=2).buffer(.3, join_style=2)
        for p in getattr(left, 'geoms', [left]):
            if p.area < smallest or not p.intersects(mine) or p.buffer(.05).boundary.intersection(whole.boundary).length > .25 * p.length: continue
            c = p.representative_point(); known = any(f['area'] == round(p.area, 1) and math.dist(f['at'][:2], (c.x, c.y)) < 1 for f in out)
            if known: continue
            z = min(rooms, key=lambda r: r['shape'].distance(p))['floor']; cell = w.cells(p); got = w.below(cell, np.full(len(cell), z + NEAR)) if len(cell) else np.zeros(0); stair = has_stair(w, p, z); out.append(dict(check='gaps', kind='floor without a room outline' if len(got) and (got > z - NEAR).mean() >= .5 else 'open space or shaft without an outline', room=None, public=True, storey=storey, at=place([c.x, c.y, z]), area=round(p.area, 1), floor=round(float((got > z - NEAR).mean()), 2) if len(got) else 0., stair=stair))
    return out


def has_stair(w, shape, z):
    t = w.T[w.stairs[w.mesh] & w.solid & (np.abs(w.nz) > .5)].mean(1); t = t[np.abs(t[:, 2] - z) < 4]; return bool(shapely.contains_xy(shape, t[:, 0], t[:, 1]).any())


def walls(w, z):
    """Plan section of everything fixed at a height: the closed outlines of each body."""
    use = np.flatnonzero(w.solid & np.isin(w.kind, (FIXED, DOOR)) & (w.T[:, :, 2].min(1) < z) & (w.T[:, :, 2].max(1) >= z)); T = w.T[use].astype('f8'); up = T[:, :, 2] >= z; cut = up.any(1) & ~up.all(1); use, T, up = use[cut], T[cut], up[cut]; ends = np.full((len(T), 2, 2), np.nan); count = np.zeros(len(T), int)
    for i in range(3):
        j = (i + 1) % 3; k = np.flatnonzero(up[:, i] != up[:, j]); s = ((z - T[k, i, 2]) / (T[k, j, 2] - T[k, i, 2]))[:, None]; ends[k, count[k]] = T[k, i, :2] + s * (T[k, j, :2] - T[k, i, :2]); count[k] += 1
    L = []; ends = np.round(ends, 3); long = (ends[:, 0] != ends[:, 1]).any(1); use, ends = use[long], ends[long]
    for m in np.unique(w.mesh[use]):
        s = shapely.linestrings(ends[w.mesh[use] == m]); L += list(shapely.polygonize([shapely.union_all(s)]).geoms)
    return unary_union(L) if L else Polygon()


# ---------------------------------------------------------------- the report
def check(folder, rooms=None, start=None):
    with contextlib.closing(World(folder, rooms, start)) as w:
        ways = reach(w); found = floors(w) + ways + gaps(w); closed = sum(not r['public'] for r in w.rooms); return dict(model=w.model, start=place(w.start), rooms=len(w.rooms), closed=closed, outlines=dict(collections.Counter(r['source'] for r in w.rooms)), findings=found)


def private_reasons(folder):
    """Rooms that nobody can enter, with the reason: the export keeps it in work/, because a closed room has no note in the published data."""
    f = pathlib.Path(folder).resolve()
    for p in (f.parent / 'web_bimcraft', f.parent / 'work/build/web_bimcraft'):
        if (p / 'web_build/unreachable.json').is_file(): return json.loads((p / 'web_build/unreachable.json').read_text(encoding='utf-8'))
    return {}


def rules(m, folder):
    """R99 and R100 for requirements_check.py --walk: one line for each finding, beginning with the room."""
    from requirements_check import run                                              # only here: the walk test itself needs no requirements
    with contextlib.closing(World(folder)) as w:
        ids = {r.get('id') for r in m.bim.get('rooms') or []}; name = lambda f: f['room'] if f['room'] in ids else f['storey']
        blank = [f'{r["id"]}: no outline, cannot be tested' for r in m.bim.get('rooms') or [] if not r.get('polygon') and r.get('kind') != 'void' and r.get('storeyId') != 'site']      # the grounds as a whole need no outline
        def r99(_): return blank + [f'{name(f)}: {f["kind"]} at {", ".join(map(str, f["at"]))}' + (f', {f["area"]} m²' if f.get('area') else '') for f in floors(w) if f['kind'] != 'open edge outside']
        def r100(_): return [f'{name(f)}: {f["kind"]}' + (f' at {", ".join(map(str, f["place"]))}' if f.get('place') else '') for f in reach(w)]
        rows = run(m.req.rules, 'walk_check', dict(floors=r99, reach=r100), m); why = private_reasons(folder)
        for r in (r for r in rows if r['id'] == 'R100'):
            known = [f for f in r['findings'] if why.get(f.partition(':')[0])]; r['findings'] = [f for f in r['findings'] if f not in known]
            r['accepted'] += [dict(finding=f, reason=why[f.partition(':')[0]], source='web_config.json, stays in work/') for f in known]
        return rows


def public(result):
    """Without the ids of rooms that are not open to visitors."""
    return dict(result, findings=[f if f['public'] else dict(f, room='closed room', element=None) for f in result['findings']])


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('folder'); p.add_argument('--rooms'); p.add_argument('--start'); p.add_argument('--private', action='store_true'); p.add_argument('--json'); p.add_argument('--lines', type=int, default=12); a = p.parse_args(); began = time.time()
    result = check(a.folder, a.rooms, a.start); result = result if a.private else public(result)
    if a.json: pathlib.Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{result["model"]}: {result["rooms"]} rooms, {result["closed"]} of them closed; from {result["start"]}; {time.time() - began:.0f} s')
    for (check_, kind), L in sorted(group(result['findings']).items()):
        print(f'{check_:7}{kind}: {len(L)}')
        for f in sorted(L, key=lambda f: -f.get('area', f.get('length', 0)))[:a.lines]: print('         ' + ' · '.join(f'{k} {v}' for k, v in f.items() if k not in ('check', 'kind', 'public', 'look') and v is not None))
        if len(L) > a.lines: print(f'         … and {len(L) - a.lines} more')
    return 1 if result['findings'] else 0


def group(found):
    by = collections.defaultdict(list)
    for f in found: by[f['check'], f['kind']].append(f)
    return by


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
