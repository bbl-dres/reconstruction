"""Invisible limits for Walk: panels along railings, panes in windows, the edge of the ground, bodies over basins.

The viewer lets visitors pass through railings and windows, because thin bars would catch them. It treats meshes with the role
"collision" as solid and never draws them. These are plain primitives (None, points, normals, None, faces) in the frame of the
GLB (y up); the collision test of the viewer works on the side to which a face points, so every face points to the visitor.
"""
import heapq
import math

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

G = .05            # cell of the plan
GAP = .5           # pieces of a railing closer than this are one railing; a visitor is 0.56 m wide
HIGH = 1.0         # least height of a panel
APART = 1.2        # more air than this between two pieces above each other: two railings


def triangles(prims):
    """(n, 3, 3) in the frame of the model: x, y, z up."""
    T = np.concatenate([p[1][p[4]] for p in prims]).astype('f8'); return np.stack([T[..., 0], -T[..., 2], T[..., 1]], 2)


def spread(count):
    of = np.repeat(np.arange(len(count)), count); return np.arange(len(of)) - np.repeat(np.cumsum(count) - count, count), of


def samples(T, step):
    """Points on triangles, no further apart than step, in rows along the longest side: (points, index of the triangle)."""
    L = np.linalg.norm(np.roll(T, -1, 1) - T, axis=2); k = L.argmax(1); i = np.arange(len(T)); a, b, c = T[i, k], T[i, (k + 1) % 3], T[i, (k + 2) % 3]; long = np.maximum(L[i, k], 1e-9)
    rows = np.ceil(np.linalg.norm(np.cross(b - a, c - a), axis=1) / long / step).astype(int) + 1; r, t = spread(rows); v = r / np.maximum(rows[t] - 1, 1); n = np.ceil(long[t] * (1 - v) / step).astype(int) + 1
    s, o = spread(n); t, v = t[o], v[o][:, None]; u = (s / np.maximum(n[o] - 1, 1))[:, None]; return (a[t] + (b[t] - a[t]) * u) * (1 - v) + c[t] * v, t


def footprint(T):
    """Plan of triangles as an area; upright ones count as lines 2 cm wide."""
    P = np.round(T[..., :2] / .005) * .005; P = P[np.arange(len(P))[:, None], np.lexsort((P[..., 1], P[..., 0]), axis=1)]; P = np.unique(P.reshape(-1, 6), axis=0).reshape(-1, 3, 2); d, e = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]; area = abs(d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0]) / 2; long = np.linalg.norm(e, axis=1)
    flat = area > np.maximum(long * .003, 1e-6); S = [*shapely.polygons(P[flat])]; line = P[~flat][:, [0, 2]]; S += [*shapely.buffer(shapely.linestrings(np.unique(line.reshape(-1, 4), axis=0).reshape(-1, 2, 2)), .01, quad_segs=1, cap_style='square')] if len(line) else []
    return shapely.union_all(S, grid_size=.001) if S else shapely.Polygon()


def columns(T):
    """Cells of the plan that the triangles fill, a new one where there is more than APART of air: cell (2 integers), lowest and highest point, and the cell of every triangle."""
    P, t = samples(T, G * .9); c = np.floor(P[:, :2] / G).astype('i8'); o = np.lexsort((P[:, 2], c[:, 1], c[:, 0])); c, z, t = c[o], P[o, 2], t[o]
    new = np.r_[True, (c[1:] != c[:-1]).any(1) | (z[1:] - z[:-1] > APART)]; first = np.flatnonzero(new); last = np.r_[first[1:], len(z)] - 1; own = np.zeros(len(T), int); own[t] = np.cumsum(new) - 1; return c[first], z[first], z[last], own


def touching(c, lo, hi, reach=.3):
    """Pairs of neighbouring cells whose heights meet."""
    code = lambda v: (v[:, 0] + (1 << 24)) * (1 << 26) + v[:, 1] + (1 << 24); K = code(c); A, B = [], []      # the cells are sorted
    for d in ((1, 0), (0, 1), (1, 1), (1, -1)):
        w = code(c + d); a, b = np.searchsorted(K, w), np.searchsorted(K, w, 'right')
        for k in range(int((b - a).max(initial=0))): i = np.flatnonzero(a + k < b); j = a[i] + k; ok = (lo[i] - reach < hi[j]) & (lo[j] - reach < hi[i]); A.append(i[ok]); B.append(j[ok])
    return np.concatenate(A), np.concatenate(B)


def layers(n, A, B, cells, hi):
    """Groups of parts 0..n-1 that hang together by the pairs A, B and never lie above each other, from the lowest up: a winding stair makes one group for each turn."""
    N = [[] for _ in range(n)]; [(N[a].append(b), N[b].append(a)) for a, b in zip(A, B)]; group = np.full(n, -1); k = 0
    for s in np.argsort(hi, kind='stable'):
        if group[s] >= 0: continue
        used = set(); Q = [(hi[s], s)]; seen = {s}
        while Q:
            _, i = heapq.heappop(Q)
            if used & cells[i]: continue
            group[i] = k; used |= cells[i]
            for j in N[i]:
                if group[j] < 0 and j not in seen: seen.add(j); heapq.heappush(Q, (hi[j], j))
        k += 1
    return group


