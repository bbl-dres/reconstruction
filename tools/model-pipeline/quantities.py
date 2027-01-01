"""Calculate the quantities Q01 to Q32 that can be calculated reliably from the model, and check its bodies (rules R46, R51 to R55).

python quantities.py bim.json building.glb --out bim-with-quantities.json [--report report.json]
python quantities.py bim.json building.glb --check

building.glb is the uncompressed file of the same model. Every value gets unit, method, source, confidence, version of the rules and
tolerance in percent. What cannot be calculated reliably is left out and listed with the reason, never estimated. A body with a
fault is reported with its id and left out; it never stops the run. The figures are indicative, for first estimates and comparison. The input file is only replaced when --out names it. Needs numpy and shapely.
"""
import argparse, collections, contextlib, functools, json, math, pathlib, re, sys

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'tools' / 'requirements' / 'requirements_data.py').exists())
sys.path += [str(ROOT / 'tools' / d) for d in ('requirements', 'model-pipeline', 'model-checks')]      # after the own folder
import numpy as np, shapely
np.seterr(invalid="ignore")      # cells without a surface are minus infinity
from shapely.geometry import Polygon
from bim_geometry import Geometry, points
from requirements_check import Model, NotTested, code_of, run, show
from requirements_data import UNITS, number, path, several

WALLS, SLABS = ('E02', 'E03', 'E31'), ('E01.1', 'E06', 'E20.3')
NEVER = {'Q15': 'a railing has no path in the file; from the mesh the length is not reliable', 'Q18': 'needs a source; the thickness of the drawn face is not a value', 'Q19': 'the part has no path in the file; from the mesh the length is not reliable',
         'Q21': 'openings are not linked to the sides of the room yet', 'Q22': 'only fair from today\'s ceilings', 'Q29': 'roof space and missing base slab decide; not reliable'}
SMALL_HOLE = .01      # m²
DIRECTIONS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'); ORDER = ('low', 'medium', 'high')


class LeaveOut(Exception):
    """The value cannot be calculated reliably; the text says why."""


class Fault(LeaveOut):
    """The body itself has a fault: no faces, wrong numbers, or outlines the geometry library cannot join."""


BROKEN = (shapely.errors.GEOSException, ValueError, IndexError, KeyError, ZeroDivisionError)      # what a bad body can raise; anything else is a mistake in this script


def fault(x): return x if isinstance(x, Fault) else Fault(f'fault in the body: {type(x).__name__}, {str(x).splitlines()[0][:120] if str(x) else "no text"}')


def union(tri):
    """Union of triangles in a plane; tri is n × 3 × 2"""
    if not len(tri): return Polygon()
    d = np.abs(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])) if tri.shape[2] == 3 else np.abs((tri[:, 1, 0] - tri[:, 0, 0]) * (tri[:, 2, 1] - tri[:, 0, 1]) - (tri[:, 1, 1] - tri[:, 0, 1]) * (tri[:, 2, 0] - tri[:, 0, 0]))
    tri = tri[d > 1e-8]
    if not len(tri): return Polygon()
    try: return shapely.union_all(shapely.polygons(np.round(tri, 5)), grid_size=1e-5)
    except shapely.errors.GEOSException as x: raise fault(x)


def fill_holes(p): return shapely.union_all([Polygon(q.exterior) for q in parts(p)]) if parts(p) else Polygon()


def no_small_holes(p):
    """Holes under 0.01 m² are no openings: gaps between the triangles, holes for pipes and pins"""
    return shapely.union_all([Polygon(q.exterior, [r for r in q.interiors if Polygon(r).area >= SMALL_HOLE]) for q in parts(p)]) if parts(p) else Polygon()


def parts(p): return [q for q in shapely.get_parts(p) if q.geom_type == 'Polygon' and q.area > 1e-6]


