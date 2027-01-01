"""BIM manager's audit of the model: are repeated things instanced families with types, are doors and windows real hosted openings, are names, levels, rooms, marks and records complete? Reads only.
  py bim_audit.py                      the joined model out/<id>.bimc
  py bim_audit.py FILE.bimc            another model (its FILE.glb is used if it is newer, else one is written into the result folder, 40 s)
  py bim_audit.py packages             every built package out/<package>/<package>.bimc on its own, then what two packages make double
  ... --program                        asks BIMCraft as well (30 s): fills every schedule, compares the room it gives each piece of furnishing with the outline of the rooms, lists what `purge` would take
  ... --out DIR                        result folder, default out/qs/bim-manager/<name>
Prints the table by category and the summary of the checks; writes audit.csv (every single hit: check, weight, category, family, type, element id, registry id, package, text), families.csv (all families) and audit.txt (what is printed).
Weights: high = breaks a rule of docs/modeling-guide.md or a schedule, medium = disorder a BIM manager would send back, low = to know. ok = hit of a rule with an accepted reason (list ACCEPTED below; add to it, never delete a check)."""
import collections, csv, json, math, os, re, subprocess, sys, time
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import kit
import words
from glbtool import read

PACK = kit.house.PARTS
SETNAMES = set(kit.SETS.values()); HOSTED = ('door', 'window')
NO_STOREY = ('SITE', 'RF', 'ROOF')                                          # helper levels: ground and eaves (older models say RF)
STOREY = {b: [k for k in kit.LEVELS if k.upper() not in NO_STOREY] for b in kit.BUILDINGS.values()}      # storeys of a building

# group of a thing by its element code or element word (sheet "Codes"): category of the table -> group
BY_CATEGORY = {k: g for g, K in {'doors': 'door gate', 'radiators': 'hvac-equipment', 'windows': 'window skylight', 'lamps': 'light-fixture', 'door and window dressings': 'shading-device', 'columns': 'column', 'balusters and railings': 'balustrade handrail guardrail fence', 'stairs': 'stair ramp landing', 'sanitary ware': 'sanitary-fixture', 'statues and vases': 'sculpture',
               'trees and planting': 'plant', 'furniture': 'furniture chair table bench desk shelving cabinet curtain painting', 'neighbouring buildings': 'context-building', 'walls': 'exterior-wall interior-wall retaining-wall', 'floors': 'slab foundation floor-finish', 'ceilings': 'ceiling vault', 'roofs': 'roof chimney canopy',
               'beams': 'beam', 'terrain': 'terrain lawn paving road water-feature rockwork', 'ornaments and mouldings': 'ornament wall-ornament ceiling-ornament wall-finish skirting gutter downpipe fireplace sign-or-clock fixed-furnishing garden-structure site-equipment lift equipment'}.items() for k in K.split()}
# groups of the table for names without an element word: first hit counts; (name, native category or None, words in the family name)
GROUPS = [('doors', 'door', r'^door (?!surround|casing)'), ('windows', 'window', r'^window (?!casing|blind|wall)|skylight|rooflight|borrowed light|glazing'),
          ('radiators', None, r'radiator'), ('lamps', 'lighting', r'ceiling (lamp|fan)'), ('door and window dressings', None, r'surround|casing|archivolt|parapet window|window (wall|blind)|shutter'), ('columns', 'column', r'\bcolumn\b(?! pedestal)|pillar|\bpiers?\b|colonn'), ('pilasters', None, r'pilaster|respond(?! pedestal)|quoin|lesene'),
          ('balusters and railings', 'railing', r'balust|railing|gate iron|parapet pierced|panel pierced'), ('stairs', 'stair', r'\bstairs?\b|\bsteps?\b|ramp'), ('sanitary ware', 'plumbing', r'\bwc\b|washbasin|bidet|bathtub|shower'),
          ('kitchen and appliances', None, r'kitchen|cooking|extractor|washing|pantry|boiler|hot water|fridge|oven|hood'), ('lamps', 'lighting', r'\blamps?\b|chandelier|lantern|sconce|lighting|wall light'),
          ('statues and vases', None, r'statue|putto|urn\b|jar\b|planter|trough|finial|fragment|bust'), ('trees and planting', None, r'^(tree|palm|shrub|plant|hedge|ivy|vine)\b'), ('furniture', 'furniture', r'piano|curtain|rug\b'), ('furniture', 'casework', r'$^'),
          ('neighbouring buildings', None, r'context|^car'), ('walls', 'wall', r'^wall (corner|filling)|stair core'), ('floors', 'floor', r'$^'), ('ceilings', 'ceiling', r'^vault|^ceiling'), ('roofs', 'roof', r'chimney|vent|roof'), ('beams', 'beam', r'beam|joist|rafters'),
          ('rooms', 'room', r'$^'), ('terrain', 'toposolid', r'kerb|rock|ground|fountain'), ('ornaments and mouldings', None, r'.')]
# what the class (category of the family, IFC class) of a thing has to be
CLASS = [(r'^XX_Door (?!surround)', ('door', 'IFCDOOR')), (r'^XX_(Kerb|Coping)\b', ('IFCCOVERING', 'IFCSLAB', 'IFCWALL', 'IFCBUILDINGELEMENTPROXY', 'IFCCIVILELEMENT')), (r'^XX_(Statue|Putto|Urn|Jar|Planter|Niche statue|Trough|Ball finial|Finial)', ('furniture', 'IFCFURNISHINGELEMENT', 'IFCFURNITURE')),
         (r'lamp|chandelier|lantern', ('lighting', 'IFCLIGHTFIXTURE')), (r'^XX_(Washing machine|Cooking block|Extractor hood)', ('equipment', 'plumbing', 'IFCELECTRICAPPLIANCE')), (r'rain pipes?|downpipes?|gutter', ('IFCPIPESEGMENT', 'IFCCOVERING')),
         (r'^XX_(Tree|Palm|Shrub|Hedge|Ivy|Vine|Plant)\b', ('IFCGEOGRAPHICELEMENT',)), (r'Wire mesh|Joist|Beam pergola', ('IFCMEMBER', 'IFCRAILING', 'IFCPLATE', 'IFCBUILDINGELEMENTPROXY')), (r'^XX_Radiator (?!cabinet|cover)', ('IFCSPACEHEATER',)),
         (r'[Pp]ilaster|Column (?!pedestal)|^XX_Pillar', ('IFCCOLUMN',)), (r'^XX_Chimneypiece', ('IFCCOVERING', 'IFCFURNISHINGELEMENT')), (r'^XX_(Bathtub|Bidet|WC|Washbasin|Shower)', ('plumbing',)), (r'^XX_Stair (runner|wall)', ('IFCCOVERING', 'IFCWALL')), (r'^XX_(Parapet|Panel) pierced|^XX_Iron bars', ('IFCRAILING',)), (r'steel frame|^XX_Arbour frame', ('IFCMEMBER', 'IFCBEAM')),
         (r'^XX_Podium', ('IFCSLAB', 'IFCFURNITURE')), (r'^XX_Wall filling', ('IFCWALL',))]
