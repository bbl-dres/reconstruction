"""Provenance made uniform when the packages are joined (join.py calls fill()): file names in a source get the id of references/manifest.json in front, empty phrases say what is known, cut texts end at a whole word,
a tolerance of 0.20 m or more is never "high"; names(): types named by their size.   py uniform.py  -> what the table does with the sources of the packages"""
import collections, functools, json, math, re

import kit

LIMIT = 255                                                                          # longest text BIMCraft takes in a parameter
# short names a package may use in a source (sheet numbers, XX-S001) -> id(s) in the manifest
SHORT = kit.house.SHORT

@functools.lru_cache(None)
def assets():
    """{file name: id} of the originals in references/manifest.json."""
    A = json.loads((kit.HERE / '../../references/manifest.json').read_text(encoding='utf-8'))['assets']; out = {}
    for a in A:
        for n in [a['path'].split('/')[-1], *(a.get('originalFileNames') or [])]: out.setdefault(n, a['id'])
    return out


def find(start): return next((i for n, i in assets().items() if n.startswith(start)), None)


@functools.lru_cache(None)
def stems():
    """[(stem, id)], long ones first: names that stand in a text as they are."""
    S = {}
    for n, i in assets().items():
        s = re.sub(r'\.(?:jpe?g|png|webp|tiff?|pdf|html)$', '', n)
        if len(s) > 5 and (re.search(r'\d', s) or len(s) > 11): S.setdefault(s, i)
    return sorted(S.items(), key=lambda q: -len(q[0]))


@functools.lru_cache(None)
def ids(t):
    """Ids of the sources a text names without giving their id."""
    assets(); out = []; rest = t
    for s, i in stems():
        k = r'(?<![\w+-])%s(?![\w])' % re.escape(s) if s[-1] != ')' else r'(?<![\w+-])%s' % re.escape(s)
        if re.search(k, rest): out.append((rest.find(s), i)); rest = re.sub(k, lambda m: ' ' * len(m[0]), rest)
    for k, v in SHORT.items():
        for m in re.finditer(k, rest): i = v if v.startswith('ref-') else find(v % m.groups() if '%s' in v else v); out += [(m.start(), q) for q in (i or '').split()]
    return [i for i in dict.fromkeys(i for _, i in sorted(q for q in out if q[1])) if i not in t]


def whole(t, n=LIMIT):
    """A text longer than n signs (or cut at 250 by the kit) ends at its last whole word."""
    if len(t) < min(n, 250): return t
    t = t[:n - 4]; t = t[:max(t.rfind(c) for c in ' ;,')].rstrip(' ;,(') if re.search('[ ;,]', t) else t; return t + ' ...'


def source(t, basis=''):
    """The text of XX_Source as it goes into the model."""
    t = t.strip()
    if t in ('none', ''): t = 'no drawing or photograph; inferred from the rooms beside it'
    i = ids(t) or (ids(basis) if 'ref-' not in t else []); i = i[:9]; h = ', '.join(i); r = LIMIT - len(h) - 3; return whole(t, LIMIT) if not i else h if r < 24 else h + ' (' + whole(t, r) + ')'


def fill(M):
    """Works on the joined project (JSON) in place."""
    lib = {v['name']: v['guid'] for v in M['library'].values() if v['name'].startswith('XX_')}
    g = {k: lib['XX_' + k] for k in ('Source', 'Basis', 'Method', 'Confidence', 'Tol', 'OldId', 'RegistryId', 'TypeMark', 'RoomA', 'RoomB')}; n = collections.Counter(); by = {}
    for e in M['elements'].values():
        p = e.get('params') or {}
        if g['RegistryId'] not in p: continue
        by[p[g['RegistryId']]] = p; s, b = p.get(g['Source']) or '', p.get(g['Basis']) or ''; p[g['Source']] = source(s, b); p[g['Basis']] = whole(b); n['source changed'] += p[g['Source']] != s; n['source with an id'] += bool('ref-' in p[g['Source']]); n['elements'] += 1
        if p.get(g['Confidence']) == 'high' and float(p.get(g['Tol']) or 0) >= .2: p[g['Confidence']] = 'medium'; n['high -> medium'] += 1
    print('provenance', dict(n)); return n