class Shape:
    """Triangles of one element in model axes (x, y, z up)"""
    def __init__(self, g, e):
        tri, mat = [], []
        for c in e['components']:
            for v, f, m in g.mesh(g.nodes[c['id']]['mesh']):
                w = points(v, g.world[c['id']]); w = np.column_stack([w[:, 0], -w[:, 2], w[:, 1]]); f = f.astype(np.int64)
                if np.linalg.det(g.world[c['id']][:3, :3]) < 0: f = f[:, ::-1]
                tri.append(w[f]); mat += [m] * len(f)
        if not sum(map(len, tri)): raise Fault('fault in the body: no faces')
        self.tri = np.concatenate(tri)
        if not np.isfinite(self.tri).all(): raise Fault('fault in the body: a coordinate is not a number')
        self.mat = np.array([-1 if m is None else m for m in mat]); n = np.cross(self.tri[:, 1] - self.tri[:, 0], self.tri[:, 2] - self.tri[:, 0]) / 2; self.vector = n; self.area = np.linalg.norm(n, axis=1); self.normal = n / np.maximum(self.area, 1e-12)[:, None]
        self.low, self.high = self.tri.min((0, 1)), self.tri.max((0, 1))

    @functools.cached_property
    def plan(self): return union(self.tri[:, :, :2])

    @functools.cached_property
    def volume(self): c = (self.low + self.high) / 2; t = self.tri - c; return float(np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6)

    @functools.cached_property
    def closed(self):
        """Every edge has two faces. Else, for faces that meet along part of an edge: the vectors sum to zero and no side is missing."""
        if self.volume <= 0: return False
        _, i = np.unique(np.round(self.tri.reshape(-1, 3), 4), axis=0, return_inverse=True); f = i.reshape(-1, 3); f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
        e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); n = int(i.max()) + 1; a, b = np.unique(e[:, 0] * n + e[:, 1], return_counts=True); c, d = np.unique(e[:, 1] * n + e[:, 0], return_counts=True)
        if len(a) == len(c) and (a == c).all() and (b == d).all(): return True
        if np.linalg.norm(self.vector.sum(0)) > 1e-3 * self.area.sum(): return False
        return all(np.abs(self.vector[:, k]).sum() / 2 > .98 * union(np.delete(self.tri, k, 2)).area for k in range(3))

    @functools.cached_property
    def wall(self):
        """Direction across the wall, and per side the union of its faces seen square on: (normal, [side +, side -])"""
        flat = np.abs(self.normal[:, 2]) < .1; a = np.degrees(np.arctan2(self.normal[flat, 1], self.normal[flat, 0])) % 180; w = self.area[flat]
        if not w.sum(): raise LeaveOut('no upright faces')
        h = np.bincount(np.round(a).astype(int) % 180, w, 180); k = int(np.argmax(h + np.roll(h, 1) + np.roll(h, -1))); near = np.abs((a - k + 90) % 180 - 90) < 2; k = math.radians(k + float(np.average((a[near] - k + 90) % 180 - 90, weights=w[near]))); n = np.array([math.cos(k), math.sin(k), 0])
        across = np.abs(self.normal[flat] @ n)
        along = self.tri[flat] @ np.array([-n[1], n[0], 0]); deep = np.ptp(self.tri[flat] @ n) + .01; end = ((along.max(1) < along.min() + deep) | (along.min(1) > along.max() - deep)) & (np.ptp(along) > 2 * deep)      # a mitred end is no reason; a piece shorter than twice its thickness has no clear sides
        if w[(across > .2) & (across < .98) & ~end].sum() > .05 * w.sum(): raise LeaveOut('curved, splayed or stepped')
        s = np.stack([self.tri @ np.array([-n[1], n[0], 0]), self.tri[:, :, 2]], 2); face = self.normal @ n; sides = [no_small_holes(union(s[face > .9])), no_small_holes(union(s[face < -.9]))]
        if min(x.area for x in sides) < .5 * max(x.area for x in sides): raise LeaveOut('one side is missing or much smaller')
        return n, sides

    @functools.cached_property
    def middle(self):
        """Area of a closed wall in the plane half-way between its two sides. Mitred ends and splayed reveals count with their mean."""
        n, _ = self.wall; face = self.normal @ n; at = self.tri.mean(1) @ n
        def place(k): i = np.nonzero(k)[0]; i = i[np.argsort(at[i])]; w = np.cumsum(self.area[i]); return at[i][np.searchsorted(w, w[-1] / 2)]
        d = self.tri @ n - (place(face > .9) + place(face < -.9)) / 2 - 1.234e-6; s = np.stack([self.tri @ np.array([-n[1], n[0], 0]), self.tri[:, :, 2]], 2); total = 0.
        up = d > 0; cut = up.any(1) & ~up.all(1); d, up, s = d[cut], up[cut], s[cut]; s = s - s.mean((0, 1)) if len(s) else s
        for a, b in ((0, 1), (1, 2), (2, 0)):      # the point where an edge goes up starts the line of its triangle, where it goes down ends it
            i = up[:, a] != up[:, b]; f = d[i, a] / (d[i, a] - d[i, b]); p = s[i, a] + f[:, None] * (s[i, b] - s[i, a]); ends = np.zeros((len(s), 2)); ends[i] = p
            if a == 0: start, stop = np.zeros((len(s), 2)), np.zeros((len(s), 2))
            rise = np.zeros(len(s), bool); rise[i] = up[i, b]; fall = np.zeros(len(s), bool); fall[i] = up[i, a]; start[rise], stop[fall] = ends[rise], ends[fall]
        return abs(float((start[:, 0] * stop[:, 1] - start[:, 1] * stop[:, 0]).sum())) / 2


