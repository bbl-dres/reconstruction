"""Dollhouse: which upright parts belong to the outer walls. Not the name of a part decides but what lies on its two sides.

For every storey a plan of small squares says where rooms are, where the open air is, and what is neither (walls). A square of a wall belongs to the envelope when a straight line through it meets a room on one side and the open air on the other (`plan_of`).
A part goes with the outer walls when most of its upright faces stand in such squares, or line them on the inner side (`share`). A wall with rooms on both sides stays. Used by hanging.py."""
import numpy as np
from scipy import ndimage

CELL = .08                                                                  # m: size of a square
DEEP = 2.6                                                                  # m: longest way through an outer wall, with its niches and linings
LINED = .40                                                                 # m: how far a lining or window frame may stand in front of the wall it belongs to
INNER = .6                                                                  # where the way from one room to another is shorter than this share of the way from room to open air, an inner wall ends at the outer one
OUT = .55                                                                   # share of the upright faces from which a part goes with the outer walls
IN = .35                                                                    # share below which an inner part that was hidden with them comes back: an inner wall whose end stands in the outer one has up to a third
BACKS = .75                                                                 # m: a tall piece of furniture within this distance of an outer wall shows the viewer only its back
TALL = {'cabinet', 'shelving', 'furniture', 'curtain', 'fireplace'}         # goes with the outer wall when it stands along it and is higher than HIGH
HIGH = 1.6                                                                  # m above the floor
STAIRS = {'stair', 'landing'}
LEVEL = {'slab', 'landing', 'floor-finish', 'stair', 'foundation', 'roof', 'ceiling', 'vault', 'skylight'}      # level parts: the floors and the ceilings have rules of their own
STANDS = {'furniture', 'chair', 'table', 'bench', 'desk', 'cabinet', 'shelving', 'sculpture', 'light-fixture', 'plant', 'balustrade', 'lift', 'painting', 'curtain', 'sign-or-clock'}      # stands in a room or hangs on a wall: hanging.py looks at what carries it
SEEN = {'sculpture', 'sign-or-clock', 'painting', 'furniture', 'chair', 'table', 'bench', 'desk', 'cabinet', 'shelving', 'plant'}      # what a room is looked at for: shown at any height, as long as something shown carries it


def cut(tri, h):
    """Lines in which the level plane y = h cuts the triangles: (n, 2, 2), x and z."""
    t = tri[(tri[:, :, 1].min(1) < h) & (tri[:, :, 1].max(1) > h)]
    if not len(t): return np.zeros((0, 2, 2))
    d = t[:, :, 1] - h; d = np.where(d == 0, 1e-9, d); alone = np.where((d > 0).sum(1) == 1, np.argmax(d > 0, 1), np.argmax(d < 0, 1)); r = np.arange(len(t)); out = []
    for k in (1, 2): o = (alone + k) % 3; f = (d[r, alone] / (d[r, alone] - d[r, o]))[:, None]; out.append((t[r, alone] * (1 - f) + t[r, o] * f)[:, [0, 2]])
    return np.stack(out, 1)


class Plan:
    def __init__(s, lo, hi): s.lo = np.asarray(lo) - 3 * DEEP; s.n = np.ceil((np.asarray(hi) + 3 * DEEP - s.lo) / CELL).astype(int) + 1; s.size = (int(s.n[1]), int(s.n[0]))
    def at(s, p): q = np.clip(((np.asarray(p) - s.lo) / CELL).astype(int), 0, s.n - 1); return q[..., 1], q[..., 0]
    def lines(s, L):
        m = np.zeros(s.size, bool)
        if len(L): k = np.maximum(np.ceil(np.linalg.norm(L[:, 1] - L[:, 0], axis=1) / (CELL * .5)).astype(int), 1) + 1; r = np.repeat(np.arange(len(L)), k); f = (np.arange(len(r)) - np.repeat(np.cumsum(k) - k, k)) / (k[r] - 1); m[s.at(L[r, 0] + (L[r, 1] - L[r, 0]) * f[:, None])] = True
        return m
    def fill(s, rings, holes=True):
        from PIL import Image, ImageDraw
        I = Image.new('1', (s.size[1], s.size[0])); D = ImageDraw.Draw(I)
        for k, R in enumerate(rings): D.polygon([tuple(p) for p in ((np.asarray(R) - s.lo) / CELL)], fill=k == 0 or not holes, outline=1 if not holes else None)
        return np.array(I)


