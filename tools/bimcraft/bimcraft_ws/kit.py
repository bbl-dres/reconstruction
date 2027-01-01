"""Shared toolkit of a BIMCraft model. Metres in, millimetres out. The same file for every building: what belongs to one building stands in house.py."""
import collections, hashlib, json, math, os, re, subprocess, sys, time
from pathlib import Path

import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
OUT = HERE / 'out'
CLI = Path(os.environ.get('BIMCRAFT_CLI') or 'C:/Program Files/BIMCraft/bimcraft-cli.exe')      # tested with 1.0.0-pre.1
_shared = next(p for p in (q / 'tools/bimcraft' for q in HERE.parents) if (p / 'names.py').exists()); sys.path.append(str(_shared))
import house
import words
from names import Names
from house import BUILDINGS, LEVELS, MASONRY, MATERIALS, PLASTER, PRE, SETS, SOURCES
NAMES = Names(HERE.parent / 'names.csv')                                      # new names of families and types, if the building has such a list; the package scripts keep their old names
CATS = ['wall', 'floor', 'ceiling', 'roof', 'door', 'window', 'room', 'column', 'beam', 'component', 'stair', 'ramp', 'railing', 'toposolid']
PARAMS = [('XX_RegistryId', 'text'), ('XX_WorkSet', 'text'), ('XX_Building', 'text'), ('XX_Part', 'text'), ('XX_Source', 'text'), ('XX_Method', 'text'), ('XX_Confidence', 'text'),
          ('XX_Tol', 'number'), ('XX_TolHeight', 'number'), ('XX_Assumed', 'text'), ('XX_EvidenceDate', 'text'), ('XX_LOD', 'integer'), ('XX_Basis', 'text'), ('XX_Public', 'yesno'), ('XX_OldId', 'text'), ('XX_Decisions', 'text'), ('XX_ElementCode', 'text')]
TYPED = [('XX_TypeMark', 'text'), ('XX_RoomA', 'text'), ('XX_RoomB', 'text')]           # doors and windows only: mark of the type, rooms on both sides
LISTED = {'Survey data': 'lidar', 'Drawn dimensions': 'measured-vector', 'Scaled from drawings': 'scaled-drawing', 'Scaled from photographs': 'photo-scaled', 'Seen on photographs, size estimated': 'photo-presence', 'Transferred from a similar part': 'transferred',
          'Described in a text or by the owner': 'owner-instruction', 'Inferred': 'inferred', 'Placeholder': 'placeholder'}      # word of the list Method (information requirements) -> word of the kit; prov() takes both. "measured" alone: the source tells the export whether survey, drawing or photograph
METHODS = {'lidar': 'high', 'measured-vector': 'high', 'measured': 'high', 'scaled-drawing': 'medium', 'photo-scaled': 'medium', 'photo-presence': 'low', 'owner-instruction': 'low', 'transferred': 'medium', 'inferred': 'low', 'placeholder': 'low', **house.MORE_METHODS}      # word -> best confidence it allows
ASSUMED = ('existence', 'position', 'size', 'shape', 'material', 'date')      # what can be assumed about an element (value list "Assumed aspect")


def mm(v):
    x = round(float(v) * 1000, 3); return int(x) if x == int(x) else x


def own(name): return name if name.startswith('XX_') else 'XX_' + name            # name of a family with the letters of the building; write it without them


def cmd(c, p, name=None):
    q = '%s %s' % (c, json.dumps(p, ensure_ascii=False)); return '@%s = %s' % (name, q) if name else q


def pts(q): return [[mm(a), mm(b)] for a, b in q]