class Building:
    """The model with its geometry; also what the rule functions of this file get"""
    def __init__(self, bim, glb):
        self.m = Model(bim); self.bim, self.req = bim, self.m.req; self.g = glb if isinstance(glb, Geometry) else Geometry(glb); self.cache = {}; self.left = collections.defaultdict(lambda: collections.defaultdict(list)); self.openings = collections.defaultdict(list)
        self.faults = {}; self.done = set(); self.unclear = set()      # id: reason; (number, id) handled; walls with an opening that has a fault
        for o in self.m.openings:
            try: big = abs(Polygon(o['profile']).area) >= SMALL_HOLE
            except BROKEN as x: self.faults[o['id']] = str(fault(x)); self.unclear.add(o.get('hostId')); continue
            if big: self.openings[o.get('hostId')].append(o)
        self.opening_of = {o['fillingId']: o for o in self.m.openings if o.get('fillingId') and o['id'] not in self.faults}
        self.row = {a['id']: a for a in self.req.attributes if a['type'] == 'Quantity'}

    def shape(self, e):
        if e['id'] not in self.cache:
            try: self.cache[e['id']] = Shape(self.g, e)
            except (Fault, *BROKEN) as x: self.cache[e['id']] = fault(x); self.faults[e['id']] = str(fault(x))
        s = self.cache[e['id']]
        if isinstance(s, Fault): raise s
        return s

    def sound(self, e, plan=True):
        """Has a body, and an outline in plan"""
        try: s = self.shape(e); plan and s.plan; return True
        except (Fault, *BROKEN) as x: self.faults[e['id']] = str(fault(x)); return False

    @contextlib.contextmanager
    def guard(self, x, *nos, body=None):
        """One bad body never stops the run: its id and the reason are kept, its values are left out"""
        try: yield
        except (Fault, *BROKEN) as why:
            self.faults[(body or x)['id']] = str(fault(why))
            for no in nos:
                if (no, x['id']) not in self.done: self.skip(no, x, str(fault(why)))

    def group(self, codes, *nos):
        """The sound elements of these codes; for the others the values nos are left out"""
        out = []
        for e in self.of(*codes):
            if self.sound(e): out.append(e); continue
            for no in nos: self.skip(no, e, self.faults[e['id']])
        return out

    def of(self, *codes): return self.m.parts(*codes)

    def tolerance(self, *elements):
        """(plan, height, confidence, note) of the weakest element"""
        t = [[path(e, 'properties.' + k) for k in ('toleranceHorizontalM', 'toleranceVerticalM')] for e in elements]; ok = all(number(x) for y in t for x in y); c = min((path(e, 'evidence.confidence') or 'low' for e in elements), key=lambda x: ORDER.index(x) if x in ORDER else 0, default='low')
        return max((y[0] if number(y[0]) else .5 for y in t), default=.5), max((y[1] if number(y[1]) else .5 for y in t), default=.5), c if ok and c in ORDER else 'low', '' if ok else '; tolerance of the parts not known, 0.50 m taken'

    def put(self, no, x, value, method, elements=(), percent=None, suffix='', confidence=None):
        """Write one value into the object x of the BIM data, rounded as the rule says"""
        a = self.row[no]; name = a['key'].rpartition('.')[2].replace('*', suffix); step = float(m[1]) if (m := re.search(r'Round to ([\d.]+)', a['rule'])) else 1; *_, conf, note = self.tolerance(*elements) if elements else (0, 0, confidence or 'medium', '')
        v = round(round(value / step) * step, 6); self.done.add((no, x['id']))
        if a['allowed']['kind'] == 'range' and a['allowed']['open'] and v <= a['allowed']['least']: self.skip(no, x, 'too small to state'); return
        x.setdefault('quantities', {})[name] = dict(value=v, unit=UNITS[a['unit']], method=method + note, source=f'Calculated from the model {self.bim.get("modelId")}', confidence=confidence or conf, ruleVersion=self.req.version, tolerancePercent=min(100., max(0. if no == 'Q32' else 1., math.ceil(10 * (percent or 0)) / 10)))

    def skip(self, no, x, why):
        self.left[no][why].append(x['id']); self.done.add((no, x['id'])); have = x.get('quantities') or {}; name = self.row[no]['key'].rpartition('.')[2]
        for k in [k for k, v in have.items() if (k == name or '*' in name and k.startswith(name.rstrip('*'))) and str((v or {}).get('source', '')).startswith('Calculated from the model')]: del have[k]      # left from an earlier run

    # ---- storeys
    def standing(self, s, *codes): return [e for e in self.of(*codes) if e.get('primaryStorey') == s['id'] or s['id'] in (e.get('storeyRefs') or ())]

    @functools.cached_property
    def outlines(self):
        """Outer edge of the exterior walls per storey, or the reason why there is none"""
        out = {}
        for s in self.m.storeys:
            if s['id'] == 'site': continue
            walls = self.standing(s, 'E02', 'E10', 'E11'); rooms = [Polygon(r['polygon']).buffer(0) for r in self.m.rooms if r.get('storeyId') == s['id'] and r.get('kind') == 'room' and r.get('polygon')]
            if not walls: out[s['id']] = 'no exterior walls'; continue
            if bad := [e['id'] for e in walls if not self.sound(e)]: out[s['id']] = 'an exterior wall, window or door has a fault: ' + ', '.join(bad[:3]); continue
            p = shapely.union_all([self.shape(e).plan for e in walls]).buffer(.05, join_style='mitre').buffer(-.05, join_style='mitre'); p = fill_holes(p); inner = shapely.union_all(rooms) if rooms else Polygon()
            if not rooms: out[s['id']] = 'no rooms to test the outline'
            elif inner.intersection(p).area < .97 * inner.area: out[s['id']] = 'the exterior walls do not close around the rooms'
            else: out[s['id']] = p
        return out

    def outline(self, s):
        p = self.outlines.get(s['id'], 'no outline')
        if isinstance(p, str): raise LeaveOut(p)
        return p


def side_percent(t, u, l, h): return 100 * math.hypot(t * math.sqrt(2) / max(l, .01), u * math.sqrt(2) / max(h, .01))


# ---------------------------------------------------------------- elements
def walls(b):
    for e in b.of(*WALLS):
        with b.guard(e, 'Q01', 'Q02', 'Q03', 'Q04'):
            s = b.shape(e); t, u, *_ = b.tolerance(e); thick = path(e, 'properties.thickness'); tt = path(e, 'properties.thicknessToleranceM'); extra = (tt if number(tt) else .03) / thick if number(thick) and thick > 0 else .1
            try: n, sides = s.wall
            except Fault: raise
            except LeaveOut as x:
                for q in ('Q01', 'Q02', 'Q03', 'Q04'): b.skip(q, e, str(x))
                continue
            box = [p.bounds for p in sides]; length = sum(q[2] - q[0] for q in box) / 2; high = max(q[3] for q in box) - min(q[1] for q in box); net = sum(p.area for p in sides) / 2; pc = side_percent(t, u, length, high)
            b.put('Q01', e, length, 'Mean length of both sides', [e], 100 * t * math.sqrt(2) / max(length, .01)); b.put('Q03', e, net, 'Outermost faces of both sides seen square on, mean', [e], pc); mine = b.openings.get(e['id']); full = sum(fill_holes(p).area for p in sides) / 2; rect = sum((q[2] - q[0]) * (q[3] - q[1]) for q in box) / 2
            if e['id'] in b.unclear: b.skip('Q02', e, 'an opening of this wall has a fault')
            elif mine: b.put('Q02', e, net + sum(abs(Polygon(o['profile']).area) for o in mine), 'Net area plus the openings named for this wall', [e], pc)
            elif full > .995 * rect: b.put('Q02', e, full, 'Outline of both sides, mean', [e], pc)
            else: b.skip('Q02', e, 'the outline is not a rectangle, and no opening names this wall')
            if s.closed: b.put('Q04', e, s.volume, 'Volume of the closed body', [e], 100 * math.hypot(pc / 100, extra))
            else: b.skip('Q04', e, 'body is not closed')