ACCEPTED = [  # (check, family pattern, reason)
    ('types', r'^XX_(Skirting|Cove|Dado|Panelling|Cornice|Wall (paint|tiling|filling)|Ceiling|Coping|Curtain|Chimney)', 'cut to one place on the building'),
    ('types', r'^XX_(Context House|Tree|Hedge|Shrub)', 'variants of one species or neighbour'),
    ('repeat', r'^XX_(Pilaster|Pier|Column|Capital|Console|Chimneypiece|Armchair|Chair|Table|Sofa|Bed|Cabinet|Chandelier|Lamp|Lantern|Stove|Dado|Panelling|Cornice|Skirting|Door|Window|Tree|Shrub|Hedge|Plant|Context|Gate|Urn|Shelf|Kitchen|Radiator)', 'legs, leaves, mouldings or leading of one thing')]
COLS = ['check', 'weight', 'category', 'family', 'type', 'element', 'registry', 'package', 'text']


# ---------------------------------------------------------------- reading
class Model:
    def __init__(self, path, tmp, name=''):
        self.path = Path(path).resolve(); self.name = name or self.path.stem; self.M = M = json.loads(self.path.read_text(encoding='utf-8')); self.size = self.path.stat().st_size
        self.lib = {v['guid']: v for v in M['library'].values()}; self.nm = lambda g: (self.lib.get(g) or {}).get('name'); E = M['elements']; self.lev = {e['guid']: (e['name'].replace('XX_', ''), e['elevation'] / 1000) for e in E.values() if e['category'] == 'level'}
        g = self.path.with_suffix('.glb')
        if not g.exists() or g.stat().st_mtime < self.path.stat().st_mtime - 1:
            g = Path(tmp).resolve() / (self.path.stem + '.glb')
            if not g.exists() or g.stat().st_mtime < self.path.stat().st_mtime: print('geometry ->', g, flush=True); r = subprocess.run([str(kit.CLI), 'convert', str(self.path), str(g)], capture_output=True, text=True, errors='replace'); assert r.returncode == 0, (r.stdout + r.stderr)[-500:]
        self.mesh = self._mesh(g); self.E = {}
        for k, e in E.items():
            if e['category'] in ('level', 'project', 'view3d', 'schedule', 'elevation', 'section', 'roomseparator', 'plan', 'sheet', 'text'): continue
            t = self.nm(e.get('type')) or ''; f = self.nm(e.get('family')) or ''; P = {self.nm(a): b for a, b in (e.get('params') or {}).items()}
            host = E.get(self._byguid.get(e.get('host'))) if e.get('host') else None; L = self.lev.get(e.get('level') or (host or {}).get('level')) or ('', None)
            self.E[k] = dict(e, id=k, P=P, fam=f, typ=t[len(f) + 2:] if f and t.startswith(f + ': ') else t, lev=L, hostid=self._byguid.get(e.get('host')), T=self.mesh.get(k))
        self.F = M['families']

    @property
    def _byguid(self):
        if not hasattr(self, '_bg'): self._bg = {e['guid']: k for k, e in self.M['elements'].items()}
        return self._bg

    def _mesh(self, p):
        g, b = read(p); W = {5126: '<f4', 5125: '<u4', 5123: '<u2'}; out = collections.defaultdict(list)
        def acc(i): a = g['accessors'][i]; v = g['bufferViews'][a['bufferView']]; c = {'SCALAR': 1, 'VEC3': 3}[a['type']]; return np.frombuffer(b, W[a['componentType']], a['count'] * c, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, c)
        for n in g['nodes']:
            if 'mesh' in n:
                for m in g['meshes'][n['mesh']]['primitives']: P = acc(m['attributes']['POSITION']).astype(float); out[str(n['extras']['id'])].append(np.c_[P[:, 0], -P[:, 2], P[:, 1]][acc(m['indices']).reshape(-1, 3).astype(int)])
        return {k: np.concatenate(v) for k, v in out.items()}


def bounds(T): X = T.reshape(-1, 3); return X.min(0), X.max(0)


# ---------------------------------------------------------------- shapes
class Shape:
    """Form of a body whatever its place, its turn about the vertical and its mirror image."""
    def __init__(self, T):
        X = np.unique(T.reshape(-1, 3).round(4), axis=0); a = T[:, 1] - T[:, 0]; b = T[:, 2] - T[:, 0]; A = np.linalg.norm(np.cross(a, b), axis=1) / 2; self.n = len(T); self.area = A.sum(); c = (T.mean(1) * A[:, None]).sum(0) / max(self.area, 1e-12); z0 = X[:, 2].min(); self.h = np.ptp(X[:, 2])
        self.X = X - [c[0], c[1], z0]; self.r = np.hypot(self.X[:, 0], self.X[:, 1]); o = np.lexsort((self.r.round(3), self.X[:, 2].round(3))); self.X, self.r = self.X[o], self.r[o]; self.R = self.r.max(); self.key = np.array([self.area, self.h, self.R, np.sort(self.r).mean(), self.X[:, 2].mean()])

    def like(self, o, tol=.004):
        """'' (different), 'same' or 'mirrored'"""
        if abs(self.h - o.h) > tol or abs(self.R - o.R) > tol or abs(self.area - o.area) > .012 * max(self.area, o.area) or abs(self.key[4] - o.key[4]) > .02 + .1 * self.h: return ''
        i = int(np.argmax(self.r)); a = math.atan2(self.X[i, 1], self.X[i, 0]); C = np.where((abs(o.r - self.r[i]) < tol) & (abs(o.X[:, 2] - self.X[i, 2]) < tol))[0][:24]
        for s, name in ((1, 'same'), (-1, 'mirrored')):
            K = cKDTree(self.X)
            for j in C:
                Y = o.X * [1, s, 1]; t = a - math.atan2(Y[j, 1], Y[j, 0]); c, d = math.cos(t), math.sin(t); Z = np.c_[Y[:, 0] * c - Y[:, 1] * d, Y[:, 0] * d + Y[:, 1] * c, Y[:, 2]]
                if K.query(Z)[0].max() < tol * 1.6 and cKDTree(Z).query(self.X)[0].max() < tol * 1.6: return name
        return ''