def straight(z, tol):
    """Indices of the points that a line of heights needs: rows of z (one or more heights at even steps) stay within tol."""
    keep = [0, len(z) - 1]; Q = [(0, len(z) - 1)]
    while Q:
        a, b = Q.pop()
        if b - a < 2: continue
        t = np.linspace(0, 1, b - a + 1)[:, None]; d = np.abs(z[a:b + 1] - (z[a] * (1 - t) + z[b] * t)).max(1); m = int(d.argmax())
        if d[m] > tol: keep.append(a + m); Q += [(a, a + m), (a + m, b)]
    return sorted(set(keep))


def walls(rings, heights, tol, step=.25):
    """Upright faces along rings, seen from their right side. heights(points) -> (n, 2) foot and top; nan leaves the place open."""
    P, N, F = [], [], []
    for ring in rings:
        for a, b in zip(ring[:-1], ring[1:]):
            long = np.linalg.norm(b - a)
            if long < 1e-6: continue
            d = (b - a) / long; k = max(int(math.ceil(long / step)), 1); X = a + (b - a) * np.linspace(0, 1, k + 1)[:, None]; Z = heights(X); ok = ~np.isnan(Z[:, 0]); at = 0
            while at < len(X):
                if not ok[at]: at += 1; continue
                end = at
                while end + 1 < len(X) and ok[end + 1]: end += 1
                use = [at + i for i in straight(Z[at:end + 1], tol)]
                for i, j in zip(use[:-1], use[1:]):
                    o = len(P); P += [(X[i][0], Z[i][0], -X[i][1]), (X[j][0], Z[j][0], -X[j][1]), (X[j][0], Z[j][1], -X[j][1]), (X[i][0], Z[i][1], -X[i][1])]; N += [(d[1], 0, d[0])] * 4; F += [(o, o + 1, o + 2), (o, o + 2, o + 3)]
                at = end + 1
    return (None, np.array(P, '<f4'), np.array(N, '<f4'), None, np.array(F, 'i8')) if P else None


def rings(g, hole=.3):
    """Outlines with the outside on the right; small holes are left out."""
    L = []
    for p in getattr(g, 'geoms', [g]):
        if p.is_empty or p.geom_type != 'Polygon': continue
        p = shapely.geometry.polygon.orient(shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > hole])); L += [np.array(r.coords) for r in (p.exterior, *p.interiors)]
    return L


def railings(prims):
    """Smooth panels along the railings, balustrades and fences of one storey: from the foot to 1.0 m or the real height, along the slope of a stair, as thick as the railing. Gaps under 0.5 m are closed, wider ones stay open. A rail without anything below it (on a wall) needs no panel."""
    T = triangles(prims); c, lo, hi, own = columns(T); n = len(c); p = touching(c, lo, hi); label = connected_components(coo_matrix((np.ones(len(p[0])), p), (n, n)), directed=False)[1]
    twice = (c[1:] == c[:-1]).all(1) & (label[1:] == label[:-1]); full = np.unique(label[1:][twice])      # a railing that passes above itself
    if len(full):
        a, b = p; use = np.isin(label[a], full); g = layers(n, a[use], b[use], [{tuple(v)} for v in c], hi); label = np.unique(np.where(np.isin(label, full), g + n, label), return_inverse=True)[1]
    m = label.max() + 1; by = np.argsort(label[own], kind='stable'); parts = np.split(by, np.cumsum(np.bincount(label[own], minlength=m))[:-1]); S = np.array([footprint(T[i]) for i in parts], dtype=object); cell = np.split(np.argsort(label, kind='stable'), np.cumsum(np.bincount(label, minlength=m))[:-1])
    tree = [cKDTree((c[i] + .5) * G) for i in cell]; near = lambda k, q: cell[k][tree[k].query(q)[1]]; A, B, line, C, L, H, own_ = [], [], [], [c], [lo], [hi], [label]
    for i, j in shapely.STRtree(S).query(S, predicate='dwithin', distance=GAP).T:
        if i >= j: continue
        q = np.array(shapely.shortest_line(S[i], S[j]).coords); a, b = near(i, q[0]), near(j, q[1])
        if lo[a] - .3 > hi[b] or lo[b] - .3 > hi[a]: continue                  # one stands above the other
        A.append(i); B.append(j); line.append(q); t = np.linspace(0, 1, max(int(np.linalg.norm(q[1] - q[0]) / G), 1) + 1)[1:-1, None]
        if len(t): C.append(np.floor((q[0] + (q[1] - q[0]) * t) / G).astype('i8')); L.append(lo[a] + (lo[b] - lo[a]) * t[:, 0]); H.append(hi[a] + (hi[b] - hi[a]) * t[:, 0]); own_.append(np.full(len(t), i))
    group = layers(m, A, B, [set(map(tuple, c[i])) for i in cell], np.array([hi[i].min() for i in cell])); c, lo, hi, own_ = np.concatenate(C), np.concatenate(L), np.concatenate(H), np.concatenate(own_); out = []
    for k in range(group.max() + 1):
        mine = np.flatnonzero(group == k); i = np.isin(own_, mine); xy, l, h = (c[i] + .5) * G, lo[i], hi[i]; good = h - l > .3
        if not good.any(): continue
        g = shapely.union_all([*S[mine], *(shapely.LineString(q).buffer(.03) for a, b, q in zip(A, B, line) if group[a] == k and group[b] == k and np.linalg.norm(q[1] - q[0]) > .002)]).buffer(.015, join_style='mitre'); g = g.simplify(.02)
        every, tall = cKDTree(xy), cKDTree(xy[good]); foot, size = l[good], (h - l)[good]
        def heights(X):
            Z = np.full((len(X), 2), np.nan)
            for n, (x, at, here) in enumerate(zip(X, tall.query_ball_point(X, .15), tall.query_ball_point(X, 1.))):
                if not here: continue
                tall_ = np.percentile(size[here], 75); z = np.median(foot[at]) if at else np.median(h[every.query(x, min(5, len(xy)))[1]]) - tall_; Z[n] = z - .05, z + max(tall_, HIGH)
            return Z
        if (w := walls(rings(g), heights, .12)): out.append(w)
    return out