def bodies(b):
    for e in b.of(*SLABS):
        with b.guard(e, 'Q10', 'Q11'):
            s = b.shape(e); t, u, *_ = b.tolerance(e); a = s.plan.area
            if a < .01: b.skip('Q10', e, 'no area in plan'); b.skip('Q11', e, 'no area in plan'); continue
            pc = 100 * t * s.plan.length / 2 / a
            if b.req.covers(['E06.3'], code_of(e)): b.put('Q10', e, a, 'Vault: outline in plan', [e], pc)
            else: b.put('Q10', e, a, 'Outline of the body in plan', [e], pc)
            thick = path(e, 'properties.thickness'); tt = path(e, 'properties.thicknessToleranceM')
            if s.closed: b.put('Q11', e, s.volume, 'Volume of the closed body', [e], math.hypot(pc, 100 * (tt if number(tt) else u) / (thick if number(thick) and thick > 0 else s.volume / a)))
            else: b.skip('Q11', e, 'body is not closed')
    for e in b.of('E04', 'E05'):
        with b.guard(e, *(['Q12'] if b.req.covers(['E05'], code_of(e)) else []), 'Q13'):
            s = b.shape(e); t, u, *_ = b.tolerance(e); v = s.tri.reshape(-1, 3); c = v - v.mean(0); axes = np.linalg.svd(c, full_matrices=False)[2] if len(c) < 60000 else np.linalg.eigh(c.T @ c)[1].T[::-1]; size = [float(np.ptp(v @ k)) for k in axes]
            if b.req.covers(['E05'], code_of(e)):
                if size[0] < 2 * max(size[1:]): b.skip('Q12', e, 'no clear axis')
                else: b.put('Q12', e, size[0], 'Extent along the longest axis', [e], 100 * t * math.sqrt(2) / size[0])
            if s.closed: b.put('Q13', e, s.volume, 'Volume of the closed body', [e], 100 * 2 * .02 / max(min(size), .04))
            else: b.skip('Q13', e, 'body is not closed')
    for e in b.of('E20.1', 'E20.2', 'E22', 'E32'):
        with b.guard(e, 'Q14'):
            s = b.shape(e); t = b.tolerance(e)[0]; b.put('Q14', e, s.plan.area, 'Outline in plan', [e], 100 * t * s.plan.length / 2 / max(s.plan.area, .1))


def top_surfaces(b, group, no, step, hide, method, projected=None):
    """Highest surface per cell in plan. A cell hidden by another part of the group less than 0.5 m above it counts once, for the upper one."""
    if not group: return
    shapes = [b.shape(e) for e in group]; lo = np.floor(np.min([s.low[:2] for s in shapes], 0) / step) * step; size = np.ceil((np.max([s.high[:2] for s in shapes], 0) - lo) / step).astype(int) + 1; cells = []
    for s in shapes:
        a = np.floor((s.low[:2] - lo) / step).astype(int); n = np.ceil((s.high[:2] - lo) / step).astype(int) - a + 1; z = np.full(n, -np.inf); f = np.zeros(n)
        for t, k in zip(s.tri, s.normal):
            if k[2] < .05: continue
            i0 = np.maximum(np.ceil((t[:, :2].min(0) - lo) / step - .5).astype(int) - a, 0); i1 = np.minimum(np.floor((t[:, :2].max(0) - lo) / step - .5).astype(int) - a, n - 1)
            if (i1 < i0).any(): continue
            x = lo[0] + (np.arange(i0[0], i1[0] + 1) + a[0] + .5) * step; y = lo[1] + (np.arange(i0[1], i1[1] + 1) + a[1] + .5) * step; X, Y = np.meshgrid(x, y, indexing='ij'); inside = np.ones(X.shape, bool)
            for p, q in ((0, 1), (1, 2), (2, 0)): inside &= (t[q, 0] - t[p, 0]) * (Y - t[p, 1]) - (t[q, 1] - t[p, 1]) * (X - t[p, 0]) >= 0
            Z = t[0, 2] - (k[0] * (X - t[0, 0]) + k[1] * (Y - t[0, 1])) / k[2]; box = (slice(i0[0], i1[0] + 1), slice(i0[1], i1[1] + 1)); up = inside & (Z > z[box]); z[box] = np.where(up, Z, z[box]); f[box] = np.where(up, 1 / k[2], f[box])
        cells.append((a, z, f))
    for i, (e, s, (a, z, f)) in enumerate(zip(group, shapes, cells)):
        keep = np.isfinite(z)
        for j, (c, w, _) in enumerate(cells):
            p, q = np.maximum(a, c), np.minimum(a + z.shape, np.array(c) + w.shape)
            if i == j or (q <= p).any(): continue
            A, B = (tuple(slice(p[k] - a[k], q[k] - a[k]) for k in (0, 1)), tuple(slice(p[k] - c[k], q[k] - c[k]) for k in (0, 1))); d = w[B] - z[A]; keep[A] &= ~((d > 1e-6) & (d <= .5) | (np.abs(d) <= 1e-6) & (j < i))
        for h in hide:
            if not h[0].intersects(s.plan) or h[1] < s.low[2]: continue
            i0, i1 = np.nonzero(keep); inside = shapely.contains_xy(h[0], lo[0] + (i0 + a[0] + .5) * step, lo[1] + (i1 + a[1] + .5) * step) & (z[i0, i1] < h[1] + .3); keep[i0[inside], i1[inside]] = False
        value = float(f[keep].sum() * step * step); t = b.tolerance(e)[0]; plan = fill_holes(s.plan); pc = 100 * t * plan.length / 2 / max(plan.area, .1) + 100 * step * step / max(value, .1)
        if value < 20 * step * step: b.skip(no, e, 'hidden by other parts or too small')
        else: b.put(no, e, value, method, [e], pc)
        if projected: b.put(projected, e, plan.area, 'Outline in plan, openings not deducted', [e], pc)