def first(kind, cells, dx, dy, steps):
    """For every cell of the list what is met first on the way (dx, dy): the number of a room, -1 = open air, 0 = neither; and the number of steps."""
    w = kind.shape[1]; flat = kind.ravel(); out = np.zeros(len(cells), kind.dtype); way = np.zeros(len(cells), 'i2'); left = np.arange(len(cells))
    for k in range(1, steps + 1):
        m = flat[np.clip(cells[left] + round(dy * k) * w + round(dx * k), 0, flat.size - 1)]; hit = m != 0; out[left[hit]] = m[hit]; way[left[hit]] = k; left = left[~hit]
    return out, way


def plan_of(bodies, rooms, floor, top):
    """(Plan, envelope squares, rooms, open air) of one storey. rooms = outlines (rings of x, z); bodies = all bodies of the building that reach into the storey."""
    lo = np.min([b['lo'][[0, 2]] for b in bodies], 0); hi = np.max([b['hi'][[0, 2]] for b in bodies], 0); P = Plan(lo, hi); which = np.zeros(P.size, 'i2'); wall = np.zeros(P.size, bool)
    for k, r in enumerate(rooms): which[P.fill(r)] = k + 1
    for b in bodies:
        if b['category'] in STAIRS and b.get('inside') and b['hi'][1] > floor + .2 and b['lo'][1] < top - .5:
            n = np.cross(b['tri'][:, 1] - b['tri'][:, 0], b['tri'][:, 2] - b['tri'][:, 0])
            which[P.fill(b['tri'][n[:, 1] > .5 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)][:, :, [0, 2]], holes=False) & (which == 0)] = len(rooms) + 1
    for h in (floor + .35, floor + 1.2, floor + 2.0): wall |= P.lines(np.concatenate([cut(b['tri'], h) for b in bodies if b['lo'][1] < h < b['hi'][1]] or [np.zeros((0, 2, 2))]))
    room = which > 0; lab, _ = ndimage.label(~(wall | room)); out = lab == lab[0, 0]; kind = np.where(out, -1, which); near = ndimage.distance_transform_edt(~room) * CELL <= DEEP; cells = np.nonzero((near & (kind == 0)).ravel())[0]; E = np.zeros(P.size, bool); steps = int(DEEP / CELL); through = np.full(len(cells), 9999); across = through.copy()
    A = [first(kind, cells, np.cos(2 * np.pi * k / 32), np.sin(2 * np.pi * k / 32), steps) for k in range(32)]
    for k in range(32):
        (a, i), (b, j) = A[k], A[(k + 16) % 32]; way = np.where(i + j <= steps, i + j, 9999); through = np.where((a > 0) & (b == -1), np.minimum(through, way), through); across = np.where((a > 0) & (b > 0) & (a != b), np.minimum(across, way), across)
    E.ravel()[cells[(through < 9999) & (across >= INNER * through)]] = True; return P, E, room, out


def reach(plan, lined=LINED):
    """The envelope with what lines it on the side of the rooms, and the open air: a square counts when the nearest wall square within `lined` is one of the envelope."""
    P, E, room, out = plan; d, (i, j) = ndimage.distance_transform_edt(room, return_indices=True); return P, np.where(room, E[i, j] & (d * CELL <= lined), E | out)


def share(tri, wide, floor, top):
    """Share of the upright faces of a body within the storey that stand in the envelope; None without such faces."""
    P, M = wide; n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); a = np.linalg.norm(n, axis=1); up = (abs(n[:, 1]) < .5 * np.maximum(a, 1e-15)) & (tri[:, :, 1].max(1) > floor + .1) & (tri[:, :, 1].min(1) < top); t, a = tri[up], a[up]
    if a.sum() < 1e-3: return None
    k = np.clip(np.ceil(np.sqrt(a) / .25).astype(int), 1, 24); got = 0.
    for m in np.unique(k):                                                  # points spread over each face, more on a large one
        s = k == m; u, v = np.meshgrid((np.arange(m) + .5) / m, (np.arange(m) + .5) / m); u, v = u.ravel(), v.ravel(); f = u + v > 1; u, v = np.where(f, 1 - u, u), np.where(f, 1 - v, v); q = t[s][:, None, 0] + (t[s][:, 1] - t[s][:, 0])[:, None] * u[None, :, None] + (t[s][:, 2] - t[s][:, 0])[:, None] * v[None, :, None]; got += float((M[P.at(q[:, :, [0, 2]])].mean(1) * a[s]).sum())
    return got / float(a.sum())