def room_for(gb, wait=240):
    """Waits until this computer has gb of free memory (several agents share it); goes on after `wait` seconds with a note."""
    import ctypes
    class S(ctypes.Structure): _fields_ = [('n', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ('total', 'free', 'tpage', 'fpage', 'tvirt', 'fvirt', 'ext')]
    t = time.time(); said = False
    while time.time() - t < wait:
        s = S(); s.n = ctypes.sizeof(S); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        if min(s.free, s.fpage) > gb * 2 ** 30: return
        if not said: print('waiting for memory: %.1f GB free' % (min(s.free, s.fpage) / 2 ** 30), flush=True); said = True
        time.sleep(1.5)
    print('memory still short, going on')



def run(args, cwd=OUT):
    room_for(1.5)
    t = time.perf_counter(); p = subprocess.run([str(CLI)] + [str(a) for a in args], cwd=str(cwd), capture_output=True); o, e = p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace'); r = []
    for x in o.splitlines():
        if x[:1] in '{[':
            try: r.append(json.loads(x))
            except ValueError: pass
    return {'code': p.returncode, 'replies': r, 'text': o + e, 'seconds': time.perf_counter() - t}


def prov(rid, part, ws, method, conf, tol, basis, src, lod=300, assumed=None, date=None, public=True, building=next(iter(BUILDINGS.values())), old=None, decisions='', code=None):
    """Provenance of an element. rid without the prefix of house.PRE, unique in the model: <part>-<storey code>-<kind>-<nnn>, for example mai-00-door-007.
    tol: metres in plan and height, or (plan, height). src: numbers of house.SOURCES, then words. date: what the best source shows, else that of the first number in src.
    assumed: what the evidence does not show, words of ASSUMED with commas; may be left out only where the method proves the element ("none") and for a placeholder ("shape").
    old: id(s) of the element(s) of an earlier model it replaces. public=False for every private or staff room: such an element gets a neutral name and text.
    code: element code of the sheet Codes, where the element word of the family leaves it open (a door in a passage, a railing outside)."""
    assert code is None or code in words.CODES, '%s: %s is not in the sheet Codes' % (rid, code)
    method = LISTED.get(method, method); order = ('low', 'medium', 'high'); assert method in METHODS, '%s: method "%s" is unknown. Words of the list: %s. Words of the kit: %s' % (rid, method, ' | '.join(LISTED), ', '.join(METHODS)); assert conf in order, conf; assert order.index(conf) <= order.index(METHODS[method]), '%s: %s allows %s at most' % (rid, method, METHODS[method])
    if assumed is None: assumed = 'none' if method in ('lidar', 'measured-vector', 'measured', 'scaled-drawing', 'photo-scaled') else 'shape' if method == 'placeholder' else ''
    parts = [w.strip() for w in assumed.split(',')]; assert parts == ['none'] or all(w in ASSUMED for w in parts), '%s: say what is assumed (%s)' % (rid, ', '.join(ASSUMED)); assert method != 'placeholder' or 'shape' in parts, rid + ': the shape of a placeholder is assumed'
    first = next((s for s in re.findall(r'\b[A-Z]{2,4}-S\d{3}\b', src) if s in SOURCES), None); assert first, '%s: the source names no number of house.SOURCES' % rid; plan, height = tol if isinstance(tol, (tuple, list)) else (tol, tol)
    assert ws in SETS, ws; assert building in BUILDINGS.values(), building
    return {'XX_RegistryId': PRE + rid.removeprefix(PRE), 'XX_WorkSet': SETS[ws], 'XX_Building': building, 'XX_Part': part, 'XX_Source': src[:250], 'XX_Method': method, 'XX_Confidence': conf,
            'XX_Tol': plan, 'XX_TolHeight': height, 'XX_Assumed': ', '.join(parts), 'XX_EvidenceDate': date or SOURCES[first][1], 'XX_LOD': lod, 'XX_Basis': basis[:250], 'XX_Public': public, 'XX_OldId': ' '.join(str(getattr(q, 'id', q)) for q in (old if isinstance(old, (list, tuple)) else [old] if old else []))[:250], 'XX_Decisions': decisions[:120], **({'XX_ElementCode': code} if code else {})}


# ---------------------------------------------------------------- plane geometry
def polys(g, a=2e-4): return [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' and p.area > a]


def _simple(p):
    q = [c for r in [p.exterior, *p.interiors] for c in list(r.coords)[:-1]]; return len(q) == len(set(q))


LOST = []


def sound(p, clear=0.002):
    """Polygon on a millimetre grid with nothing closer than 2 mm: BIMCraft refuses lines of 1 mm and loops that touch themselves."""
    todo, out = [p], []
    while todo:
        q = todo.pop()
        for tol in (0.0, 0.002, 0.003, 0.004) if q.area > 4e-3 else (0.0, 0.002, 0.003, 0.004, 0.006, 0.008, 0.012, 0.02):
            g = q if not tol else q.buffer(-tol / 2, join_style=2).buffer(tol / 2, join_style=2).simplify(tol); g = shapely.set_precision(shapely.make_valid(g), 0.001); T = polys(g, 1e-4)
            if all(x.is_valid and x.minimum_clearance >= clear and _simple(x) for x in T): out += T; break
        else:
            if q.area > 4e-3:
                a, b, c, d = q.bounds; m, n = (a + c) / 2, (b + d) / 2; todo += [h for k in (box(a, b, m, n), box(m, b, c, n), box(a, n, m, d), box(m, n, c, d)) for h in polys(q.intersection(k))]
            else: LOST.append(round(q.area, 5))
    return out


def lines_of(ring): return [{'start': [mm(a[0]), mm(a[1])], 'end': [mm(b[0]), mm(b[1])]} for a, b in zip(ring, ring[1:] + ring[:1])]
def sketch(p): return [l for r in [p.exterior, *p.interiors] for l in lines_of([(round(x, 4), round(y, 4)) for x, y in list(r.coords)[:-1]])]


def ext(g, a, b, mat, plane='xz', tol=0.002):
    """Extrusion of a figure from a to b (metres) as family forms. plane 'xz': figure (x, z), depth along y; 'yz': figure (y, z), depth along x; 'xy': figure (x, y), height z."""
    out = []
    for p in [q for r in polys(g) for q in sound(r.simplify(tol))]:
        k = sketch(p)
        if len(k) > 900:
            x0, y0, x1, y1 = p.bounds; m, n = (x0 + x1) / 2, (y0 + y1) / 2
            for h in ((box(x0, y0, m, y1), box(m, y0, x1, y1)) if x1 - x0 > y1 - y0 else (box(x0, y0, x1, n), box(x0, n, x1, y1))): out += ext(p.intersection(h), a, b, mat, plane, tol)
        elif k: out.append({'plane': plane, 'sketch': k, 'from': mm(a), 'to': mm(b), 'material': mat})
    return out


def plate(g, z0, z1, mat, tol=0.002): return ext(g, z0, z1, mat, 'xy', tol)
def fill(gs, w=0.05): return unary_union(gs).buffer(w, join_style=2).buffer(-w, join_style=2)


# ---------------------------------------------------------------- meshes: lists of triangles in metres, closed, turning counter-clockwise seen from outside
def tri(q):
    """Flat ring (3D points) -> triangles that turn as it does. Seen along the axis nearest to its normal (Newell)."""
    e = [abs(sum((a[(k + 1) % 3] - b[(k + 1) % 3]) * (a[(k + 2) % 3] + b[(k + 2) % 3]) for a, b in zip(q, q[1:] + q[:1]))) for k in range(3)]; k = e.index(max(e)); u, v = [i for i in range(3) if i != k]; w = Polygon([(p[u], p[v]) for p in q]); hull = w.convex_hull.area if w.area else 0
    if w.area < 1e-9 or w.area > 0.9995 * hull or not w.is_valid: return [[q[0], q[i], q[i + 1]] for i in range(1, len(q) - 1)]
    at, out = {(p[u], p[v]): p for p in q}, []
    for t in shapely.constrained_delaunay_triangles(w).geoms:
        c = [at[a] for a in list(t.exterior.coords)[:3]]; out.append(c if t.exterior.is_ccw == w.exterior.is_ccw else c[::-1])
    return out


def loft(rings, caps=True):
    """Closed body through rings of equal length; the rings run counter-clockwise seen from the end they run to."""
    T, n = [], len(rings[0])
    for a, c in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            for t in ([a[i], a[j], c[j]], [a[i], c[j], c[i]]):
                if t[0] != t[1] and t[1] != t[2] and t[0] != t[2]: T.append(t)
    return T + ([t[::-1] for t in tri(rings[0])] + tri(rings[-1]) if caps else [])


def drum(prof, n, k=0.0):
    """Body of revolution, prof = [(r, z)] from below; k turns it by a part of a side."""
    return loft([[(r * math.cos(2 * math.pi * (i + k) / n), r * math.sin(2 * math.pi * (i + k) / n), z) for i in range(n)] for r, z in prof])


def prism(p, z0, z1):
    """Upright mesh prism of a plan polygon."""
    T = []
    for q in [shapely.geometry.polygon.orient(r) for r in polys(p)]:
        for t in shapely.constrained_delaunay_triangles(q).geoms:
            c = list(t.exterior.coords)[:3]; c = c if t.exterior.is_ccw else c[::-1]; T += [[(x, y, z1) for x, y in c], [(x, y, z0) for x, y in c[::-1]]]
        for r in [q.exterior, *q.interiors]:
            c = list(r.coords)
            for a, b in zip(c, c[1:]): T += [[(*a, z0), (*b, z0), (*b, z1)], [(*a, z0), (*b, z1), (*a, z1)]]
    return T


def moved(T, x=0.0, y=0.0, z=0.0, a=0.0):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a)); return [[(x + p[0] * c - p[1] * s, y + p[0] * s + p[1] * c, z + p[2]) for p in t] for t in T]