def parts(T):
    """Separate bodies of a mesh."""
    X, i = np.unique(T.reshape(-1, 3).round(4), axis=0, return_inverse=True); F = i.reshape(-1, 3); g = coo_matrix((np.ones(len(F) * 2), (np.r_[F[:, 0], F[:, 1]], np.r_[F[:, 1], F[:, 2]])), (len(X), len(X))); n, c = connected_components(g, False); l = c[F[:, 0]]; return [T[l == k] for k in range(n)] if n <= 1500 else []


def hits(T, a, b):
    """Crossings of the segment a-b with triangles, as shares of its length."""
    d = b - a; e, k = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; x = np.cross(d, k); D = (e * x).sum(1); D = np.where(abs(D) < 1e-12, 1e-12, D); z = a - T[:, 0]; U = (z * x).sum(1) / D; Q = np.cross(z, e); V = (Q @ d) / D; t = (k * Q).sum(1) / D; return t[(U > 1e-6) & (V > 1e-6) & (U + V < 1 - 1e-6) & (t > 0) & (t < 1)]


def group(cat, fam, code=None):
    n = re.sub(r'^XX[_ ]', '', fam).lower()
    if cat == 'component' and (K := words.codes(fam, code)):
        if words.word(fam) == 'pilaster' or code in ('E04.3', 'E04.4'): return 'pilasters'
        if words.word(fam) == 'radiator' or code == 'E38.1': return 'radiators'
        V = {BY_CATEGORY.get(k) for c in K for k in words.CODES[c]['category']}
        if len(V) == 1 and None not in V: return V.pop()
    for g, c, r in GROUPS:
        if cat not in ('component',) and c == cat: return g
        if cat == 'component' and fam and re.search(r, n): return g
    return cat


def groupof(m, e):
    if e['category'] != 'component': return group(e['category'], '')
    c = m.F[e['fam']]['category'] if e['fam'] in m.F else 'generic'; g = group('component', e['fam'], e['P'].get('XX_ElementCode'))
    if g == 'ornaments and mouldings' and c in ('furniture', 'casework', 'lighting', 'plumbing'): return {'furniture': 'furniture', 'casework': 'furniture', 'lighting': 'lamps', 'plumbing': 'sanitary ware'}[c]
    return g


