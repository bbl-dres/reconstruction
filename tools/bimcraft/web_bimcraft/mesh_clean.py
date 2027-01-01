"""Lighter and truer meshes for a web release, one step before sharing, rounding and welding. No names, paths or state of a building in here.

    clean(items)                         flat faces cut into many triangles are put together and cut again into as few as the outline allows
    glass(items, materials, house, dark) outward faces of outer window panes get their own, darker glass

items = [{'id': text, 'category': ..., 'prims': [(material index, P, N, UV or None, F)]}] (metres, glTF axes, Y up); item['prims'] is replaced, arrays are never changed in place.
Only the lists of triangles (F) change: P, N and UV stay the very same arrays, corners no longer used are left to the writer. Equal bodies (moved or turned) get equal lists, so that they can still share one mesh.
No corner is moved. A corner on a straight edge is left out only where every face of the element that meets there can do without it, so no gap opens between its faces.
"""
from collections import Counter

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

FLAT = 2e-5             # m: how far a corner may lie off a plane or a straight edge and still count as on it
TURN = 2e-3             # largest change of direction (sine) at a corner that is left out


def _unit(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-30)


def _weld(C):
    """Number of each distinct corner (exact float32) and one row of each."""
    A = np.ascontiguousarray(C.astype('<f4') + 0.0); _, i, n = np.unique(A.view('V12').reshape(-1), return_index=True, return_inverse=True); return i, n.reshape(-1)


# ---------------------------------------------------------------- flat faces
def _planes(X, N, part, ok):
    """Number of the flat piece of each triangle: same primitive, same plane."""
    n = len(X); c = X.mean(1); o = c[ok].mean(0) if ok.any() else 0; q = np.c_[N * 1e4, np.einsum('ij,ij->i', N, c - o) / 1e-4]; a, b = [np.arange(n)[ok]] * 2, []; at = n
    for s in (0., .5):                                                                                      # two shifted grids, so that no plane is cut by the edge of a cell
        k = np.unique(np.c_[part, np.floor(q + s)][ok].astype('i8'), axis=0, return_inverse=True)[1].reshape(-1); b.append(k + at); at += k.max() + 1 if len(k) else 0
    g = connected_components(coo_matrix((np.ones(sum(map(len, a))), (np.concatenate(a), np.concatenate(b))), shape=(at, at)), directed=False)[1][:n]; return np.unique(g, return_inverse=True)[1].reshape(-1)


def _node(V, a, b, k, xy):
    """Outline edges cut at the corners of the same piece that lie on them; edges that then run to and fro are dropped."""
    shift = (k * 4096.)[:, None] * (1, 0); A, B = xy(a, k) + shift, xy(b, k) + shift; i, j = shapely.STRtree(shapely.linestrings(np.stack([A, B], 1))).query(shapely.points(A), predicate='dwithin', distance=FLAT)
    q = (k[i] == k[j]) & (a[i] != a[j]) & (a[i] != b[j]); i, j = i[q], j[q]; d = V[b[j]] - V[a[j]]; l = np.linalg.norm(d, axis=1); w = np.einsum('ij,ij->i', V[a[i]] - V[a[j]], d) / l; q = (w > FLAT) & (w < l - FLAT); i, j, w = a[i[q]], j[q], w[q]
    if len(j):
        q = np.unique(np.c_[j, i], axis=0, return_index=True)[1]; e = np.r_[np.arange(len(a)), j[q]]; v = np.r_[a, i[q]]; o = np.lexsort((np.r_[np.zeros(len(a)), w[q]], e)); e, v = e[o], v[o]; last = np.r_[e[1:] != e[:-1], True]; to = np.where(last, b[e], np.r_[v[1:], 0]); a, b, k = v, to, k[e]
        nv = len(V); f, r = (k * nv + a) * nv + b, (k * nv + b) * nv + a; q = ~np.isin(f, r); a, b, k = a[q], b[q], k[q]
    return a, b, k


def _affine(P, U):
    """Is the picture laid on these corners by one straight-line rule?"""
    A = np.c_[P - P.mean(0), np.ones(len(P))]; return abs(A @ np.linalg.lstsq(A, U, rcond=None)[0] - U).max() < 2e-3