def solid(T, mat):
    q = [[[round(v * 1000, 1) for v in p] for p in t] for t in T]; return {'mesh': [t for t in q if t[0] != t[1] and t[1] != t[2] and t[0] != t[2]], 'material': mat}


# ---------------------------------------------------------------- script
class Script:
    def __init__(self, tag=''):
        self.lines, self.n, self.tag, self.families, self.types, self.ids = [], 0, tag, {}, {}, collections.Counter()

    def add(self, line): self.lines.append(line)

    def ref(self, p='e'):
        self.n += 1; return '%s%s%d' % (self.tag, p, self.n)

    def rid(self, p):
        r = p['XX_RegistryId']; self.ids[r] += 1; assert self.ids[r] == 1, 'registry id twice: ' + r; return p

    def material(self, name, color=None, transparency=0, **more): self.add(cmd('material', {'name': name, **({'color': color, 'transparency': transparency} if color else {}), **more})); return name

    def type(self, category, name, layers):
        """Layered type of a wall, floor, ceiling or roof: layers = [(material, thickness m, 'structure'|'finish')] from the outside / top."""
        if (category, name) not in self.types:
            self.types[category, name] = 1; self.add(cmd('type', {'category': category, 'name': name, 'layers': [{'function': f, 'material': m, 'thickness': mm(t)} for m, t, f in layers]}))
        return name

    def wall(self, points, t, z0, z1, level, p, material=next(iter(MATERIALS)), location='centre', closed=False, inside=PLASTER[0], join=True, type_=None, bounding=True, word=None, **more):
        """Native wall along points (location line), t thick, from z0 to z1 absolute. Its exterior lies left of its run. Returns the reference; the walls are '@ref.ids.0' ..."""
        word = word or {'2': 'Interior wall', '4': 'Garden wall'}.get(p['XX_WorkSet'][0], 'Exterior wall'); name = 'XX %s, %d thick, %s' % (word, round(t * 1000), material[3:].lower())      # element word of the sheet Codes, thickness, material
        if not type_ and material in MASONRY and t >= .2:                         # layered: facing outside, masonry, `inside` (plaster) on the room side
            type_ = self.type('wall', name + ('' if inside == PLASTER[0] else ', %s inside' % inside[3:].lower()), [(material, .03, 'finish'), ('XX Masonry', round(t - .05, 3), 'structure'), (inside, .02, 'finish')])
        if not type_ and material in (*PLASTER, 'XX Masonry') and t >= .08:
            type_ = self.type('wall', name + ', plastered', [(material, .015, 'finish'), ('XX Masonry', round(t - .03, 3), 'structure'), (material, .015, 'finish')])
        ty = type_ or self.type('wall', name + (', solid' if material in MASONRY or material in PLASTER else ''), [(material, t, 'structure')]); r = self.ref('w')
        q = {'type': ty, 'level': 'XX_' + level, 'base_offset': mm(z0 - LEVELS[level]), 'height': mm(z1 - z0), 'location': location, 'points': pts(points), **more}
        if closed: q['closed'] = True
        if not bounding: q['room_bounding'] = False
        self.add(cmd('wall', q, r)); self.add(cmd('modify', {'ids': '@%s.ids' % r, 'params': self.rid(p), **({} if join else {'join': False})})); return r

    def floor(self, polygon, top, level, p, type_, category='floor'):
        """Native floor (its top at z = top) or, category 'ceiling', a ceiling (its underside at z = top)."""
        r = self.ref('f'); q = {'type': type_, 'level': 'XX_' + level, 'offset': mm(top - LEVELS[level]), 'boundary': pts(list(polygon.exterior.coords)[:-1])}
        if polygon.interiors: q['openings'] = [pts(list(i.coords)[:-1]) for i in polygon.interiors]
        self.add(cmd(category, q, r)); self.add(cmd('modify', {'id': '@' + r, 'params': self.rid(p)})); return r

    def family(self, name, forms, category='generic', types=None, **more):
        """Family once per name. Forms in family axes; for equal things use ONE family and place it often. The same design in several sizes, finishes or colours is ONE family with `parameters` and types
        {type: {parameter: value}} (lengths in mm; formulas in extrusions, not in meshes): add_type() adds one at any time, the family line at the head of the script gets them all.
        name: <element word of the sheet Codes>, <kind>, <what is special>, for example "Door, panelled, two leaves"; no size, number or place, the kit puts the letters of the building in front.
        Names of types begin with the size in mm: "1000 x 2100, oak"; without a difference "One size".
        category: generic, furniture, casework, lighting, door, window (the category decides the IFC class)."""
        name = own(name); why = words.wrong_family((NAMES.one(name, '') or (name,))[0]); assert not why, 'family %s %s (tools/bimcraft/words.py)' % (name, why)
        if name not in self.families:
            assert forms, 'no forms: ' + name; q = {'name': name, 'category': category, 'types': dict(types or ({} if more.get('parameters') and types is not None else {words.ONE: {}})), 'forms': forms, **more}
            self.families[name] = (len(self.lines), q); self.add(cmd('family', q))
        elif types: [self.add_type(name, k, v) for k, v in types.items()]
        return name

    def add_type(self, family, type_, params):
        """Type of a family already defined; the same name must mean the same values."""
        family = own(family); n, q = self.families[family]; why = words.wrong_type((NAMES.one(family, type_) or (0, type_))[1]); assert not why, 'type %s of %s %s' % (type_, family, why); old = q['types'].get(type_); assert old is None or old == params, 'type %s of %s with two sets of values: %s %s' % (type_, family, old, params)
        if old is None: q['types'][type_] = params; self.lines[n] = cmd('family', q)
        return type_

    def place(self, family, at, level, z, p, angle=0, mirrored=False, type_=words.ONE, params=None):
        """Family instance at (x, y), its zero at z absolute, turned angle degrees counter-clockwise. params: instance parameters."""
        r = self.ref('k'); self.add(cmd('component', {'family': own(family), 'type': type_, 'at': [mm(at[0]), mm(at[1])], 'level': 'XX_' + level, 'offset': mm(z - LEVELS[level]), 'angle': angle, **({'mirrored': True} if mirrored else {})}, r))
        self.add(cmd('modify', {'id': '@' + r, 'params': {**self.rid(p), **(params or {})}})); return r

    def put(self, name, forms, level, p, at=(0, 0), z=0.0, angle=0, category='generic'):
        """One-off: family and its only instance."""
        self.family(name, forms, category); return self.place(name, at, level, z, p, angle)

    def opening(self, wall, offset, family, sill, p, category='window', mark=None, flip=False, type_=words.ONE, params=None, hand=False, type_mark=None, rooms=()):
        """Hosted opening in wall ('@w1.ids.0'), offset m from the wall's start to its middle; sill m above the wall's base (window only). hand: hung on the other side. mark: end of the registry id."""
        r = self.ref('o'); q = {'wall': wall, 'offset': mm(offset), 'family': own(family), 'type': type_, 'mark': mark or p['XX_RegistryId'].removeprefix(PRE)}
        if category == 'window': q['sill'] = mm(sill)
        if flip: q['flip_facing'] = True
        if hand: q['flip_hand'] = True
        more = {**({'XX_TypeMark': type_mark} if type_mark else {}), **{k: v for k, v in zip(('XX_RoomA', 'XX_RoomB'), rooms) if v}}
        self.add(cmd(category, q, r)); self.add(cmd('modify', {'id': '@' + r, 'params': {**self.rid(p), **more, **(params or {})}})); return r