def surfaces(b):
    hide = [(b.shape(e).plan, float(b.shape(e).high[2])) for e in b.group(['E08', 'E09'])]; top_surfaces(b, b.group(['E07'], 'Q08', 'Q09'), 'Q08', .05, hide, 'Highest surface in its slope, grid of 0.05 m; skylights and chimneys deducted', 'Q09')
    walls_ = [(b.shape(e).plan, float(b.shape(e).high[2])) for e in b.group(['E31'])]; ground = walls_ + [(p, math.inf) for s in b.m.storeys if s.get('levelNumber') == '00' and not isinstance(p := b.outlines.get(s['id'], ''), str)]; top_surfaces(b, b.group(['E30', 'E36'], 'Q31'), 'Q31', .1, ground, 'Highest surface, grid of 0.10 m; buildings and walls deducted' if ground else 'Highest surface, grid of 0.10 m')
    done = collections.defaultdict(list)
    for e in sorted(b.group(['E17'], 'Q17'), key=lambda e: -b.shape(e).plan.area):
        with b.guard(e, 'Q17'):
            s = b.shape(e); up = s.normal[:, 2] > .5; p = union(s.tri[up][:, :, :2])
            for q, z in done[e['primaryStorey']]:
                if abs(z - s.high[2]) < .05 and q.intersects(p): p = p.difference(q)
            done[e['primaryStorey']].append((p, s.high[2])); t = b.tolerance(e)[0]
            if p.area < .05: b.skip('Q17', e, 'lies inside another floor finish')
            else: b.put('Q17', e, p.area, 'Upper face in plan; overlaps with a larger finish counted there', [e], 100 * t * p.length / 2 / p.area)
    for e in b.of('E18.1', 'E19.1'): b.skip('Q17', e, 'only floor finishes are reliable; ceilings and linings are drawn in parts')


# ---------------------------------------------------------------- openings and types
def is_glass(b, i):
    if i < 0: return False
    m = b.g.document['materials'][i]; return bool(re.search(r'glass|glas\b|glazing|verglasung', m.get('name', ''), re.I)) or 'KHR_materials_transmission' in m.get('extensions', {})


def openings_and_types(b):
    for o in b.m.openings:
        with b.guard(o, 'Q05'):
            host = b.m.element.get(o.get('hostId')); a = Polygon(o['profile'])
            if a.area < SMALL_HOLE: b.skip('Q05', o, 'under 0.01 m²'); continue
            b.put('Q05', o, a.area, 'Outline of the opening', [host] if host else (), 100 * .03 * a.length / 2 / max(a.area, .01))
    n = collections.Counter(e['typeId'] for e in b.of(*b.row['Q32']['applies']['codes']))
    first = {}; b.glazed = set()
    for e in b.of(*b.row['Q16']['applies']['codes']): first.setdefault(e['typeId'], e)
    for t in b.m.types:
        if n[t['id']]: b.put('Q32', t, n[t['id']], 'Elements of this type counted', confidence='high')
        e = first.get(t['id'])
        if not e: continue
        with b.guard(t, 'Q16', body=e): glass_share(b, t, e)


def glass_share(b, t, e):
    s = b.shape(e); glass = np.array([is_glass(b, i) for i in s.mat]); o = b.opening_of.get(e['id']); w, h = path(e, 'properties.overallWidth'), path(e, 'properties.overallHeight'); whole = abs(Polygon(o['profile']).area) if o else w * h if number(w) and number(h) else 0
    if not glass.any(): b.skip('Q16', t, 'no glass material'); return
    if not whole: b.skip('Q16', t, 'size of the opening not known'); return
    n0 = s.normal[glass][np.argmax(s.area[glass])]; u = np.cross(n0, [0, 0, 1.]) if abs(n0[2]) < .9 else np.array([1., 0, 0]); u /= np.linalg.norm(u); v = np.cross(n0, u); share = union(np.stack([s.tri[glass] @ u, s.tri[glass] @ v], 2)).area / whole
    if not .05 <= share <= .95: b.skip('Q16', t, 'glass and opening do not fit together')
    else: b.put('Q16', t, share, 'Glass seen square on, divided by the opening', [e], 10); b.glazed.add(t['id'])


# ---------------------------------------------------------------- rooms, storeys, buildings
def rooms(b):
    doors = collections.defaultdict(list)
    for e in b.of('E11', 'E15'):
        for r in e.get('roomIds') or (): doors[r].append(e)
    for r in b.m.rooms:
        if r.get('kind') != 'room': continue
        with b.guard(r, 'Q23', 'Q20'): room(b, r, doors)