# ---------------------------------------------------------------- families of the joined project: insertion points, equal types, names and sizes
AX = {'Ref. Level': ((0, 1), 2, 1), 'Center (Front/Back)': ((0, 2), 1, -1), 'Center (Left/Right)': ((1, 2), 0, 1)}      # plane of a sketch: axes of the figure, axis of the depth and its sign


class Body:
    """Forms of one type of a family that is drawn in fixed size (its only parameter is Variant): points per material, box, main material."""
    def __init__(self, fam, forms):
        import numpy as np
        self.forms = forms; pl = {p['guid']: p['name'] for p in fam['planes']}; pts, area = collections.defaultdict(list), collections.Counter()
        for a in forms:
            k = 'void' if a.get('void') else a.get('material')
            if 'mesh' in a: X = np.array(a['mesh'], float); area[k] += np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1).sum() / 2; pts[k].append(X.reshape(-1, 3)); continue
            (i, j), n, sg = AX[pl[a['host']['plane']]]; S = np.array([q['start'] for q in a['sketch']], float); E = np.array([q['end'] for q in a['sketch']], float); f, t = a['from'] * sg, a['to'] * sg
            for d in (f, t): X = np.zeros((len(S), 3)); X[:, i], X[:, j], X[:, n] = S[:, 0], S[:, 1], d; pts[k].append(X)
            area[k] += abs((S[:, 0] * E[:, 1] - E[:, 0] * S[:, 1]).sum()) + np.hypot(*(E - S).T).sum() * abs(t - f)
        self.pts = {k: np.concatenate(v) for k, v in pts.items()}; self.area = area; X = np.concatenate([v for k, v in self.pts.items() if k != 'void']); self.lo, self.hi = X.min(0), X.max(0); self.X = X; self.main = max((k for k in area if k != 'void'), key=area.get)

    def shift(self, d):
        """Move the forms by d (mm) in place."""
        for a in self.forms:
            if 'mesh' in a: a['mesh'] = [[[round(p[k] + d[k], 3) for k in range(3)] for p in t] for t in a['mesh']]; continue
            (i, j), n, sg = AX[self.name[a['host']['plane']]]; g = lambda p: [round(p[0] + d[i], 3), round(p[1] + d[j], 3)]
            for q in a['sketch']: q['start'], q['end'] = g(q['start']), g(q['end'])
            a['from'], a['to'] = round(a['from'] + sg * d[n], 3), round(a['to'] + sg * d[n], 3)

    def like(self, o, tol=10):
        """Quarter turns that lay this body on the other one with no point off by more than tol, or None."""
        import numpy as np
        from scipy.spatial import cKDTree
        if set(self.pts) != set(o.pts) or any(abs(self.area[k] - o.area[k]) > .01 * o.area[k] + 1 for k in self.area): return None
        for k in range(4):
            c, s = [(1, 0), (0, 1), (-1, 0), (0, -1)][k]; R = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]], float)
            P = [self.lo, self.hi] @ R
            if abs(np.ptp(P, 0) - (o.hi - o.lo)).max() > 8: continue
            if abs(P.min(0) - o.lo).max() > tol or abs(P.max(0) - o.hi).max() > tol: continue
            if all(max(cKDTree(o.pts[m]).query(X @ R)[0].max(), cKDTree(X @ R).query(o.pts[m])[0].max()) <= tol for m, X in self.pts.items()): return k
        return None

    def size(self):
        """Width, depth, height; of a body that stands oblique in its axes the sides of its smallest rectangle."""
        import numpy as np, shapely
        d = self.hi - self.lo; r = shapely.MultiPoint(self.X[:, :2]).minimum_rotated_rectangle
        if r.geom_type == 'Polygon' and r.area < .9 * d[0] * d[1]: c = np.array(r.exterior.coords); a, b = sorted((np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1]))), reverse=True); return a, b, d[2]
        return tuple(d)