def _chain(step):
    """Follow step (an edge -> the next one, itself at the end) to its end."""
    end = np.arange(len(step))
    for _ in range(40):
        n = step[end]
        if (n == end).all(): break
        end, step = n, step[step]
    return end


def _areas(L):
    """Figures enclosed by outlines; empty where the lines cross each other."""
    try: return shapely.build_area(L)
    except shapely.errors.GEOSException: return np.array([shapely.Polygon()]) if len(L) == 1 else np.concatenate([_areas(L[:len(L) // 2]), _areas(L[len(L) // 2:])])


def _merge(T, V, N, g, area, bad):
    """One pass over the pieces that are not marked bad: (new triangles, piece of each, None), or (None, None, pieces to leave as they are)."""
    m = ~bad[g]; nv = len(V); hold = np.zeros(nv, bool); hold[T[~m].reshape(-1)] = True
    if not m.any(): return np.zeros((0, 3), 'i8'), np.zeros(0, 'i8'), None
    code = lambda a, b, c: (c * nv + a) * nv + b; e = np.concatenate([T[m][:, [0, 1]], T[m][:, [1, 2]], T[m][:, [2, 0]]]); k = np.tile(g[m], 3); f = code(e[:, 0], e[:, 1], k); u, c = np.unique(f, return_counts=True)
    if (c > 1).any(): return None, None, np.unique(u[c > 1] // nv // nv)                              # faces on top of each other
    q = ~np.isin(f, code(e[:, 1], e[:, 0], k)); a, b, k = e[q, 0], e[q, 1], k[q]                                   # the outline
    first = np.zeros(len(bad), 'i8'); idx = np.nonzero(m)[0]; first[g[idx][::-1]] = idx[::-1]; ax = abs(N[first]).argmax(1); uv = np.array([[1, 2], [2, 0], [0, 1]])[ax]; xy = lambda v, k: np.stack([V[v, uv[k, 0]], V[v, uv[k, 1]]], -1) + 0.0      # seen along the main axis: figures keep their exact numbers
    a, b, k = _node(V, a, b, k, xy); out, inn = k * nv + a, k * nv + b; u, c = np.unique((k * nv + a) * nv + b, return_counts=True)
    if (c > 1).any(): return None, None, np.unique(u[c > 1] // nv // nv)
    o = np.argsort(out); so = out[o]; i = np.searchsorted(so, inn); one = np.searchsorted(so, inn, 'right') - i == 1; nxt = o[np.minimum(i, len(o) - 1)]; ui, ci = np.unique(inn, return_counts=True); one &= ci[np.searchsorted(ui, inn)] == 1
    d0, d1 = V[b] - V[a], V[b[nxt]] - V[b]; l0, l1 = np.linalg.norm(d0, axis=1), np.linalg.norm(d1, axis=1); s = np.linalg.norm(np.cross(d0, d1), axis=1)
    hold[b[~(one & (np.einsum('ij,ij->i', d0, d1) > 0) & (s < TURN * l0 * l1) & (s < FLAT * np.linalg.norm(d0 + d1, axis=1)))]] = True; keep, lost = hold[a], ~hold[b]; end = _chain(np.where(lost, nxt, np.arange(len(a))))
    if lost.any():                                                                                          # what is left out must lie on the new edge
        prev = np.arange(len(a)); prev[nxt[lost]] = np.nonzero(lost)[0]; w, z, p = V[a[_chain(prev)[lost]]], V[b[end[lost]]], V[b[lost]]; far = np.linalg.norm(np.cross(p - w, _unit(z - w)), axis=1) > 1.5 * FLAT
        if far.any(): return None, None, np.unique(k[lost][far])
    a, b, k = a[keep], b[end[keep]], k[keep]; ids = np.unique(g[m])
    if len(np.unique(k)) < len(ids): return None, None, np.setdiff1d(ids, k)
    gi = np.searchsorted(ids, k); n = N[first[ids]]; r = np.arange(len(n)); ax = ax[ids]
    o = np.argsort(gi, kind='stable'); a, b, gi = a[o], b[o], gi[o]; A, B = xy(a, ids[gi]), xy(b, ids[gi])
    poly = _areas(shapely.multilinestrings(shapely.linestrings(np.stack([A, B], 1)), indices=gi)); want = np.bincount(g[m], area[m], len(bad))[ids] * abs(n[r, ax]); tol = 1e-7 + 2e-5 * np.bincount(gi, np.linalg.norm(B - A, axis=1), len(ids)); wrong = abs(shapely.area(poly) - want) > tol
    if wrong.any(): return None, None, ids[wrong]
    pp, pi = shapely.get_parts(poly, return_index=True); tr, ti = shapely.get_parts(shapely.constrained_delaunay_triangles(pp), return_index=True); ti = pi[ti]; X = shapely.get_coordinates(tr).reshape(-1, 4, 2)[:, :3]
    tab = np.ascontiguousarray(np.r_[np.c_[gi, A], np.c_[np.repeat(ti, 3), X.reshape(-1, 2)]] + 0.0); no = np.unique(tab.view('V24').reshape(-1), return_inverse=True)[1].reshape(-1); at = np.full(no.max() + 1, -1); at[no[:len(a)]] = a; Q = at[no[len(a):]].reshape(-1, 3)
    if (Q < 0).any(): return None, None, np.unique(ids[ti[(Q < 0).any(1)]])
    D, E = X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]; x = D[:, 0] * E[:, 1] - D[:, 1] * E[:, 0]; t = x * np.sign(n[r, ax])[ti] < 0; Q[t] = Q[t][:, ::-1]
    wrong = abs(np.bincount(ti, abs(x) / 2, len(ids)) - want) > tol; Q, ti = _seam(Q, ti, a, b, gi, code); have = lambda: code(*[np.concatenate([Q[:, i] for i in s]) for s in ((0, 1, 2), (1, 2, 0))], np.tile(ti, 3))
    wrong[gi[~np.isin(code(a, b, gi), have())]] = True; return (None, None, ids[wrong]) if wrong.any() else (Q, ids[ti], None)      # every edge of the outline is an edge of a triangle


def _seam(Q, ti, a, b, gi, code):
    """The triangulation passes over corners on straight edges: triangles there are cut at these corners, else a gap could open to the neighbour."""
    for _ in range(4):
        s = np.arange(len(Q)); f = code(*[np.concatenate([Q[:, i] for i in k]) for k in ((0, 1, 2), (1, 2, 0))], np.tile(ti, 3)); r = code(*[np.concatenate([Q[:, i] for i in k]) for k in ((1, 2, 0), (0, 1, 2))], np.tile(ti, 3)); c = code(a, b, gi); miss = ~np.isin(c, f)
        if not miss.any(): break
        long = np.nonzero(~np.isin(f, r) & ~np.isin(f, c))[0]; step = {(k, p): q for k, p, q in zip(gi[miss].tolist(), a[miss].tolist(), b[miss].tolist())}; cut, new, own = set(), [], []
        for h in long:
            j, i = h % len(Q), h // len(Q); k = int(ti[j])
            if j in cut: continue
            u, v, w = (int(Q[j, (i + d) % 3]) for d in range(3)); way = [u]
            while way[-1] != v and (k, way[-1]) in step and len(way) < 5000: way.append(step[k, way[-1]])
            if way[-1] != v: continue
            cut.add(j); new += [(p, q, w) for p, q in zip(way, way[1:])]; own += [k] * (len(way) - 1)
        if not cut: break
        s = np.ones(len(Q), bool); s[list(cut)] = False; Q, ti = np.r_[Q[s], np.array(new, Q.dtype)], np.r_[ti[s], np.array(own, ti.dtype)]
    return Q, ti


def _lists(prims):
    """New lists of triangles of one body, in the order of its primitives, or None if nothing is gained."""
    L = [len(p[4]) for p in prims]
    if sum(L) < 3: return None
    F = np.concatenate([p[4] for p in prims]); part = np.repeat(np.arange(len(prims)), L); C = np.concatenate([p[1][p[4]] for p in prims]); n3 = np.concatenate([p[2][p[4]] for p in prims]).astype('f8'); i, no = _weld(C.reshape(-1, 3)); V = C.reshape(-1, 3)[i].astype('f8'); T = no.reshape(-1, 3)
    X = V[T]; x = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]); area = np.linalg.norm(x, axis=1) / 2; N = _unit(n3.mean(1)); solid = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])
    ok = solid & (np.einsum('ijk,ik->ij', _unit(n3), N).min(1) > 1 - 1e-6) & (np.einsum('ij,ij->i', x, N) >= 0) & (abs(np.einsum('ijk,ik->ij', X - X[:, :1], N)).max(1) < 2 * FLAT)
    g = _planes(X, N, part, ok); bad = np.bincount(g) < 2; bad[g[~ok]] = True; first = np.zeros(len(bad), 'i8'); first[g[::-1]] = np.arange(len(g))[::-1]
    for j, p in enumerate(prims):
        if p[3] is None: continue
        s = np.nonzero(part == j)[0]; W = p[3][p[4]].astype('f8'); o = s[np.argsort(g[s], kind='stable')]; cut = np.split(o, np.nonzero(np.diff(g[o]))[0] + 1)
        for q in cut:
            if not bad[g[q[0]]]: bad[g[q[0]]] = not _affine(X[q].reshape(-1, 3), W[q - s[0]].reshape(-1, 2))
    for _ in range(12):
        Q, of, wrong = _merge(T, V, N, g, area, bad)
        if wrong is None: break
        bad[wrong] = True
    else: return None
    old = bad[g] & solid
    if len(Q) + old.sum() >= len(T): return None
    key = np.repeat(g, 3) * len(V) + T.reshape(-1); o = np.argsort(key, kind='stable'); R = F.reshape(-1)[o[np.searchsorted(key[o], (of[:, None] * len(V) + Q).reshape(-1))]].reshape(-1, 3); pq = part[first[of]]; return [np.concatenate([F[old & (part == j)], R[pq == j]]) for j in range(len(prims))]


def clean(items, tolerance=2e-4):
    """Puts flat faces together. A body that was met before (same lists, same shape elsewhere) takes over the result."""
    from glb_release import Shapes
    seen, n = Shapes(tolerance), Counter()
    for q in items:
        P = q['prims']
        if not P: continue
        s = seen.find('', P)[0]; n['before'] += sum(len(p[4]) for p in P)
        if s.pop('new', False): s['lists'] = _lists(P); n['bodies'] += 1
        if s['lists']: q['prims'] = [(*p[:4], f) for p, f in zip(P, s['lists'])]
        n['after'] += sum(len(p[4]) for p in q['prims'])
    return {'flat faces, triangles saved': n['before'] - n['after'], 'different bodies': n['bodies']}


# ---------------------------------------------------------------- windows
def glass(items, materials, house, panes, dark=(.0109, .0144, .0160, .5), name='Window glass outside'):
    """panes(item) = True for windows and glazed doors in outer walls and for roof lights. house = plan figure (x, -Z) of the rooms, shapely. The faces of clear panes that look out of the house get a copy of their material in the
    colour `dark`, seen from outside only; the faces towards the room stay as they are, so the view out stays clear."""
    new, n = {}, Counter(); shapely.prepare(house); inside = lambda P: shapely.contains_xy(house, P[:, 0], -P[:, 2])
    for q in items:
        if not panes(q): continue
        add, rest, done = [], [], False
        for p in q['prims']:
            m, P, N, U, F = p
            if materials[m].get('alphaMode') != 'BLEND' or not len(F): rest.append(p); continue
            T = P[F].astype('f8'); x = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); A = np.linalg.norm(x, axis=1); a = _unit(x[A.argmax()]); c = np.average(T.mean(1), axis=0, weights=A + 1e-12); f = _unit(x) @ a
            if abs(a[1]) > .35: s = np.sign(a[1])                                                          # roof light: out is up
            else: r = np.array([.4, .7, 1., 1.5, 2., 3.])[:, None]; k = int(inside(c - a * r).sum()) - int(inside(c + a * r).sum()); s = np.sign(k)
            if not s: n['panes undecided'] += 1; rest.append(p); continue
            o = f * s > .9
            if m not in new: k = dict(materials[m], name=name, doubleSided=False); k['pbrMetallicRoughness'] = dict(k.get('pbrMetallicRoughness', {}), baseColorFactor=list(dark)); materials.append(k); new[m] = len(materials) - 1
            if not o.any(): rest.append(p); continue
            if (~o).any(): rest.append((m, P, N, U, F[~o]))
            add.append((new[m], P, N, U, F[o])); done = True
        q['prims'] = rest + add; n['windows with dark outside glass'] += done
    return dict(n)