# ---------------------------------------------------------------- checks
class Audit:
    def __init__(self, m, package=''): self.m, self.pack, self.rows = m, package, []; self.run()

    def hit(self, check, weight, text, e=None, fam='', typ=''):
        if e: fam, typ = e['fam'], e['typ']
        for c, r, why in ACCEPTED:
            if c == check and re.search(r, fam or typ): weight = 'ok'; text += ' [accepted: %s]' % why; break
        self.rows.append([check, weight, groupof(self.m, e) if e else group('component', fam) if fam else '', fam, typ, e['id'] if e else '', (e['P'].get('XX_RegistryId') or '').replace(kit.PRE, '') if e else '', self.pack, text])

    def run(self):
        m = self.m; E = m.E; self.C = collections.defaultdict(list); self.byfam = collections.defaultdict(list); self.bytype = collections.defaultdict(list)
        for e in E.values():
            self.C[groupof(m, e)].append(e)
            if e['fam']: self.byfam[e['fam']].append(e); self.bytype[e['fam'], e['typ']].append(e)
        for f in (self.solids, self.unused, self.names, self.typecount, self.shapes, self.repeats, self.openings, self.classes, self.size, self.records, self.levels, self.double, self.origin, self.marks): t = time.time(); f(); self.t = getattr(self, 't', []) + ['%s %.1f s' % (f.__name__, time.time() - t)]

    def unused(self):
        for n, f in self.m.F.items():
            if n not in self.byfam: self.hit('unused', 'low', 'family without an instance (%d types)' % len(f['types']), fam=n); continue
            for t in f['types']:
                if (n, t) not in self.bytype: self.hit('unused', 'low', 'type without an instance', fam=n, typ=t)

    def names(self):
        S = collections.defaultdict(set); stem = collections.defaultdict(set)
        for n in self.byfam:
            if not re.match(r'XX_[A-Z]', n): self.hit('name', 'medium', 'family without the prefix XX_', fam=n)
            q = re.sub(r'^XX_', '', n); S[' '.join(sorted(re.sub(r's\b', '', w) for w in q.lower().split()))].add(n)
            r = re.sub(r'( |-)(\d[\d.]*[a-z]?(-\d+)?( [a-z ]+)?|[a-z]|[NSEW]{1,2}\d*[a-z]?|pt\d.*|p\d.*|(north|south|east|west|left|right)( (east|west))?|bay \d+|north [a-z]+|south [a-z]+)$', '', q)
            if r != q: stem[r].add(n)
        for k, v in S.items():
            if len(v) > 1: self.hit('name', 'medium', 'names that differ by a plural or the order only: ' + ', '.join(sorted(v)), fam=sorted(v)[0])
        one = collections.defaultdict(set); [one[' '.join(n[3:].split()[:2])].add(n) for n, L in self.byfam.items() if len(L) == 1 and n.startswith('XX_')]
        for k, v in one.items():
            if len(v) > 2 and not any(v <= {q for q in w} for w in stem.values() if len(w) > 1): stem[k] |= v
        for k, v in stem.items():
            if len(v) > 1: self.hit('numbered', 'high' if len(v) > 5 else 'medium', '%d families numbered or named by place, one instance each: %s' % (len(v), ', '.join(sorted(v))), fam='XX_' + k)
        ty = collections.defaultdict(set)
        for c, T in self.m.M['types'].items():
            for t in T: ty[c, re.sub(r'\W', '', t.lower())].add(t)
        for (c, _), v in ty.items():
            if len(v) > 1: self.hit('name', 'medium', '%s types that differ by a capital or a space: %s' % (c, ', '.join(sorted(v))))
        for (f, t), L in self.bytype.items():
            c = self.m.F[f]['category'] if f in self.m.F else ''; P = self.values(f, t)
            if re.fullmatch(r'(standard|\d{7}.*|type ?\d*|default)', t.lower()): self.hit('type name', 'medium' if len(L) > 1 or c in HOSTED else 'low', '%s, %d instances: name says nothing' % (t, len(L)), fam=f, typ=t)
            elif c in HOSTED:
                q = re.match(r'(\d+) x (\d+)', t)
                if not q: self.hit('type name', 'medium', 'door or window type not named by width x height', fam=f, typ=t)
                elif abs(float(q[1]) - (P.get('Width') or 0)) > 1 or abs(float(q[2]) - (P.get('Height') or 0)) > 1: self.hit('type name', 'high', 'name %s, parameters %s x %s' % (t, P.get('Width'), P.get('Height')), fam=f, typ=t)

    def values(self, f, t): q = self.m.F.get(f) or {'parameters': [], 'types': {}}; return {a['name']: a.get('value') for a in q['parameters']} | (q['types'].get(t) or {})

    def typecount(self):
        for f, L in self.byfam.items():
            T = {e['typ'] for e in L}
            if len(T) >= 3 and len(T) == len(L): self.hit('types', 'medium', '%d types, one instance each' % len(T), fam=f)

    def shapes(self):
        S = [(k, Shape(max((e['T'] for e in L if e['T'] is not None), key=len)), L) for k, L in self.bytype.items() if any(e['T'] is not None for e in L)]; S.sort(key=lambda q: q[1].area); self.S = S; A = [q[1].area for q in S]; up = list(range(len(S))); far = {}
        def top(i):
            while up[i] != i: i = up[i]
            return i
        for i, (k, s, _) in enumerate(S):
            j = i + 1
            while j < len(S) and A[j] <= A[i] * 1.012 + 1e-6:
                w = s.like(S[j][1])
                if w: far[i, j] = w; up[top(j)] = top(i)
                j += 1
        G = collections.defaultdict(list); [G[top(i)].append(i) for i in range(len(S))]; self.twins = 0
        for g in G.values():
            if len(g) < 2: continue
            K = [S[i][0] for i in g]; F = {k[0] for k in K}; mir = any(far.get((a, b)) == 'mirrored' for a in g for b in g); n = sum(len(S[i][2]) for i in g); self.twins += len(g) - 1; mat = {tuple(sorted(self.mats(*k))) for k in K}; txt = '%d instances; %s%s: %s' % (n, 'mirrored pair' if mir else 'same body', '' if len(mat) == 1 else ', other material or colour', '; '.join('%s | %s' % k for k in K))
            hosted = any((self.m.F.get(f) or {}).get('category') in HOSTED for f in F)
            if len(F) > 1: self.hit('twin families', 'low' if hosted and len(mat) > 1 else 'high', txt, fam=sorted(F)[0], typ=K[0][1])
            elif len(mat) == 1: self.hit('twin types', 'low' if hosted else 'medium', txt, fam=K[0][0], typ=K[0][1])

    def mats(self, f, t):
        q = self.m.F.get(f) or {'forms': [], 'types': {}}; v = (q['types'].get(t) or {}).get('Variant'); P = self.values(f, t); return {P.get(a.get('material')) or a.get('material') for a in q['forms'] if not a.get('void') and (v is None or a.get('visible') in (None, 'Variant = %s' % v))}

    def repeats(self):
        for (f, t), s, L in self.S:
            if L[0]['category'] != 'component': continue
            P = [p for p in parts(max((e['T'] for e in L if e['T'] is not None), key=len)) if len(p) >= 10]
            if len(P) < 3: continue
            Q = collections.defaultdict(list)
            for p in P: lo, hi = bounds(p); d = np.sort(hi[:2] - lo[:2]); Q[len(p), round(hi[2] - lo[2], 2)].append((p, Shape(p)))
            best = 0, None
            for (n, h), v in Q.items():
                if len(v) < 3 or h < .10: continue
                k = sum(bool(v[0][1].like(q)) for _, q in v)
                if k > best[0]: lo, hi = bounds(v[0][0]); best = k, (hi - lo).round(2).tolist()
            if best[0] >= 3: self.hit('repeat', 'medium' if best[0] >= 4 and len(L) == 1 and max(best[1]) >= .4 else 'low', '%d equal bodies of about %s m inside one body, %d instance(s) of it' % (best[0], ' x '.join('%.2f' % v for v in best[1]), len(L)), L[0])

    def openings(self):
        E = self.m.E; box = {k: bounds(e['T']) for k, e in E.items() if e['T'] is not None}; solid = [k for k, e in E.items() if k in box and (e['category'] in ('wall', 'floor', 'roof') or re.search(r'Wall (corner|filling|paint|tiling)|Panelling|lining|Dado', e['fam']))]; LO = np.array([box[k][0] for k in solid]).reshape(-1, 3); HI = np.array([box[k][1] for k in solid]).reshape(-1, 3); per = collections.defaultdict(list); self.cut = collections.Counter(); self.at = {}
        for e in E.values():
            if e['category'] not in HOSTED: continue
            w = E.get(e['hostid'] or '')
            if not w: self.hit('host', 'high', 'door or window without a wall', e); continue
            P = self.values(e['fam'], e['typ']) | {k: v for k, v in e['P'].items() if k in ('Width', 'Height', 'Floor Offset')}; W, H = (P.get('Width') or 0) / 1000, (P.get('Height') or 0) / 1000
            if W and H and not w.get('arc'): a_, b_ = np.array(w['start']) / 1000, np.array(w['end']) / 1000; self.at[e['id']] = np.r_[a_ + (b_ - a_) / np.linalg.norm(b_ - a_) * e['offset'] / 1000, (e['lev'][1] or 0) + ((w.get('base_offset') or 0) + (e.get('sill') or 0) + (P.get('Threshold') or 0) + (P.get('Floor Offset') or 0)) / 1000 + H / 2]
            if not W or not H: self.hit('parameter', 'high', 'no Width or Height', e); continue
            if not any(f.get('void') for f in (self.m.F.get(e['fam']) or {'forms': []})['forms']): self.hit('host', 'high', 'family without a void: does not cut the wall', e)
            if w.get('arc') or w['T'] is None: self.cut['not tested'] += 1; continue
            a, b = np.array(w['start']) / 1000, np.array(w['end']) / 1000; L = np.linalg.norm(b - a); u = (b - a) / L; n = np.array([-u[1], u[0]]); o = e['offset'] / 1000; lo, hi = box[w['id']]; zb = (e['lev'][1] or 0) + (w.get('base_offset') or 0) / 1000 + (e.get('sill') or 0) / 1000 + (P.get('Floor Offset') or 0) / 1000 + (P.get('Threshold') or 0) / 1000; zb = (box[e['id']][0][2] + box[e['id']][1][2] - H) / 2 if e['id'] in box and abs(sum(q[2] for q in box[e['id']]) / 2 - zb - H / 2) > .5 else zb; per[w['id']].append((o - W / 2, o + W / 2, zb, zb + H, e))
            if o - W / 2 < -.02 or o + W / 2 > L + .02: self.hit('host', 'medium', 'reaches %.0f mm past the end of its wall' % (1000 * max(W / 2 - o, o + W / 2 - L)), e)
            if zb + H > hi[2] + .02: self.hit('host', 'medium', 'reaches %.0f mm over the head of its wall' % (1000 * (zb + H - hi[2])), e)
            half = max(abs((np.array([[lo[0], lo[1]], [hi[0], lo[1]], [lo[0], hi[1]], [hi[0], hi[1]]]) - a) @ n)) if abs(u).max() > .999 else self.m.M['types']['wall'].get(w['typ'], {}).get('thickness', 600) / 2000 + .05; bad, other = 0, collections.Counter()
            for s, z in ((0, .5), (-.35, .3), (.35, .3), (-.3, .6), (.3, .6)):
                c = np.r_[a + u * (o + s * W), zb + z * H]; p, q = c - np.r_[n * (half + .25), 0], c + np.r_[n * (half + .25), 0]; bad += len(hits(w['T'], p, q)) > 0; l, h = np.minimum(p, q), np.maximum(p, q)
                for i in np.where(((LO <= h) & (HI >= l)).all(1))[0]:
                    if solid[i] != w['id'] and len(hits(E[solid[i]]['T'], p, q)): other[solid[i]] += 1
            self.cut['cut' if not bad else 'not cut'] += 1
            if bad: self.hit('host', 'high' if bad > 2 else 'medium', 'its wall %s still stands in the opening (%d of 5 rays)' % (w['P'].get('XX_RegistryId', w['id']).replace(kit.PRE, ''), bad), e)
            for k, c in other.items():
                if c >= 2 and 'back wall of a niche' in (E[k]['P'].get('XX_Part') or ''): self.hit('niche', 'medium', 'a niche made as a door opening through the wall and a second wall %s behind it: counts as a door in schedule and IFC' % k, e)
                elif c >= 2: q = E[k]; self.hit('blocked', 'high' if c >= 4 else 'medium', 'another body stands before or in the opening (%d of 5 rays): %s %s %s' % (c, k, q['fam'] or q['typ'], (q['P'].get('XX_RegistryId') or '').replace(kit.PRE, '')), e)
        for k, L in per.items():
            L.sort(key=lambda q: q[0])
            for i, p in enumerate(L):
                for q in L[i + 1:]:
                    if q[0] < p[1] - .01 and q[2] < p[3] - .01 and p[2] < q[3] - .01: self.hit('double', 'high', 'two openings of one wall overlap: with %s %s' % (q[4]['id'], q[4]['fam']), p[4])
        D = [e for e in E.values() if e['category'] in HOSTED]
        for e in E.values():                                                 # leaves that are components
            if e['category'] != 'component' or not re.match(r'XX_Door(,| (?!surround))|XX_(Window (?!casing|wall|blind)|Skylight)', e['fam']) or e['id'] not in box: continue
            lo, hi = box[e['id']]; c = (lo + hi) / 2; near = [E[k] for k, p in self.at.items() if (abs(p - c) < (.8, .8, .9)).all()] or [d for d in D if d['P'].get('XX_RegistryId') == (e['P'].get('XX_RegistryId') or '').removesuffix('-leaf') + '-opening']; self.hit('door as component', 'high' if 'Door' in e['fam'] else 'medium', 'leaf is a loose component, not a hosted door; opening: %s' % (', '.join('%s %s' % (d['id'], d['fam']) for d in near) or 'none found'), e)

    def classes(self):
        for f, L in self.byfam.items():
            q = self.m.F.get(f)
            if not q: continue
            c, i = q['category'], (q.get('ifc') or {}).get('class', '')
            known = words.one('ifcClass', f, next((e['P'].get('XX_ElementCode') for e in L if e['P'].get('XX_ElementCode')), None))      # the element code first, then the element word of the family
            if known and (i or c == 'generic'):
                if i != known.upper(): self.hit('class', 'medium', 'IFC %s; the sheet Codes says %s; %d instances' % (i or '-', known, len(L)), fam=f)
                continue
            for r, ok in CLASS:
                if re.search(r, f):
                    if c not in ok and (i not in ok if i or not self.pack else False): self.hit('class', 'medium', 'category %s, IFC %s; expected %s; %d instances' % (c, i or '-', ' or '.join(ok), len(L)), fam=f)
                    break
            else:
                if i == 'IFCBUILDINGELEMENTPROXY': self.hit('class', 'low', 'IFC proxy, %d instances' % len(L), fam=f)
        G = collections.defaultdict(lambda: collections.defaultdict(set))
        for f in self.byfam:
            if f in self.m.F and (self.m.F[f].get('ifc') or {}).get('class'): G[re.sub(r'^XX_', '', f).split()[0]][self.m.F[f]['ifc']['class']].add(f)
        for w, v in G.items():
            if len(v) > 1: self.hit('class', 'low', 'one kind of thing in several IFC classes: ' + '; '.join('%s: %s' % (k[3:], ', '.join(sorted(x))) for k, x in sorted(v.items())), fam='XX_' + w)

    def size(self):
        for f, L in self.byfam.items():
            q = self.m.F.get(f)
            if not q or L[0]['category'] in HOSTED: continue
            p = {a['name'] for a in q['parameters']}
            if not p & {'Width', 'Height', 'Length', 'Depth', 'Diameter'}: self.hit('parameter', 'medium' if q['category'] in ('furniture', 'casework', 'plumbing', 'lighting') else 'low', 'no size parameter (only %s), %d types, %d instances' % (', '.join(sorted(p)) or 'none', len({e['typ'] for e in L}), len(L)), fam=f)
            for t in {e['typ'] for e in L}:
                z = [int(v) for v in re.findall(r'\d{3,5}', re.split(r'(?:cap|rising|reveal|plinth)', t)[0])]; T = self.bytype[f, t][0]['T']
                if len(z) < 2 or T is None or ' x ' not in t: continue
                a = math.radians(-(self.bytype[f, t][0].get('angle') or 0)); X = T.reshape(-1, 3) * 1000; d = np.ptp(np.c_[X[:, 0] * math.cos(a) - X[:, 1] * math.sin(a), X[:, 0] * math.sin(a) + X[:, 1] * math.cos(a), X[:, 2]], 0)
                if any(min(abs(d - v)) > max(120, .15 * v) for v in z[:3]): self.hit('type name', 'low', 'name says %s, body measures %s' % (t, ' x '.join('%d' % v for v in d)), fam=f, typ=t)

    def records(self):
        for e in self.m.E.values():
            P = e['P']; miss = [k for k in ('XX_RegistryId', 'XX_WorkSet', 'XX_Building', 'XX_Part', 'XX_Source', 'XX_Method', 'XX_Confidence', 'XX_Basis') if not P.get(k)]
            if miss: self.hit('record', 'low' if miss == ['XX_Basis'] else 'high', 'empty: ' + ', '.join(miss), e)
            if P.get('XX_WorkSet') and P['XX_WorkSet'] not in SETNAMES: self.hit('record', 'high', 'unknown work set ' + P['XX_WorkSet'], e)
            if e['lev'][1] is None and e['category'] != 'toposolid': self.hit('level', 'high', 'no level', e)

    def levels(self):
        lv = {n: z for n, z in self.m.lev.values()}; away = collections.defaultdict(list)
        for e in self.m.E.values():
            n, z = e['lev']; ws = (e['P'].get('XX_WorkSet') or '  ')[:2]
            if z is None or e['T'] is None or e['category'] == 'toposolid' or ws in ('40', '41', '50', *kit.house.NOT_EXPORTED): continue
            b = e['P'].get('XX_Building') or ''; lo, hi = bounds(e['T'])
            fam = b
            if fam not in STOREY: continue
            S = [q for q in STOREY[fam] if q in lv]; lo, hi = bounds(e['T']); lo, hi = lo[2], hi[2]; mid = (lo + hi) / 2
            if n.upper() in NO_STOREY: top = lv[STOREY[fam][0]] + 1.5 if n.upper() == 'SITE' else 1e9
            else: i = S.index(n) if n in S else None; top = lv[S[i + 1]] if i is not None and i + 1 < len(S) else 1e9
            if mid > top + .35: r = [q for q in S if lv[q] <= mid + .1]; self.hit('level', 'medium', 'on %s (%.2f) but stands %.2f to %.2f: belongs to %s' % (n, z, lo, hi, r[-1] if r else '?'), e)
            elif hi < z - .6: r = [q for q in S if lv[q] <= mid + .1]; self.hit('level', 'medium', 'on %s (%.2f) but lies %.2f to %.2f: belongs to %s' % (n, z, lo, hi, r[-1] if r else S[0]), e)
        for (b, n), L in away.items(): L.sort(key=lambda q: -abs(q[0])); self.hit('level', 'medium' if len(L) > 4 else 'low', '%d elements of the %s on level %s stand up to %.1f m from it: a schedule names the wrong storey' % (len(L), b, n, L[0][0]), L[0][1])

    def double(self):
        G = collections.defaultdict(list); B = []
        for e in self.m.E.values():
            if e['T'] is None: continue
            lo, hi = bounds(e['T']); B.append((e, lo, hi))
            if e['category'] == 'component': G[e['fam'], *(np.r_[lo, hi] * 50).round().astype(int)].append(e)
        for v in G.values():
            if len(v) > 1: self.hit('double', 'high', 'stands %d times in one place: %s' % (len(v), ', '.join(q['id'] for q in v)), v[0])
        LO, HI = np.array([b[1] for b in B]), np.array([b[2] for b in B]); V = np.maximum(HI - LO, .005).prod(1); seen = {tuple(sorted(q['id'] for q in v)) for v in G.values() if len(v) > 1}
        for i, (e, lo, hi) in enumerate(B):
            if e['category'] in ('toposolid', 'room'): continue
            k = np.maximum(np.minimum(HI, hi) - np.maximum(LO, lo), 0).prod(1); iou = k / (V + V[i] - k)
            for j in np.where(iou > .80)[0]:
                q = B[j][0]
                if j <= i or q['category'] in ('toposolid', 'room') or tuple(sorted((e['id'], q['id']))) in seen or {e['category'], q['category']} & set(HOSTED) and {e['category'], q['category']} & {'wall'}: continue
                ga, gb = groupof(self.m, e), groupof(self.m, q)
                if ga == gb or e['category'] == q['category'] != 'component': self.hit('double', 'medium', 'fills the same box as %s %s | %s (%.0f %%)' % (q['id'], q['fam'], q['typ'], 100 * iou[j]), e)

    def solids(self):
        W = [(e, *bounds(e['T'])) for e in self.m.E.values() if e['category'] == 'wall' and e['T'] is not None]; rng = np.random.default_rng(1); self.inside = [0, 0, 0]
        def within(T, X):                                                    # points in a closed mesh: crossings of an upright ray
            A, B, C = T[:, 0], T[:, 1], T[:, 2]; n = np.zeros(len(X), int); d = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (B[:, 1] - A[:, 1]); k = abs(d) > 1e-9; A, B, C, d = A[k], B[k], C[k], d[k]
            for i, p in enumerate(X): u = ((p[0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (p[1] - A[:, 1])) / d; v = ((B[:, 0] - A[:, 0]) * (p[1] - A[:, 1]) - (p[0] - A[:, 0]) * (B[:, 1] - A[:, 1])) / d; m = (u >= 0) & (v >= 0) & (u + v <= 1); n[i] = (A[m, 2] + u[m] * (B[m, 2] - A[m, 2]) + v[m] * (C[m, 2] - A[m, 2]) > p[2]).sum()
            return n % 2 == 1
        for e in self.m.E.values():
            if not re.match(r'XX_Wall (corner|filling)', e['fam']) or e['T'] is None: continue
            lo, hi = bounds(e['T']); X = lo + rng.random((160, 3)) * (hi - lo); X = X[within(e['T'], X)]
            if len(X) < 10: continue
            c = np.zeros(len(X), bool); who = []
            for w, a, b in W:
                if (a < hi).all() and (b > lo).all(): i = within(w['T'], X); c |= i; i.mean() > .1 and who.append('%s (%d %%)' % (w['id'], 100 * i.mean()))
            V = np.prod(hi - lo) * len(X) / 160; self.inside[0] += 1; self.inside[1] += c.mean() > .25; self.inside[2] += V * c.mean()
            if c.mean() > .25: self.hit('solid twice', 'medium' if c.mean() > .6 else 'low', '%d %% of this body lies inside native walls: %s; %.1f m3 counted twice' % (100 * c.mean(), ', '.join(who[:4]), V * c.mean()), e)

    def origin(self):
        far = collections.defaultdict(list)
        for e in self.m.E.values():
            if e['category'] != 'component' or e['T'] is None: continue
            lo, hi = bounds(e['T']); a = np.array(e['at']) / 1000; d = np.linalg.norm(np.maximum(np.maximum(lo[:2] - a, a - hi[:2]), 0))
            if d > .75: far[e['fam']].append((d, e))
        self.far = sum(map(len, far.values())); self.zero = sum(e['at'] == [0, 0] for v in far.values() for _, e in v)
        for f, v in far.items(): v.sort(key=lambda q: -q[0]); self.hit('insertion point', 'medium' if v[0][1]['P'].get('XX_WorkSet', '')[:2] in ('10', '20', '21', '22') else 'low', '%d of %d instances: insertion point up to %.1f m beside the body%s; the program finds the room of a component by this point' % (len(v), len(self.byfam[f]), v[0][0], ' (project origin)' if v[0][1]['at'] == [0, 0] else ''), v[0][1])

    def marks(self):
        R = collections.Counter(e['P'].get('XX_RegistryId') for e in self.m.E.values()); M = collections.Counter(e.get('mark') for e in self.m.E.values() if e['category'] in HOSTED); T = collections.defaultdict(set); K = collections.defaultdict(set)
        for e in self.m.E.values():
            if R[e['P'].get('XX_RegistryId')] > 1: self.hit('mark', 'high', 'registry id used %d times' % R[e['P'].get('XX_RegistryId')], e)
            if e['category'] in HOSTED:
                if not e.get('mark') or M[e['mark']] > 1: self.hit('mark', 'high', 'mark empty or used twice: %s' % e.get('mark'), e)
                if not e['P'].get('XX_TypeMark'): self.hit('mark', 'medium', 'no type mark', e)
                else: T[e['category'], e['P']['XX_TypeMark']].add((e['fam'], e['typ'])); K[e['fam'], e['typ']].add(e['P']['XX_TypeMark'])
                if e['category'] == 'door' and not e['P'].get('XX_RoomA') and not e['P'].get('XX_RoomB'): self.hit('room', 'medium', 'door without a room on either side', e)
                if e['category'] == 'window' and not e['P'].get('XX_RoomA'): self.hit('room', 'low', 'window without its room', e)
        for (c, k), v in T.items():
            if len(v) > 1: self.hit('mark', 'medium', 'type mark %s stands for %d types: %s' % (k, len(v), '; '.join('%s | %s' % q for q in sorted(v))), fam=sorted(v)[0][0])
        for k, v in K.items():
            if len(v) > 1: self.hit('mark', 'medium', 'one type, %d type marks: %s' % (len(v), ', '.join(sorted(v))), fam=k[0], typ=k[1])
        N = collections.Counter(e.get('number') for e in self.m.E.values() if e['category'] == 'room'); rooms = {n for n in N}
        for e in self.m.E.values():
            if e['category'] == 'room' and N[e.get('number')] > 1: self.hit('mark', 'high', 'room number used twice: %s' % e.get('number'), e)
            if e['category'] in HOSTED and rooms:
                for k in ('XX_RoomA', 'XX_RoomB'):
                    if e['P'].get(k) and e['P'][k] not in rooms | {'outside'}: self.hit('room', 'medium', '%s = %s is no room number of the model' % (k, e['P'][k]), e)


    def program(self, D):
        S = [e['name'] for e in self.m.M['elements'].values() if e['category'] == 'schedule']; q = sum([['--cmd', 'schedule ' + json.dumps({'name': n})] for n in S], []) + ['--cmd', 'elements {"category": "component", "limit": 100000}', '--cmd', 'purge {"dry_run": true}']; r = subprocess.run([str(kit.CLI), 'run', str(self.m.path)] + q, capture_output=True); R = [json.loads(l) for l in r.stdout.decode('utf-8', 'replace').splitlines() if l[:1] == '{']; T = [x for x in R if 'columns' in x]; out = ['', 'schedules (rows; empty cells):']
        for n, x in zip(S, T): w = x.get('rows') or []; em = {c: sum(1 for y in w if y[i] in ('', None)) for i, c in enumerate(x['columns'])}; out.append('  %-30s %5d  %s' % (n, len(w), {c: v for c, v in em.items() if v} or '')); len(w) or self.hit('schedule', 'medium', 'schedule %s is empty' % n)
        from shapely.geometry import Point, Polygon
        f = kit.OUT / kit.house.ROOM_PACKAGE / 'rooms.json'; O = [(k, q['level'], Polygon(q['polygon']).buffer(.02)) for k, q in json.loads(f.read_text(encoding='utf-8')).items()] if f.exists() else []; O or out.append('  no rooms.json: the rooms cannot be compared')
        N = {e['guid']: e.get('number') for e in self.m.E.values() if e['category'] == 'room'}; c = collections.Counter(); bad = []
        for x in next((x['elements'] for x in R if 'elements' in x and 'returned' in x), []):
            e = self.m.E[str(x['id'])]
            if not (e['P'].get('XX_WorkSet') or '').startswith('22') : continue
            own = [n for n, s, p in O if s == e['lev'][0] and p.contains(Point(e['at'][0] / 1000, e['at'][1] / 1000))]; got = N.get(x.get('room')); k = 'right' if got in own else 'none though it stands in one' if own and not got else 'wrong' if own else 'not in a room'; c[k] += 1
            if k in ('wrong', 'none though it stands in one'): bad.append((e, got, own))
        out.append('room the program gives the furnishing: %s' % dict(c)); bad and self.hit('room', 'high', '%d of %d pieces of furnishing get a wrong room or none from the program, e.g. %s' % (len(bad), sum(c.values()), '; '.join('%s %s: %s instead of %s' % (e['id'], e['fam'], g, o[0]) for e, g, o in bad[:3])))
        u = next((x['removed'] for x in R if 'removed' in x), []); out.append('purge would take %d: %s' % (len(u), dict(collections.Counter(x['kind'] for x in u)))); return out


# ---------------------------------------------------------------- output
def table(a):
    L = ['%-27s %8s %6s %9s %10s %7s  %s' % ('category', 'families', 'types', 'instances', 'triangles', 'breaks', 'checks hit (high and medium)')]; order = list(dict.fromkeys(g for g, _, _ in GROUPS)); by = collections.defaultdict(collections.Counter)
    for r in a.rows:
        if r[1] in ('high', 'medium'): by[r[2]][r[0]] += 1
    for g in order + sorted(set(a.C) - set(order)):
        E = a.C.get(g, [])
        if E or by.get(g): L.append('%-27s %8s %6d %9d %10d %7d  %s' % (g, len({e['fam'] for e in E if e['fam']}) or 'native', len({(e['fam'], e['typ']) for e in E}), len(E), sum(len(e['T']) for e in E if e['T'] is not None), sum(by[g].values()), ', '.join('%s %d' % q for q in by[g].most_common(6))))
    return L


def report(a, D, head, ask=False):
    more = a.program(D) if ask else []
    D = Path(D); D.mkdir(parents=True, exist_ok=True); m = a.m; tri = sum(len(e['T']) for e in m.E.values() if e['T'] is not None); W = {'high': 0, 'medium': 1, 'low': 2, 'ok': 3}; a.rows.sort(key=lambda r: (W[r[1]], r[0], r[3], r[5])); L = [head, '%d elements, %d families (%d used), %d family types, %d triangles, %.1f MB' % (len(m.E), len(m.F), len(a.byfam), sum(len(f['types']) for f in m.F.values()), tri, m.size / 1e6), ''] + table(a)
    c = collections.Counter((r[0], r[1]) for r in a.rows); L += ['', '%-18s %6s %6s %6s %6s' % ('check', 'high', 'medium', 'low', 'ok')] + ['%-18s %6d %6d %6d %6d' % (k, *(c[k, w] for w in W)) for k in sorted({r[0] for r in a.rows})]
    n = collections.Counter(len(v) for v in a.byfam.values()); L += ['', 'openings: %s; families with one instance %d, see families.csv; insertion point beside the body %d (at the project origin %d); corner and filling bodies %d, of them inside a wall %d, %.0f m3 twice' % (dict(a.cut), n[1], a.far, a.zero, *a.inside)]
    with open(D / 'audit.csv', 'w', newline='', encoding='utf-8-sig') as f: csv.writer(f, delimiter=';').writerows([COLS] + a.rows)
    fj = {k: len(json.dumps(v)) for k, v in m.F.items()}
    with open(D / 'families.csv', 'w', newline='', encoding='utf-8-sig') as f:
        csv.writer(f, delimiter=';').writerows([['family', 'group', 'category', 'IFC class', 'types', 'instances', 'triangles in all', 'triangles largest piece', 'KB in the file', 'parameters']] + sorted(([k, groupof(m, a.byfam[k][0]) if k in a.byfam else '', q['category'], (q.get('ifc') or {}).get('class', ''), len(q['types']), len(a.byfam.get(k, [])), sum(len(e['T']) for e in a.byfam.get(k, []) if e['T'] is not None), max((len(e['T']) for e in a.byfam.get(k, []) if e['T'] is not None), default=0), fj[k] // 1024, ', '.join(p['name'] for p in q['parameters'])] for k, q in m.F.items()), key=lambda r: -r[6]))
    L += more; L += ['', 'high and medium:'] + ['  %-6s %-18s %-24s %-22s %-7s %s' % (r[1], r[0], r[3][:44], r[4][:28], r[5], r[8][:230]) for r in a.rows if r[1] in ('high', 'medium')]
    (D / 'audit.txt').write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L[:next(i for i, x in enumerate(L) if x == 'high and medium:')])); print('->', D / 'audit.csv', '|', ', '.join(a.t)); return a


def main(argv):
    out = None; ask = '--program' in argv; argv = [q for q in argv if q != '--program']
    if '--out' in argv: i = argv.index('--out'); out = argv[i + 1]; del argv[i:i + 2]
    base = Path('out/qs/bim-manager')
    if argv and argv[0] == 'packages':
        D = Path(out or base / 'packages'); S = []; every = []
        for p in PACK:
            f = Path('out') / p / (p + '.bimc')
            if not f.exists(): continue
            (D / p).mkdir(parents=True, exist_ok=True); a = Audit(Model(f, D / p, p), p); report(a, D / p, 'package %s, %s' % (p, time.strftime('%Y-%m-%d %H:%M', time.localtime(f.stat().st_mtime)))); print(); every += a.rows; S += [(p, k, s) for k, s, L in a.S if L[0]['category'] == 'component']; a.m.mesh.clear()
        S.sort(key=lambda q: q[2].area); L = []
        for i, (p, k, s) in enumerate(S):
            for q, l, t in S[i + 1:]:
                if t.area > s.area * 1.012: break
                if p != q and k[0] != l[0] and s.like(t): L.append('  %s %s | %s = %s %s | %s' % (p, *k, q, *l))
        print('same body in families of two packages:', len(L)); print('\n'.join(L)); (D / 'between.txt').write_text('\n'.join(L), encoding='utf-8')
        with open(D / 'audit.csv', 'w', newline='', encoding='utf-8-sig') as f: csv.writer(f, delimiter=';').writerows([COLS] + every)
        return
    f = Path(argv[0] if argv else 'out/%s.bimc' % kit.house.ID); D = Path(out or base / f.stem); D.mkdir(parents=True, exist_ok=True); report(Audit(Model(f, D)), D, 'model %s, %s' % (f, time.strftime('%Y-%m-%d %H:%M', time.localtime(f.stat().st_mtime))), ask)


if __name__ == '__main__': main(sys.argv[1:])