FIXED = set()                                                                        # families names() measured


def names(M):
    """Families drawn in fixed size, after the join: a body far from its insertion point is drawn round its own middle; bodies equal to 1 cm (sides to 8 mm), also turned by quarter turns, become one type; every type has Width, Depth,
    Height and Material; types called "One size", "Standard" or "at <place>" get their size as name: width x height x depth. Two different bodies of one family with the same size stop the join: say in the type name what differs."""
    import texturen
    n = collections.Counter(); twice = []; L = {v['name']: (k, v['guid']) for k, v in M['library'].items() if v['kind'] == 'family-type'}; fam = {v['guid']: v['name'] for v in M['library'].values() if v['kind'] == 'family'}; mat = {v['guid']: v['name'] for v in M['library'].values() if v['kind'] == 'material'}
    fixed = {k for k, t in texturen.table().items() if {'once', 'phase'} & set(t[4])}; of = collections.defaultdict(list); lost = set()      # a picture laid at one place: its body keeps its axes
    for e in M['elements'].values():
        if e['category'] == 'component': of[e['type']].append(e)
    for f, q in M['families'].items():
        if not f.startswith('XX_'): continue
        T = q['types']; lib = lambda t: L['%s: %s' % (f, t)]; odd = lambda t: re.fullmatch(r'at .*|Standard|One size', t); new = {}
        if q['category'] in ('door', 'window'):
            for t, v in T.items():
                P = {a['name']: a.get('value') for a in q['parameters']} | v; new[t] = '%d x %d' % (round(P['Width']), round(P['Height'])) if t in ('Standard', 'One size') else t
        elif {a['name'] for a in q['parameters']} <= {'Variant'}:
            B, first = {}, []
            for t, v in list(T.items()):
                b = Body(q, [a for a in q['forms'] if not q['parameters'] or a.get('visible') == 'Variant = %d' % v['Variant'] or 'visible' not in a]); b.name = {p['guid']: p['name'] for p in q['planes']}; far = [max(b.lo[k], -b.hi[k], 0) for k in (0, 1)]
                if math.hypot(*far) > 750 and not {mat.get(k) for k in b.pts} & fixed and all('visible' in a for a in b.forms) >= bool(q['parameters']):
                    d = [-round((b.lo[k] + b.hi[k]) / 2) for k in (0, 1)] + [-round(b.lo[2])]; b.shift(d); b = Body(q, b.forms); n['insertion points moved'] += len(of[lib(t)[1]])
                    for e in of[lib(t)[1]]: w = math.radians(e['angle']); c, s = math.cos(w), math.sin(w); e['at'] = [round(e['at'][0] - c * d[0] + s * d[1], 3), round(e['at'][1] - s * d[0] - c * d[1], 3)]; e['offset'] = round(e['offset'] - d[2], 3)
                hit = next(((u, k) for u in first if (k := b.like(B[u])) is not None), None)
                if not hit: B[t] = b; first.append(t); continue
                u, k = hit; n['equal types united'] += 1; g = lib(u)[1]
                for e in of[lib(t)[1]]: e['type'] = g; e['angle'] = round((e['angle'] - 90 * k) % 360, 6)
                of[g] += of.pop(lib(t)[1], []); del M['library'][lib(t)[0]], T[t]; dead = {id(a) for a in b.forms}; q['forms'] = [a for a in q['forms'] if id(a) not in dead]
            S = {t: b.size() for t, b in B.items()}; V = {t: {'Width': round(w), 'Depth': round(d), 'Height': round(h), 'Material': B[t].main} for t, (w, d, h) in S.items()}
            for t in T: T[t] = {**T[t], **V[t]}; new[t] = '%d x %d x %d' % (V[t]['Width'], V[t]['Height'], V[t]['Depth']) if odd(t) else t
            v0 = V[first[0]]; q['parameters'] = [*({'name': k, 'kind': 'material' if k == 'Material' else 'length', 'value': v0[k]} for k in v0), *q['parameters']]; FIXED.add(f); n['families with size and material'] += 1
        else: new = {t: t for t in T}
        out, taken = {}, {v for t, v in new.items() if v == t}
        for t, v in T.items():
            k = new[t]
            if k != t and k in taken: twice.append('%s: "%s" becomes "%s"' % (f, t, k)); k = t
            if k != t: taken.add(k); M['library'][lib(t)[0]]['name'] = '%s: %s' % (f, k); n['types named by size'] += 1
            out[k] = v
        q['types'] = out
    if twice: raise SystemExit('types of one family with the same size and another body (%d): give the type a name that says the difference:\n  %s' % (len(twice), '\n  '.join(twice)))
    print('types', dict(n)); return n