def insert(path, **more):
    """Line that inserts a .bimc into another project without its levels, project data, views and schedules (else every insert adds a set of levels)."""
    d = json.loads(Path(path).read_text(encoding='utf-8')); ids = [int(k) for k, e in d['elements'].items() if e['category'] not in ('level', 'project', 'view3d', 'schedule')]
    return cmd('insert', {'path': Path(path).as_posix(), 'ids': ids, 'same_parameters': [q for q, _ in PARAMS + TYPED], **more})


def opening_family(s, name, void, parts, category='window', sill=0.0, operation=None):
    """Door or window family, figures (x from the axis, z from the sill). parts = [(figure, from, to, material)]: depths in m behind the exterior wall face (+ inwards)."""
    x0, z0, x1, z1 = void.bounds; W = lambda d: 'Wall Thickness / 2 - %s' % mm(d); F = [{'plane': 'xz', 'sketch': k, 'from': '-Wall Thickness / 2 - 50', 'to': 'Wall Thickness / 2 + 50', 'void': True} for k in [sum((sketch(q) for q in sound(void)), [])]]
    for g, a, b, m in parts:
        for q in polys(g):
            for h in sound(q): F.append({'plane': 'xz', 'sketch': sketch(h), 'from': W(max(a, b)), 'to': W(min(a, b)), 'material': m})
    return s.family(name, F, category, operation=operation or ('swing' if category == 'door' else 'fixed'), parameters=[{'name': 'Width', 'kind': 'length', 'value': mm(x1 - x0)}, {'name': 'Height', 'kind': 'length', 'value': mm(z1 - z0)}])