def room(b, r, doors):
    a, h, q, s = r.get('netFloorArea'), r.get('clearHeight'), r.get('polygon'), r.get('sides')
    if not number(a) or not number(h) or r.get('ceilingShape') != 'flat': b.skip('Q23', r, 'only for a flat ceiling with area and clear height')
    else: b.put('Q23', r, a * h, 'Room area × clear height', percent=5)
    if not q or not s or len(several(s)) != len(q): b.skip('Q20', r, 'the sides of the outline are not marked'); return
    wide = [path(e, 'properties.overallWidth') for e in doors[r['id']]]
    if not all(map(number, wide)): b.skip('Q20', r, 'width of a door not known'); return
    total = sum(math.dist(p, n) for p, n, w in zip(q, q[1:] + q[:1], several(s)) if w != 'open') + sum(Polygon(x).length for x in r.get('holes') or ()) - sum(wide); b.put('Q20', r, total, 'Sides of the outline that are not open, minus doors, plus free bodies', percent=3)


def storeys_and_buildings(b):
    theta = path(b.bim, 'project.rotationDeg'); theta = theta if number(theta) and not b.m.local else None
    for h in b.m.buildings:
        rows = [s for s in b.m.storeys if s['id'] != 'site' and s.get('buildingId', b.m.first) == h['id']]; total = 0; whole = bool(rows)
        for s in rows:
            up = b.m.above(s); mine = [r for r in b.m.rooms if r.get('storeyId') == s['id']]; living = [r for r in mine if r.get('kind') == 'room']; have = [r for r in living if number(r.get('netFloorArea'))]
            if up: b.put('Q24', s, up['elevation'] - s['elevation'], 'Difference of the floor levels', percent=2)
            else: b.skip('Q24', s, 'no storey above')
            if living and len(have) == len(living): b.put('Q26', s, sum(r['netFloorArea'] for r in have), f'Sum of the room areas, covers {len(have)} of {len(living)} rooms', percent=5)
            else: b.skip('Q26', s, 'rooms or room areas are missing')
            try:
                p = b.outline(s); void = [Polygon(r['polygon']).buffer(0) for r in mine if r.get('kind') in ('void', 'outdoor') and r.get('polygon')]; q = p.difference(shapely.union_all(void)) if void else p; parts_ = b.standing(s, 'E02'); t = b.tolerance(*parts_)[0]
                b.put('Q25', s, q.area, 'Inside the outer edge of the exterior walls', parts_, 100 * t * p.length / 2 / p.area); total += s['quantities']['grossFloorArea']['value']
                if s.get('levelNumber') == '00': b.put('Q28', h, p.area, 'Outer edge of the exterior walls of the ground floor', parts_, 100 * t * p.length / 2 / p.area)
            except (LeaveOut, *BROKEN) as x:
                whole = False
                if ('Q25', s['id']) not in b.done: b.skip('Q25', s, str(x) if isinstance(x, LeaveOut) else str(fault(x)))
        if whole: b.put('Q27', h, total, 'Sum of the storeys: ' + ', '.join(f'{s["name"]} {s["quantities"]["grossFloorArea"]["value"]:g}' for s in rows), percent=max(s['quantities']['grossFloorArea']['tolerancePercent'] for s in rows))
        else: b.skip('Q27', h, 'the floor area of a storey is missing')
        if 'footprintArea' not in h.get('quantities', {}): b.skip('Q28', h, 'no outline of the ground floor (level 00)')
        out = [r for r in b.m.rooms if r.get('kind') == 'outdoor' and r.get('storeyId') in {s['id'] for s in rows}]
        if out and all(number(r.get('netFloorArea')) for r in out): b.put('Q30', h, sum(r['netFloorArea'] for r in out), f'Sum of {len(out)} rooms of kind outdoor', percent=5)
        else: b.skip('Q30', h, 'no outdoor areas are marked' if not out else 'an outdoor area has no area')
        facade(b, h, rows, theta)


def lets_light(b, e): return b.req.covers(['E10'], code_of(e)) or e['typeId'] in b.glazed


def facade(b, h, rows, theta):
    try:
        if theta is None: raise LeaveOut('map north is not known')
        area, open_, whole, used = collections.Counter(), collections.Counter(), collections.Counter(), []; linked = True; above = [s for s in rows if re.fullmatch(r'\d{2}', str(s.get('levelNumber', '')))]
        if not above: raise LeaveOut('no storeys above terrain')
        for s in above:
            p = b.outline(s).buffer(.02)
            for e in b.of('E02'):
                if e.get('primaryStorey') != s['id']: continue
                f = b.shape(e); n, sides = f.wall; c = (f.low + f.high)[:2] / 2; reach = [not p.contains(shapely.Point(c + k * n[:2] * (abs(np.dot(f.high[:2] - f.low[:2], np.abs(n[:2]))) / 2 + .3))) for k in (1, -1)]
                if reach[0] == reach[1]: raise LeaveOut('the outer side of a wall is not clear')
                k = 0 if reach[0] else 1; v = n[:2] * (1 if k == 0 else -1); turn = math.radians(theta); east, north = v[0] * math.cos(turn) - v[1] * math.sin(turn), v[0] * math.sin(turn) + v[1] * math.cos(turn); d = DIRECTIONS[round(math.degrees(math.atan2(east, north)) / 45) % 8]; area[d] += sides[k].area; used.append(e)
                size = lambda x: abs(Polygon(x['profile']).area); mine = b.openings.get(e['id'], ()); whole[d] += sum(map(size, mine)); open_[d] += sum(size(x) for x in mine if x.get('fillingId') and lets_light(b, b.m.element[x['fillingId']]))
                if e['id'] in b.unclear or not b.openings.get(e['id']) and any(q.interiors for y in sides for q in parts(y)): linked = False
        if not used: raise LeaveOut('no exterior walls')
        for d, v in area.items(): b.put('Q06', h, v, 'Outer faces of the exterior walls, ground floor and above', used, 10, d)
        if not linked: raise LeaveOut('Q07')
        for d, v in area.items(): b.put('Q07', h, open_[d] / (v + whole[d]) if v + whole[d] else 0, 'Openings of windows and of doors with glass, divided by facade plus all openings', used, 10, d)
    except (LeaveOut, *BROKEN) as x:
        x = x if isinstance(x, LeaveOut) else fault(x)
        if str(x) != 'Q07': b.skip('Q06', h, str(x))
        b.skip('Q07', h, 'openings do not name their walls' if str(x) == 'Q07' else str(x))