OWN = [(r'Chimney breast|Chimneypiece|Window breast panel', 'Ornaments and mouldings')]      # families whose name leads the groups of bim_audit.py astray: (words of the name, class); add yours
CLASSES = {'columns': 'Columns and pilasters', 'pilasters': 'Columns and pilasters', 'sanitary ware': 'Sanitary ware and kitchen', 'kitchen and appliances': 'Sanitary ware and kitchen'}      # groups of bim_audit.py that share a schedule

SIDES = {}      # registry id without the prefix -> {'XX_RoomA': ..., 'XX_RoomB': ...}: sides that the outlines of the rooms cannot tell


def rooms(M):
    """XX_RoomA of the finishes and furnishings of the interior after the outlines of the rooms, and XX_Class of every component. The room that BIMCraft gives a component itself is often wrong: schedules use this parameter.
    The middle of the body decides (its storey first, then its height); a piece in or on a wall belongs to the nearest room, up to 0.45 m away. Openings: an empty side is "outside"."""
    from shapely.geometry import Point, Polygon
    from shapely import prepare
    import bim_audit
    f = kit.OUT / kit.house.ROOM_PACKAGE / 'rooms.json'
    R = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}; G = {v['name']: v['guid'] for v in M['library'].values()}; nm = {v['guid']: v['name'] for v in M['library'].values()}; n = collections.Counter(); left = []
    P = [(k, q['level'], Polygon(q['polygon']).buffer(0), q.get('floor_z'), q['ceiling_z']) for k, q in R.items()]; [prepare(p[2]) for p in P]; lev = {e['guid']: (e['name'][3:], e['elevation']) for e in M['elements'].values() if e['category'] == 'level'}; mid = {}
    base = {k: v / 1000 for k, v in lev.values()}; P = [(k, l, p, base[l] if a is None else a, b) for k, l, p, a, b in P]
    for f, q in M['families'].items():
        if f not in FIXED: continue
        for t, v in q['types'].items():
            F = [a for a in q['forms'] if 'visible' not in a or a['visible'] == 'Variant = %d' % v.get('Variant', 1)]
            if F and G.get('%s: %s' % (f, t)): b = Body(q, F); mid[G['%s: %s' % (f, t)]] = (b.lo + b.hi) / 2
    host = {e['guid']: i for i, e in M['elements'].items()}
    def at(x, y, z, l, far=.45):
        c = Point(x, y); H = [(0 if l == k[1] else 1, k[2].distance(c), k[0]) for k in P if (l == k[1] or k[3] - .3 <= z <= k[4] + .5) and k[2].distance(c) <= far]
        if far < .1: H = [h for h in H if (k := next(k for k in P if k[0] == h[2]))[3] - .3 <= z <= k[4] + .3]
        S = [h for h in H if h[0] == 0 and next(k for k in P if k[0] == h[2])[3] - 1.2 <= z] or H
        if S: return min(S, key=lambda h: (h[1], h[0]))[2]
        U = [k for k in P if far > .1 and k[3] < z and z - k[3] < 12 and k[2].distance(c) <= .45]; return max(U, key=lambda k: k[3])[0] if U else None      # over a hall of two storeys
    for i, e in M['elements'].items():
        p = e.setdefault('params', {}) if e['category'] in ('component', 'door', 'window') else None
        if p is None: continue
        s = (p.get(G['XX_WorkSet']) or '')[:2]
        if e['category'] == 'component':
            g = bim_audit.group('component', nm[e['family']], p.get(G.get('XX_ElementCode'))); c = M['families'][nm[e['family']]]['category']
            if g == 'ornaments and mouldings': g = {'furniture': 'furniture', 'casework': 'furniture', 'lighting': 'lamps', 'plumbing': 'sanitary ware'}.get(c, g)
            p[G['XX_Class']] = next((v for r, v in OWN if re.search(r, nm.get(e.get('family')) or '')), None) or CLASSES.get(g, g.capitalize()); l, z = lev[e['level']]; w = math.radians(e['angle']); c, sn = math.cos(w), math.sin(w); m = mid.get(e['type'], (0, 0, 300)); x = (e['at'][0] + c * m[0] - sn * m[1]) / 1000; y = (e['at'][1] + sn * m[0] + c * m[1]) / 1000
            if s in ('20', '21', '22'):
                r = at(x, y, (z + e['offset'] + m[2]) / 1000, l); n['in a room' if r else 'no room'] += 1
                if r: p[G['XX_RoomA']] = r
                else: left.append((p.get(G['XX_RegistryId']), round(x, 1), round(y, 1), round((z + e['offset'] + m[2]) / 1000, 1)))
        else:
            [p.setdefault(G[k], v) for k, v in SIDES.get((p.get(G['XX_RegistryId']) or '').removeprefix(kit.PRE), {}).items()]; K = ('XX_RoomA', 'XX_RoomB')[:1 if e['category'] == 'window' else 2]; h = M['elements'].get(host.get(e.get('host')))
            if not all(p.get(G[k]) for k in K) and h and 'start' in h:      # the package named no room: the outlines on both sides of the wall
                (xa, ya), (xb, yb) = h['start'][:2], h['end'][:2]; d = math.hypot(xb - xa, yb - ya); u, v = (xb - xa) / d, (yb - ya) / d; l, z = lev[h['level']]; z = (z + (h.get('base_offset') or 0) + (e.get('sill') or 0)) / 1000 + 1; side = []
                for sg in (1, -1): r = next((r for t in (.3, .5, .8) if (r := at((xa + u * e['offset']) / 1000 - v * sg * t, (ya + v * e['offset']) / 1000 + u * sg * t, z, l, .01))), None); side += [r] if r and r not in [p.get(G[q]) for q in K] + side else []
                for k in K:
                    if not p.get(G[k]) and side: p[G[k]] = side.pop(0); n['side from the outlines'] += 1; print('   side', p.get(G['XX_RegistryId']), k, p[G[k]])
            for k in K:
                if not p.get(G[k]): p[G[k]] = 'outside'; n['side ' + p[G[k]]] += 1
    print('rooms and classes', dict(n)); [print('   no room', *q) for q in left[:60]]; return left


if __name__ == '__main__':
    C = collections.Counter()
    for f in sorted(kit.OUT.glob('*/*.txt')):
        if f.stem == f.parent.name: C.update(m.encode().decode('unicode_escape') if '\\u' in m else m for m in re.findall(r'"XX_Source": "((?:[^"\\]|\\.)*)"', f.read_text(encoding='utf-8')))
    print(sum(C.values()), 'with an id before', sum(n for s, n in C.items() if 'ref-' in s), 'after', sum(n for s, n in C.items() if 'ref-' in source(s)))
    for s, n in C.most_common(400):
        if n > 3 and 'ref-' not in s: print(n, '|', source(s)[:260])