def pane(a, b, lo, hi, half=.03):
    """A flat pane between two points of the plan (x, y), solid from both sides: 4 triangles."""
    a, b = np.array(a, 'f8'), np.array(b, 'f8'); d = (b - a) / np.linalg.norm(b - a); n = np.array([d[1], -d[0]]) * half; z = lambda X: np.tile([lo, hi], (len(X), 1)); return walls([np.array([a + n, b + n]), np.array([b - n, a - n])], z, 1, 1e9)


def edge(ground, floors):
    """A limit round the ground of the model, 0.25 m inside its edge, from below the ground to 2 m above it; it faces inwards. ground: what gives the height; floors: whatever else carries visitors or closes the way."""
    T = triangles(ground); T = T[np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])[:, 2] > 1e-6]; g = shapely.union_all([footprint(T), *([footprint(triangles(floors))] if floors else [])]).buffer(GAP, join_style='mitre').buffer(-GAP - .25, join_style='mitre').simplify(.2)
    P = samples(T, .5)[0]; tree = cKDTree(P[:, :2])
    def heights(X):
        Z = np.full((len(X), 2), np.nan)
        for n, (x, i) in enumerate(zip(X, tree.query_ball_point(X, 1.))): z = P[i or [tree.query(x)[1]], 2]; Z[n] = z.min() - .5, z.max() + 2
        return Z
    return walls([r[::-1] for r in rings(shapely.MultiPolygon([shapely.Polygon(p.exterior) for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' and p.area > 25]))], heights, .4, .5)


def steps_under(point, z, top, T):
    """Steps in the depth of a doorway: a stair that comes up to the floor at the height z and lies under the point (x, z of the file) at most 1.5 m lower. T: its triangles, y up."""
    if not z - .35 < top < z + .3: return False
    lo, hi = T.min(1), T.max(1); x, y = point; k = (lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 2] <= y) & (hi[:, 2] >= y) & (hi[:, 1] > z - 1.5)
    return bool(k.any() and shapely.intersects_xy(shapely.polygons(T[k][..., [0, 2]]), x, y).any())


def basin(prims):
    """A closed body over the whole outline of a basin, holes filled, from its lowest to its highest point: nobody falls in."""
    T = triangles(prims); lo, hi = T[..., 2].min(), T[..., 2].max(); P, N, F = [], [], []
    for p in rings(footprint(T).buffer(.03, join_style='mitre').simplify(.03), 1e9):
        g = shapely.Polygon(p)
        for t in shapely.constrained_delaunay_triangles(g).geoms:
            k = np.array(shapely.geometry.polygon.orient(t).exterior.coords)[:3]
            for y, u, o in ((hi, 1, k), (lo, -1, k[::-1])): F.append((len(P), len(P) + 1, len(P) + 2)); P += [(a, y, -b) for a, b in o]; N += [(0, u, 0)] * 3
        w = walls([p], lambda X: np.tile([lo, hi], (len(X), 1)), 1, 1e9); F += [tuple(f) for f in (w[4] + len(P)).tolist()]; P += w[1].tolist(); N += w[2].tolist()
    return None, np.array(P, '<f4'), np.array(N, '<f4'), None, np.array(F, 'i8')