# ---------------------------------------------------------------- build
def base():
    """out/base.bimc: empty project with levels, parameters and materials; every package starts from it."""
    assert len({c for c, _ in MATERIALS.values()}) == len(MATERIALS), 'two materials with one colour'; OUT.mkdir(exist_ok=True); L = [cmd('new', {'name': house.NAME, 'language': 'en', 'discard_current': True})]
    L += [cmd('level', {'elevation': mm(z), 'name': 'XX_' + k}) for k, z in LEVELS.items()]
    L += [cmd('parameter', {'name': n, 'kind': k, 'categories': CATS, 'sets': {c: 'XX_Provenance' for c in CATS}}) for n, k in PARAMS] + [cmd('parameter', {'name': n, 'kind': k, 'categories': ['door', 'window'], 'sets': {c: 'XX_Provenance' for c in ('door', 'window')}}) for n, k in TYPED] + [cmd('material', {'name': n, 'color': c, 'transparency': t}) for n, (c, t) in MATERIALS.items()]
    (OUT / 'base.txt').write_text('\n'.join(L) + '\n', encoding='utf-8'); r = run(['run', '--script', 'base.txt', '--save', 'base.bimc'])
    if r['code']: sys.exit(r['text'][-1500:])
    names = [x['name'] for x in elements('base.bimc', ['level'])['level']]; print('levels', names); alt = [n for n in names if not n.startswith('XX_')]
    if alt:
        L += [cmd('delete', {'ids': [x['id'] for x in elements('base.bimc', ['level'])['level'] if x['name'] in alt]})]; (OUT / 'base.txt').write_text('\n'.join(L) + '\n', encoding='utf-8'); r = run(['run', '--script', 'base.txt', '--save', 'base.bimc']); print('starter levels removed, exit code', r['code'], r['text'][-300:] if r['code'] else '')


