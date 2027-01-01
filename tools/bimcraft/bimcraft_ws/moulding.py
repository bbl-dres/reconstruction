"""Mouldings as light meshes. band(g, prof, mat, keep, cut, sign): g plan polygon, prof = [(z, projection)] from below; sign 1 round a body, -1 along the walls of a room."""
import math

import shapely
from shapely.geometry import LineString, Point, Polygon


def _polys(g): return [q for q in getattr(g, 'geoms', [g]) if q.geom_type == 'Polygon' and q.area > 1e-6]
def _runs(g): return [q for q in getattr(g, 'geoms', [g]) if q.geom_type == 'LineString']


def band(g, prof, mat, keep=None, cut=None, sign=1, tol=0.006, plan=0.004):
    """Moulding along the outline of g: prof = [(z, projection)] from below; sign 1 outwards, -1 into a room; keep / cut limit it in plan, with end caps."""
    p = [(o, z) for z, o in prof]
    p = [q for i, q in enumerate(p) if not i or q != p[i - 1]]
    p = list(LineString(p).simplify(tol).coords) if len(p) > 1 else p
    if len(p) < 2: return []
    lim = lambda q: (q if keep is None else q.intersection(keep)) if cut is None else (q if keep is None else q.intersection(keep)).difference(cut)
    base = min(0.0, min(o for o, _ in p)) - 0.004                             # the body starts just behind the wall face
    off = lambda o, h: h.buffer(sign * o, join_style=2, mitre_limit=6) if abs(o) > 1e-6 else h
    sec = [(base, p[0][1])] + [tuple(q) for q in p] + [(base, p[-1][1])]
    r3 = lambda q, z: [round(q[0] * 1000, 1), round(q[1] * 1000, 1), round(z * 1000, 1)]
    out = []
    for h in _polys(g):
        h = h.simplify(plan); T = []; runs = list(zip(sec, sec[1:]))
        if sign > 0:                                                        # round a body: closed below and above over the whole figure
            for (o, z), up in ((p[0], False), (p[-1], True)):
                for q in _polys(lim(off(o, h))):
                    for t in shapely.constrained_delaunay_triangles(q).geoms:
                        c = list(t.exterior.coords)[:3]
                        if t.area > 1e-8: T.append([r3(v, z) for v in (c if Polygon(c).exterior.is_ccw == up else c[::-1])])
            runs = runs[1:-1]
        for (o0, z0), (o1, z1) in runs:
            if abs(o0 - o1) < 1e-6 and abs(z0 - z1) < 1e-6: continue
            if abs(o1 - o0) < 1e-6:                                         # upright face
                for q in _polys(off(o0, h)):
                    for i_, ring in enumerate([q.exterior, *q.interiors]):
                        c = list(ring.coords); c = c if ring.is_ccw == (i_ == 0) else c[::-1]    # material left of the line, seen from above, for sign 1
                        for l in _runs(lim(LineString(c))):
                            for a, b in zip(l.coords, list(l.coords)[1:]):
                                a_, b_ = (a, b) if sign > 0 else (b, a); T += [[r3(a_, z0), r3(b_, z0), r3(b_, z1)], [r3(a_, z0), r3(b_, z1), r3(a_, z1)]]
                continue
            A, B = off(o0, h), off(o1, h); up = (o1 < o0)                     # going back to the wall while rising: seen from above
            for q in _polys(lim(A.symmetric_difference(B))):
                for t in shapely.constrained_delaunay_triangles(q).geoms:
                    c = list(t.exterior.coords)[:3]
                    if t.area < 1e-8: continue
                    if (Polygon(c).exterior.is_ccw) != up: c = c[::-1]
                    tri = []
                    for v in c:
                        a, b = A.boundary.distance(Point(v)), B.boundary.distance(Point(v)); s = a / (a + b) if a + b > 1e-9 else 0.0; tri.append(r3(v, z0 + (z1 - z0) * s))
                    T.append(tri)
        if keep is not None or cut is not None:                             # end caps: the section standing on the line where the run stops
            area = lim(off(max(o for o, _ in sec), h).symmetric_difference(off(base, h)))
            for q in _polys(area):
                ring = [*q.exterior.coords]; own_ = off(max(o for o, _ in sec), h).boundary, off(base, h).boundary
                for a, b in zip(ring, ring[1:]):
                    m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                    if math.dist(a, b) < 0.004 or min(k.distance(Point(m)) for k in own_) < 0.0015 and min(max(k.distance(Point(a)), k.distance(Point(b))) for k in own_) < 0.0015: continue
                    da, db = (own_[1].distance(Point(v)) + base for v in (a, b))
                    if abs(db - da) < 0.004: continue
                    s = Polygon(sec).buffer(0)
                    for w in _polys(s):
                        for t in shapely.constrained_delaunay_triangles(w).geoms:
                            k_ = lambda o: min(max((o - da) / (db - da), 0.0), 1.0)      # never past the ends of the cut: a short cut edge must not throw the section metres away
                            c = [r3((a[0] + (b[0] - a[0]) * k_(o), a[1] + (b[1] - a[1]) * k_(o)), z) for o, z in list(t.exterior.coords)[:3]]
                            if c[0] == c[1] or c[1] == c[2] or c[0] == c[2]: continue
                            n_ = (b[1] - a[1], a[0] - b[0]) if q.exterior.is_ccw else (a[1] - b[1], b[0] - a[0])
                            u, v = [c[1][i] - c[0][i] for i in range(3)], [c[2][i] - c[0][i] for i in range(3)]; nx, ny = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2]
                            T.append(c if nx * n_[0] + ny * n_[1] > 0 else c[::-1])
        T = [t for t in T if t[0] != t[1] and t[1] != t[2] and t[0] != t[2]]
        if T: out.append({'mesh': T, 'material': mat})
    return out
