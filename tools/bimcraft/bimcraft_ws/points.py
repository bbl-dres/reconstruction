"""Package `points`: the marker at the origin P0 and the reference points, in the locked work set 01. Tests the position first.   py points.py
The data stand in house.py (GEOREF, REFERENCE_POINTS); this file needs no change."""
import math

import house
from kit import cmd, drum, make, moved, pts, prov, solid

G = house.GEOREF; TURN = math.radians(G['rotation'])
TEXT = 'E %.3f, N %.3f (%s); height %.2f m (%s); x lies %.3f degrees counter-clockwise of grid east' % (G['eastings'], G['northings'], G['crs'], G['height'], G['vertical_datum'], G['rotation'])


ZERO = min((k for k in house.LEVELS if k.lower() not in ('site', 'roof', 'rf')), key=lambda k: abs(house.LEVELS[k]))      # the storey at z = 0, on which the markers stand


def on_map(x, y): return G['eastings'] + x * math.cos(TURN) - y * math.sin(TURN), G['northings'] + x * math.sin(TURN) + y * math.cos(TURN)


def test():
    """Prints how far GEOREF lies from the surveyed corners, and the place that the first two frame corners give."""
    P = house.REFERENCE_POINTS; assert len(P) >= 3, 'three building corners are needed'
    for n, (x, y, _), (e, k, *_), role, _, src in P: a = on_map(x, y); print('  %s (%s): model and survey differ by %.3f m (%s)' % (n, role, math.hypot(a[0] - e, a[1] - k), src))
    F = [p for p in P if p[3] == 'frame']; assert len(F) >= 2 and len(F) < len(P), 'two corners with the role "frame" and one "check" are needed'
    (xa, ya, _), (ea, na, *_), (xb, yb, _), (eb, nb, *_) = *F[0][1:3], *F[1][1:3]; r = math.atan2(nb - na, eb - ea) - math.atan2(yb - ya, xb - xa); x, y, e, n = (xa + xb) / 2, (ya + yb) / 2, (ea + eb) / 2, (na + nb) / 2      # the middle of both corners: a difference in length is shared
    print('  the first two frame corners give: eastings %.3f, northings %.3f, rotation %.3f; distance between them: model %.3f m, survey %.3f m' % (e - x * math.cos(r) + y * math.sin(r), n - x * math.sin(r) - y * math.cos(r), math.degrees(r) % 360, math.hypot(xb - xa, yb - ya), math.hypot(eb - ea, nb - na)))


def arrow(length, mat, angle=0.0, up=False):
    """Shaft and head along x, turned by angle; up: along z."""
    T = drum([(.02, .3), (.02, length - .25)], 8) + drum([(.07, length - .25), (.001, length)], 8)
    return solid(T if up else moved([[(p[2], p[0], p[1]) for p in t] for t in T], a=angle), mat)


def build(s):
    test(); tip = drum([(.001, 0), (.15, .3)], 12); say = lambda what: prov('sit-site-%s' % what[0], what[1], 1, 'placeholder', 'low', .5, what[2], what[3], lod=200, building='Site')
    s.family('Origin marker', [solid(tip, 'XX Marker, yellow'), arrow(2, 'XX Marker, red'), arrow(2, 'XX Marker, green', 90), arrow(2, 'XX Marker, blue', up=True), arrow(3, 'XX Marker, black', 90 - G['rotation'])])      # map north lies clockwise of y by the rotation
    s.family('Reference point, corner', [solid(tip, 'XX Marker, yellow')])
    s.place('Origin marker', (0, 0), ZERO, 0, say(('point-000', 'reference point P0, origin: ' + TEXT, 'position of the example is invented', house.REFERENCE_POINTS[0][5])))
    for i, (n, (x, y, z), (e, k, *_), role, where, src) in enumerate(house.REFERENCE_POINTS, 1): s.place('Reference point, corner', (x, y), ZERO, z, say(('point-%03d' % i, 'reference point %s: E %.2f, N %.2f' % (n, e, k), '%s; %s' % (role, where), src)))
    s.add(cmd('text', {'text': 'P0 = model 0, 0, 0\n' + TEXT.replace('; ', '\n'), 'at': pts([(.5, -.5)])[0], 'view': 'XX_' + ZERO}))


if __name__ == '__main__': make('points', build)