def elements(model, cats=CATS, cwd=OUT):
    r = run(['run', model] + sum([['--cmd', 'elements %s' % json.dumps({'category': c, 'limit': 100000})] for c in cats], []), cwd)
    if r['code']: sys.exit('query of %s: %s' % (model, r['text'][-800:]))
    return {c: x['elements'] for c, x in zip(cats, r['replies'][-len(cats):])}


def make(name, build):
    """Build a package on its own (one family may have at most about 700 KB of script): build(s) fills the Script -> out/<name>/<name>.bimc and .glb. Unchanged scripts are not run again."""
    D = OUT / name; D.mkdir(parents=True, exist_ok=True); LOST.clear(); s = Script(name[:3] + '_'); build(s); text = '\n'.join(NAMES.apply(s.lines, 'XX', check=True)) + '\n'
    pic = b''.join(open(m, 'rb').read() for m in sorted(set(re.findall(r'"path": "([^"]+)"', text))) if os.path.exists(m)); h = hashlib.md5(text.encode() + pic + (OUT / 'base.bimc').read_bytes()).hexdigest(); m = D / 'md5'
    if LOST: print('  slivers lost', LOST[:6])
    if m.exists() and m.read_text() == h and (D / (name + '.bimc')).exists(): print(name, 'unchanged'); return D / (name + '.bimc')
    (D / (name + '.txt')).write_text(text, encoding='utf-8'); r = run(['run', str(OUT / 'base.bimc'), '--script', name + '.txt', '--save', name + '.bimc', '--save', name + '.glb'], D)
    if r['code']: sys.exit('%s FAILED: %s' % (name, r['text'][-1800:]))
    w = [x['warning'] for x in r['replies'] if isinstance(x, dict) and x.get('warning')]; m.write_text(h); print(name, 'built: %d lines, %d ids, %.0f s, %d warnings' % (len(s.lines), len(s.ids), r['seconds'], len(w)), w[:5]); return D / (name + '.bimc')


if __name__ == '__main__': base()