def home_of(b, floors):
    """The storey whose plan decides about a body. A part through several storeys counts for the highest one whose floor lies below its middle, not for the one it starts in."""
    L = [k for k in b['floors'] if k in floors]; mid = (b['lo'][1] + b['hi'][1]) / 2; low = [k for k in L if floors[k] <= mid + .1]
    return max(low, key=floors.get) if low else min(L, key=floors.get) if L else None


def sides(bodies, rooms):
    """Changes the role of upright bodies by what lies on their two sides. rooms: level, floor, top (ceiling) and rings (x, y of the model) of every room and of every gap in a floor. Returns [(body, new role, why)]. A body with `said` keeps the role that the settings of the building give it."""
    moved = []
    def turn(b, role, why): moved.append((b, role, why)); b['role'] = role
    for b in bodies:
        if b['role'] != 'interior' and b.get('inside') and not b.get('said') and b['category'] in SEEN: turn(b, 'interior', 'stands or hangs in a room')
    F = {}
    for r in rooms:
        if r['floor'] is not None: F.setdefault(r['level'], []).append(r['floor'])
    F = {k: float(np.median(v)) for k, v in F.items()}; home = {id(b): home_of(b, F) for b in bodies}
    for level in sorted({r['level'] for r in rooms}):
        own = [r for r in rooms if r['level'] == level and r['floor'] is not None]
        if not own: continue
        floor = float(np.median([r['floor'] for r in own])); top = floor + min(4.2, max(2.3, float(np.median([(r['top'] or r['floor'] + 3) - r['floor'] for r in own])))); near = [b for b in bodies if b['lo'][1] < top and b['hi'][1] > floor]
        mine = [b for b in bodies if home[id(b)] == level and b['category'] not in LEVEL | STANDS and not b.get('said') and (b['role'] == 'interior' or b['role'] == 'enclosure' and b.get('inside'))]
        tall = [b for b in near if b['floors'] and b['floors'][0] == level and b['category'] in TALL and not b.get('said') and b['role'] == 'interior' and b['hi'][1] > floor + HIGH]
        if not mine and not tall: continue
        plan = plan_of(near, [[np.asarray(k) * (1, -1) for k in r['rings']] for r in rooms if r['level'] == level or r['floor'] is not None and r['floor'] < floor + 1.2 < (r['top'] or r['floor'])], floor, top); wide, back = reach(plan), reach(plan, BACKS)
        for b in mine:
            s = share(b['tri'], wide, floor, top)
            if s is None: s = share(b['tri'], wide, -1e9, 1e9)            # nothing of it at the height of the rooms, e.g. a cornice high in a hall: the wall below or above it decides
            if s is None: continue
            if b['role'] == 'interior' and s > OUT: turn(b, 'enclosure', 'a room on one side, the open air on the other (%.0f %%)' % (s * 100))
            elif b['role'] == 'enclosure' and s < IN: turn(b, 'interior', 'rooms on both sides')
        for b in tall:
            s = share(b['tri'], back, floor, top)
            if s is not None and s > .8: turn(b, 'enclosure', 'stands along an outer wall and would block the view')
    return moved


def covered(b, rooms):
    """Is there a floor of a storey above this ceiling, over more than half of it? Then Dollhouse shows it while all storeys are shown: only the lid of the uppermost rooms comes off."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    over = [Polygon([(x, -y) for x, y in r['rings'][0]], [[(x, -y) for x, y in h] for h in r['rings'][1:]]).buffer(0) for r in rooms if not r.get('gap') and r['floor'] is not None and b['lo'][1] + .05 < r['floor'] and r['floor'] > b['hi'][1] - 1.]
    if not over: return False
    c = b['tri'].mean(1)[:, [0, 2]]; a = np.linalg.norm(np.cross(b['tri'][:, 1] - b['tri'][:, 0], b['tri'][:, 2] - b['tri'][:, 0]), axis=1); return bool((shapely.contains_xy(unary_union(over).buffer(.35), c[:, 0], c[:, 1]) * a).sum() > .5 * a.sum())