def calculate(bim, glb):
    """Adds the quantities to bim (in place) and returns the report: numbers, and what was left out and why"""
    b = Building(bim, glb); walls(b); bodies(b); surfaces(b); openings_and_types(b); rooms(b); storeys_and_buildings(b); count = collections.Counter()
    for no, why in NEVER.items():
        for label, x in b.m.items(b.row[no]):
            if b.req.value(b.row[no], x) is None: b.skip(no, x, why)
    for no, a in b.row.items():
        for label, x in b.m.items(a): count[no] += b.req.value(a, x) is not None
    # what is left out is listed in the object itself, so that the check and the reader see it
    for no, reasons in b.left.items():
        for ids in reasons.values():
            root, _ = b.req.split_key(b.row[no]); pool_ = {x['id']: x for x in getattr(b.m, root)}
            for i in ids:
                x = pool_[i]; home, key = (x.setdefault('properties', {}), 'unknownValues') if root == 'elements' else (x, 'unknownValues')
                if root != 'openings': have = several(home[key]) if home.get(key) else []; home[key] = ', '.join(dict.fromkeys([*have, no]))
    return dict(ruleVersion=b.req.version, calculated={no: count[no] for no in b.row if count[no]}, leftOut={no: {why: dict(count=len(i), examples=i[:5]) for why, i in r.items()} for no, r in sorted(b.left.items())}, faults=b.faults), b


# ---------------------------------------------------------------- rules
def floor_levels(b):
    out = []
    for e in b.group(['E17']):
        s = b.m.storey.get(e.get('primaryStorey'))
        if s and s['id'] != 'site' and abs(d := b.shape(e).high[2] - s['elevation']) > .02: out.append(f'{e["id"]}: {d:+.3f} m')
    return out


def rooms_covered(b):
    out = []
    for name, codes in (('floor finish', ('E17',)), ('ceiling', ('E18.1', 'E06.3'))):
        for s in b.m.storeys:
            mine = [r for r in b.m.rooms if r.get('storeyId') == s['id'] and r.get('kind') == 'room' and r.get('polygon')]
            if not mine: continue
            cover = shapely.union_all([b.shape(e).plan for e in b.standing(s, *codes) if b.sound(e)] or [Polygon()])
            for r in mine:
                p = Polygon(r['polygon'], r.get('holes')).buffer(0); share = cover.intersection(p).area / max(p.area, .01)
                if share < .97: out.append(f'{r["id"]}: {name} covers {share:.0%}')
    if not any(r.get('polygon') for r in b.m.rooms): raise NotTested('no room outlines')
    return out


def storey_balance(b):
    out = []; tested = 0
    for s in b.m.storeys:
        p = b.outlines.get(s['id'])
        if p is None or isinstance(p, str) or not all(b.sound(e) for e in b.standing(s, 'E02', 'E03', 'E04', 'E20', 'E23')): continue
        tested += 1; full = [Polygon(r['polygon']).buffer(0) for r in b.m.rooms if r.get('storeyId') == s['id'] and r.get('polygon')] + [b.shape(e).plan for e in b.standing(s, 'E02', 'E03', 'E04', 'E20', 'E23')]; a = shapely.union_all(full).intersection(p).area
        if abs(a - p.area) > .03 * p.area: out.append(f'{s["id"]}: rooms and walls {a:.1f} m², floor area {p.area:.1f} m²')
    if not tested: raise NotTested('no storey with a closed outline')
    return out


def closed_bodies(b):
    out = []
    for e in b.of('E01', 'E02', 'E03', 'E04', 'E06', 'E07', 'E20'):
        try:
            if not b.shape(e).closed: out.append(f'{e["id"]}: ' + ('volume is not above zero' if b.shape(e).volume <= 0 else 'not closed'))
        except (Fault, *BROKEN) as x: b.faults[e['id']] = str(fault(x)); out.append(f'{e["id"]}: {fault(x)}')
    return out


def volume_fits(b):
    out = []
    for e in b.of('E02', 'E03', 'E06.1', 'E06.2'):
        t = path(e, 'properties.thickness')
        if not number(t): continue
        try:
            s = b.shape(e)
            if not s.closed: continue
            a = s.plan.area if e['ifcClass'] == 'IfcSlab' else s.middle
        except (LeaveOut, *BROKEN): continue      # closed_bodies reports a fault
        if abs(s.volume - a * t) > .05 * a * t: out.append(f'{e["id"]}: volume {s.volume:.2f} m³, area × thickness {a * t:.2f} m³; thickness stated {t:.2f} m, of the body {s.volume / max(a, 1e-9):.2f} m')
    return out


