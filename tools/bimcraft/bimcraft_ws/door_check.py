"""Is every door and opening passable?  A small grid of rays runs through the middle of each opening (0.3 to 1.8 m above its sill), 0.45 m to both sides of the wall.
Reports what blocks them besides the door itself.   py door_check.py [building.glb] [text in the id]"""
import sys, collections
from house import PRE
from pathlib import Path
import numpy as np
a = sys.argv[1:]; f = next((x for x in a if x.endswith('.glb')), None); want = next((x for x in a if not x.endswith('.glb')), '')
G = {'__file__': str(Path(__file__).with_name('plant_check.py'))}; sys.argv = ['x'] + ([f] if f else []); exec(Path(G['__file__']).read_text(encoding='utf-8').split('T = {}\n')[0], G); j, W, acc = G['j'], G['W'], G['acc']
E = collections.defaultdict(list); C = {}; N = {}
for i, o in enumerate(j['nodes']):
    x = o.get('extras', {})
    if 'mesh' not in o or i not in W: continue
    e = x.get('viewer_element_id') or o['name']; C[e] = x.get('viewer_category'); N[e] = x.get('viewer_family_name')
    for p in j['meshes'][o['mesh']]['primitives']: q = acc(p['attributes']['POSITION']) @ W[i][:3, :3].T + W[i][:3, 3]; E[e].append(q[acc(p['indices'])[:, 0].astype(int)].reshape(-1, 3, 3))
E = {k: np.concatenate(v) for k, v in E.items()}; B = {k: (v.min((0, 1)), v.max((0, 1))) for k, v in E.items()}
WALL = {k for k in E if 'wall' in (C[k] or '')}; bad = {}


def rays(t, o, d):
    """Hits of the segments o -> o + d with the triangles t: matrix (ray, triangle)."""
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1); ok = np.abs(a) > 1e-9; inv = np.where(ok, 1 / np.where(ok, a, 1), 0)
    s = o[:, None] - t[None, :, 0]; u = (s * h).sum(2) * inv; q = np.cross(s, e1); v = (q @ d) * inv; w = (q * e2).sum(2) * inv
    return ok & (u > 0) & (v > 0) & (u + v < 1) & (w > 0) & (w < 1)


low = []
for k in sorted(E):
    if C[k] not in ('door', 'opening') or want not in k: continue
    lo, hi = B[k]
    if hi[1] - lo[1] < .45: low.append(k.removeprefix(PRE)); continue           # a plain opening may leave only its sill in the GLB: no height to test
    t = E[k]; m = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); H = m[:, [0, 2]]; A = H.T @ H; w, V = np.linalg.eigh(A); n = V[:, 1] if C[k] == 'door' else V[:, 1]
    xy = t[:, :, [0, 2]].reshape(-1, 2); best = None
    for n in (V[:, 1], V[:, 0]):                                               # of the two main directions the one across the nearest wall
        s = np.array([-n[1], n[0]]); a, b = (xy @ s).min(), (xy @ s).max(); c, d = (xy @ n).min(), (xy @ n).max()
        if best is None or b - a > best[0]: best = (b - a, n, s, (a + b) / 2, (c + d) / 2, d - c)
    L, n, s, ms, mn, D = best; mid = n * mn + s * ms; r = D / 2 + .45; O = [(*(mid + s * o), lo[1] + z) for o in (-.15, 0, .15) for z in (.3, .8, 1.3, 1.8) if lo[1] + z < hi[1] - .1]; O = np.array([(q[0], q[2], q[1]) for q in O]) - np.array([n[0], 0, n[1]]) * r; d = np.array([n[0], 0, n[1]]) * 2 * r
    P = np.r_[O, O + d]; p0, p1 = P.min(0), P.max(0); got = {}
    for e, (l2, h2) in B.items():
        if e == k or (h2 < p0).any() or (l2 > p1).any(): continue
        hit = rays(E[e], O, d).any(1).sum()
        if hit >= len(O) / 3: got[e] = int(hit)
    if got: bad[k] = got; print(k.removeprefix(PRE), C[k], '| blocked by', ', '.join('%s (%s, %d/%d)' % (e.removeprefix(PRE), C[e], h, len(O)) for e, h in got.items()))
print('doors and openings:', sum(C[k] in ('door', 'opening') and want in k for k in E), 'blocked:', len(bad))
if low: print('not tested, too low in the GLB (%d):' % len(low), ', '.join(low))
print('Plain openings without a body are not in the GLB: the test walks of the web files cover them.')