def double_bodies(b):
    seen = collections.defaultdict(list)
    for e in b.m.elements:
        if not b.sound(e, plan=False): continue
        s = b.shape(e); seen[(*np.round(s.low, 3), *np.round(s.high, 3), len(s.tri))].append(e['id'])
    return [' = '.join(v) for v in seen.values() if len(v) > 1]


def closed_leaves(b):
    """A door between two visitor rooms with the role "door" is solid in Walk. Right only when the leaf stands open, so that 0.50 m stay free."""
    visit = {r['id'] for r in b.m.rooms if r.get('public') is True and r.get('kind') == 'room'}; out = []
    if not any('viewer_role' in (n.get('extras') or {}) for n in b.g.nodes.values()): raise NotTested('the file has no viewer roles')
    for e in b.of('E15'):
        solid = [c for c in e['components'] if path(b.g.nodes.get(c['id']) or {}, 'extras.viewer_role') == 'door']
        if len(visit & set(e.get('roomIds') or ())) < 2 or not solid: continue
        o = b.opening_of.get(e['id'])
        try: free = clear_width(Shape(b.g, dict(e, components=solid)), o) if o else 0
        except (Fault, *BROKEN) as x: b.faults[e['id']] = str(fault(x)); continue
        if free < .5: out.append(f'{e["id"]}: role "door" closes the way in Walk' + ('' if o else ' (no opening in the data, so an open leaf cannot be seen)'))
    return out


def in_opening(s, o):
    """Triangles in the axes of an opening: across, up, depth"""
    m = np.array(o['rootMatrix'], float).reshape(4, 4).T; w = s.tri.reshape(-1, 3); return (np.column_stack([w[:, 0], w[:, 2], -w[:, 1], np.ones(len(w))]) @ np.linalg.inv(m).T)[:, :3].reshape(-1, 3, 3)


def crossed_openings(b):
    """Moulding, skirting or band that runs into the clear field of a door or window: over half its width or height, 0.10 m inside its edge"""
    out = []; part = [e for e in b.of('E14.1', 'E18.2', 'E19.2', 'E19.3') if b.sound(e, plan=False)]
    if not any(o.get('fillingId') for o in b.m.openings): raise NotTested('no openings of doors and windows in the data')
    if not part: return out
    low, high = (np.array([getattr(b.shape(e), k) for e in part]) for k in ('low', 'high'))
    for o in b.m.openings:
        f = b.m.element.get(o.get('fillingId'))
        if o['id'] in b.faults or not f or not b.req.covers(['E10', 'E11', 'E15'], code_of(f)): continue
        q = Polygon(o['profile']).buffer(0).buffer(-.1, join_style='mitre')
        if q.is_empty: continue
        x0, y0, x1, y1 = q.bounds; d = o.get('depth') or 0; m = np.array(o['rootMatrix'], float).reshape(4, 4).T; box = np.array([m @ [x, y, z, 1] for x in (x0, x1) for y in (y0, y1) for z in (-d - .3, d + .3)])[:, [0, 2, 1]] * [1, -1, 1]
        for i in np.nonzero((low <= box.max(0)).all(1) & (high >= box.min(0)).all(1))[0]:
            try:
                t = in_opening(b.shape(part[i]), o); near = t[(t[:, :, 2].max(1) > -d - .3) & (t[:, :, 2].min(1) < d + .3)]; cut = union(near[:, :, :2]).intersection(q)
                if cut.area > .005 and (cut.bounds[2] - cut.bounds[0] > .5 * (x1 - x0) or cut.bounds[3] - cut.bounds[1] > .5 * (y1 - y0)): out.append(f'{part[i]["id"]}: crosses {f["id"]}, {cut.area:.2f} m² of it')
            except (Fault, *BROKEN) as x: b.faults[part[i]['id']] = str(fault(x))
    return out


def clear_width(s, o):
    """Widest free piece of an opening, 1 m above its lower edge"""
    p = in_opening(s, o)[:, :, :2]; q = np.array(o['profile'], float); lo, hi = q.min(0), q.max(0); y = lo[1] + min(1., (hi[1] - lo[1]) / 2)
    shut = union(p).buffer(.01).intersection(shapely.box(lo[0], y - .02, hi[0], y + .02)); at, best = lo[0], 0.
    for a, z in sorted((k.bounds[0], k.bounds[2]) for k in shapely.get_parts(shut) if not k.is_empty): best = max(best, a - at); at = max(at, z)
    return max(best, hi[0] - at)


def show_faults(b):
    if b.faults: print(f'Bodies with a fault, left out: {len(b.faults)}')
    for i, why in b.faults.items(): print(f'  {i}: {why}')


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('bim'); p.add_argument('glb'); p.add_argument('--out'); p.add_argument('--report'); p.add_argument('--check', action='store_true'); a = p.parse_args(); bim = json.loads(pathlib.Path(a.bim).read_text(encoding='utf-8'))
    if not isinstance(bim.get('project'), dict): print(f'Older model: {bim.get("modelId")} has no element codes; no quantities are calculated.'); return 2
    if a.check: b = Building(bim, a.glb); bad = show(run(b.req.rules, 'quantities', globals(), b)); show_faults(b); return 1 if bad else 0
    if not a.out: p.error('--out or --check is needed')
    rep, b = calculate(bim, a.glb); pathlib.Path(a.out).write_text(json.dumps(bim, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    if a.report: pathlib.Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')
    print('Calculated: ' + ', '.join(f'{k} {v}' for k, v in rep['calculated'].items()))
    for no, r in rep['leftOut'].items():
        for why, x in r.items(): print(f'Left out: {no} for {x["count"]}: {why}')
    show_faults(b)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
