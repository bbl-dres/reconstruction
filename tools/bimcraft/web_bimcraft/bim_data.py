"""What information requirements 0.4 ask for beside the geometry: evidence, inside or outside, openings, room outlines, unknown values, removed ids.
What belongs to one building stands in its web_config.json. Lists, codes and limits come from tools/requirements (nothing is repeated here)."""
import collections
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Point, Polygon

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'tools/requirements/requirements_data.py').exists())
sys.path += [str(ROOT / 'tools' / d) for d in ('requirements', 'model-checks', 'model-pipeline')]
from requirements_check import ENVIRONMENT  # noqa: E402
from requirements_data import implied, load, path, several  # noqa: E402

REQ = load(); ORDER = ('low', 'medium', 'high')
LIMIT = {k: float(x) for k, v in REQ.values['Confidence'].items() if (x := implied(v['implies']).get('tolerance'))}
OPEN_TO_VIEW = {'Furnishing', 'Heritage'}                                   # groups of the sheet Elements that count as contents of a room


# ---------------------------------------------------------------- evidence
def numbers(text, patterns, aliases):
    """Numbers of the source list for the source text of a native element, in the order of the text: written there, behind the record id (manifest), or by the words of "sources" in web_config.json."""
    t = text or ''; at = {}
    for m in re.finditer(r'\b[A-Z]{2,4}-S\d{3}\b', t): at.setdefault(m[0], m.start())
    for m in re.finditer(r'ref-[0-9a-f]{16}', t):
        for n in aliases.get(m[0], ()): at.setdefault(n, m.start())
    for pattern, n in patterns:
        if n not in at and (m := re.search(pattern, t, re.I)): at[n] = m.start()
    return ', '.join(sorted(at, key=lambda n: (at[n], n)))


def aliases(manifest, workspace):
    """(record id -> numbers of the source list, number -> date that the source shows), from the manifest of the references and from SOURCES in house.py where a workspace has one."""
    A = json.loads(Path(manifest).read_text(encoding='utf-8'))['assets'] if Path(manifest).exists() else []; ids = {a['id']: [x for x in a.get('aliases') or () if re.fullmatch(r'[A-Z]{2,4}-S\d{3}', x)] for a in A}; dates = {}
    if (Path(workspace) / 'house.py').exists():
        from house import SOURCES
        for n, (ref, date) in SOURCES.items():
            if date: dates[n] = date
            if n not in ids.setdefault(ref, []): ids[ref].append(n)
    return ids, dates


SURVEY, DRAWING, PHOTO = r'LiDAR|laser scan|\bL23\b|swiss(?:SURFACE|ALTI|BUILD|IMAGE)|cadastral|\bAV\b|field survey|tree survey|inventory of the', r'plans?\b|P05|1:\d\d|drawing|section|jury', r'photo|tour|T19'


def method(native, source, table):
    """Value of the list Method. "measured" alone does not say what was measured: the source does."""
    if native == 'measured': return 'Survey data' if re.search(SURVEY, source or '', re.I) else 'Drawn dimensions' if re.search(DRAWING, source or '', re.I) else 'Scaled from photographs' if re.search(PHOTO, source or '', re.I) else 'Inferred'
    return table.get(native, 'Placeholder')


WORDS = {'survey data': 'lidar', 'drawn dimensions': 'measured-vector', 'scaled from drawings': 'scaled-drawing', 'scaled from photographs': 'photo-scaled', 'seen on photographs, size estimated': 'photo-presence', 'transferred from a similar part': 'transferred',
         'described in a text or by the owner': 'owner-instruction', 'inferred': 'inferred', 'placeholder': 'placeholder'}      # word of the list Method -> word of the kit: a native model may use either
BUILT = {'wall', 'floor', 'ceiling', 'roof', 'door', 'window', 'room', 'column', 'structural_column', 'beam', 'component', 'stair', 'ramp', 'railing', 'toposolid'}
NEEDED = ('RegistryId', 'WorkSet', 'Building', 'Part', 'Method')            # without these an element cannot be exported


def settle(items, table, prefix='XX_'):
    """Brings the method of every native element to the word of the kit. Returns what stops the export, as lines of text: elements without a field that is needed, words for the method that no list knows."""
    gone, odd = collections.defaultdict(list), collections.defaultdict(list)
    for e in items:
        if e['category'] not in BUILT: continue
        p = e['p']; name = p.get('RegistryId') or '%s %s%s' % (e['category'], e.get('id') or e['guid'], ' "%s"' % (p.get('Part') or e.get('name')) if p.get('Part') or e.get('name') else '')
        for k in NEEDED:
            if not str(p.get(k) or '').strip(): gone[k].append(name)
        if (said := str(p.get('Method') or '').strip()):
            word = said if said in table or said == 'measured' else WORDS.get(said.lower())
            if word is None: odd[said].append(name)
            else: p['Method'] = word
    few = lambda L: ', '.join(L[:12]) + (' and %d more' % (len(L) - 12) if len(L) > 12 else '')
    return ['%d elements without %s%s: %s' % (len(gone[k]), prefix, k, few(gone[k])) for k in NEEDED if gone[k]] + ['method "%s" is not known, %d elements: %s' % (k, len(v), few(v)) for k, v in sorted(odd.items())] + (['  words of the list Method: %s\n  words of the kit: %s\n  a word of this building only: "methods" in web_config.json' % (' | '.join(REQ.values['Method']), ', '.join(sorted({*table, 'measured'})))] if odd else [])


def level(said, code):
    """Level of detail of an element: what the native model says, else the level of the sheet Elements for its code; 100 for a part without a code."""
    e = REQ.elements.get((code or '').split('.')[0]) or {}; m = re.match(r'\d{3}', str(e.get('level') or '')); return str(said) if said else m[0] if m else '100'


def basis(m): return implied(REQ.values['Method'][m]['implies'])['basis']


def confidence(said, m, tolerance):
    """Not above what the method, the tolerance or the native model allow."""
    top = min(ORDER.index(said) if said in ORDER else 0, ORDER.index(implied(REQ.values['Method'][m]['implies'])['max']))
    while top and (not isinstance(tolerance, (int, float)) or tolerance > LIMIT[ORDER[top]]): top -= 1
    return ORDER[top]


ASSUMED = {'Survey data': 'material', 'Drawn dimensions': 'material', 'Scaled from drawings': 'material', 'Scaled from photographs': 'material', 'Seen on photographs, size estimated': 'size, material', 'Transferred from a similar part': 'size, shape, material',
           'Described in a text or by the owner': 'size, shape, material', 'Inferred': 'position, size, shape, material', 'Placeholder': 'position, size, shape, material'}


def assumed(m, conf, state, date, shown):
    """What is not proven, by the method: no source of these houses proves a material, it is only known by its look. Evidence that is far from the state shown leaves open whether the part is still there."""
    a = several(ASSUMED[m]); y = [int(k) for k in re.findall(r'\d{4}', date)]
    if m == 'Placeholder' and conf == 'low' or re.search('not confirmed|no picture after|not in the plan', state or '') or y and max(y) < int(shown[:4]) - 10: a.insert(0, 'existence')
    elif re.search('before', state or ''): a.append('date')
    return ', '.join(a)


def evidence_date(t, found, dates):
    """Period for which the sources show the element (attribute A103), years only. The native model mostly states the state shown; only where it names a photograph or drawing the text counts. Else: year of the first source, to the year of the latest one ("sourceDates" in web_config.json)."""
    if not re.search('photograph|drawn', t or ''):
        Y = [[int(k) for k in re.findall(r'\d{4}', dates[n])] for n in several(found) if dates.get(n)]
        if not Y: return 'unknown'
        a, b = Y[0][0], max(max(k) for k in Y); return str(a) if a == b else '%d–%d' % (a, b)
    t = t or ''; y = sorted({int(k) for k in re.findall(r'(?:19|20)\d\d', t)} | {int(k) + 9 for k in re.findall(r'((?:19|20)\d0)s', t)})
    if not y: return 'unknown'
    if len(y) == 1: return ('before %d' if re.search(r'before \d', t) else 'ca. %d' if re.search(r'\bc\. ', t) else '%d') % y[0]
    if re.search(r'^(?:form )?photographed before', t): return 'before %d' % y[0]
    if re.search(r'not confirmed for|no picture after|not in the plan', t): y = [k for k in y if k != y[-1]] or y      # the last year only says what is missing
    return '%d–%d' % (y[0], y[-1]) if len(y) > 1 else str(y[0])


# ---------------------------------------------------------------- inside, outside, boundary
def environment(code, env, inside, name, rooms, said):
    """Attribute A42. The element code decides; three things it cannot know: shutters that fold into the niche of a window, parts of an open loggia, and what the building says itself: roofs or openings with open air on both sides ("environment" in web_config.json: pattern -> word)."""
    if said: return said
    if code == 'E12.1' and inside: return 'interior'
    if code == 'E01.1': return 'boundary'
    if (w := ENVIRONMENT.get(code) or ENVIRONMENT.get((code or '').split('.')[0])): return w
    if rooms and all(r.get('open') for r in rooms) and not REQ.covers(['E03'], code): return 'exterior'
    if REQ.covers(['E05.2', 'E18', 'E23'], code) or re.search('niche floor', name, re.I): return 'interior'
    if REQ.covers(['E14'], code) and len(rooms) > 1 and re.search('^opening', name, re.I): return 'interior'
    return env


def contents(code):
    """Does this element code belong to the contents of a room? They are left out where a room is not public."""
    e = REQ.elements.get((code or '').split('.')[0]); return bool(e) and e['group'] in OPEN_TO_VIEW


# ---------------------------------------------------------------- openings
def on_wall(wall, offset):
    """Point of the line of a native wall at this offset (mm), in metres, and the direction of the wall there. In an arc wall the offset counts along the arc; "arc" = its angle in degrees, positive = the line turns to the left."""
    a, b = np.array(wall['start'], float) / 1000, np.array(wall['end'], float) / 1000; l = np.linalg.norm(b - a); u = (b - a) / l; t = math.radians(wall.get('arc') or 0); d = offset / 1000
    if abs(t) < 1e-6: return a + u * d, u
    s, r = math.copysign(1, t), l / 2 / math.sin(abs(t) / 2); m = (a + b) / 2 + s * r * math.cos(t / 2) * np.array([-u[1], u[0]]); w = s * d / r; x, y = a - m; f = np.array([math.cos(w) * x - math.sin(w) * y, math.sin(w) * x + math.cos(w) * y]); return m + f, s * np.array([-f[1], f[0]]) / r


def wall_points(wall):
    """Points along the line of a native wall, each with the direction there: both ends, in an arc wall one more every 5 degrees."""
    l = math.dist(wall['start'], wall['end']); t = math.radians(wall.get('arc') or 0); n = math.ceil(abs(math.degrees(t)) / 5) or 1; l = l / 2 / math.sin(abs(t) / 2) * abs(t) if abs(t) > 1e-6 else l; return [on_wall(wall, l * k / n) for k in range(n + 1)]


def within(c, u, width, n, sides, bounds):
    """Distances of the two sides of an opening in a curved wall from its line, moved inwards where a corner lies outside the body of the wall: the opening is flat and wide, the wall bends and is drawn in straight pieces (a few mm)."""
    lo, hi = np.array([bounds[0][0], -bounds[1][2]]), np.array([bounds[1][0], -bounds[0][2]]); mid = sum(sides) / 2; out = []
    for j in sides: p = np.array([c - u * width / 2 + n * j, c + u * width / 2 + n * j]); over = max(float(np.maximum(lo - p, p - hi).max()), 0.); out.append(j + math.copysign(over if over < .02 else 0., mid - j))
    return out


def opening(oid, host, frame, box, source, filling=None, figure=None):
    """One entry of the block "openings", or a reason why there is none. frame = (centre, direction of the wall, width, height, foot), box = corners of the wall (x, y, z up). The outline is the figure of the family (x along the wall, y up from the foot), else a rectangle, cut to the wall."""
    c, u, w, h, z = frame; s = (box[:, :2] - c) @ u; x0, x1, z0, z1 = max(-w / 2, s.min()), min(w / 2, s.max()), max(z, box[:, 2].min()), min(z + h, box[:, 2].max())
    v = np.array([u[1], -u[0]]); t = box[:, :2] @ v; depth = t.max() - t.min()
    if x1 - x0 < .05 or z1 - z0 < .05: return 'opening lies outside its wall'
    n = np.array([u[1], 0, u[0]]); c = c + v * (t.min() - c @ v); o = np.array([c[0], z0, -c[1]]); m = [u[0], 0, -u[1], 0, 0, 1, 0, 0, *n, 0, *o, 1]
    ring = ((x0, 0), (x1, 0), (x1, z1 - z0), (x0, z1 - z0))
    if figure is not None and (g := figure.intersection(shapely.box(x0, z0 - z, x1, z1 - z))).geom_type == 'Polygon' and g.area > .01: ring = [(a, b - z0 + z) for a, b in shapely.geometry.polygon.orient(g).exterior.coords[:-1]]
    q = collections.OrderedDict(id=oid, hostId=host, profile=[[round(float(a), 4) + 0., round(float(b), 4) + 0.] for a, b in ring], rootMatrix=[round(float(v), 7) + 0. for v in m], depth=round(float(depth), 4), source=source)
    if filling: q['fillingId'] = filling
    return q


# ---------------------------------------------------------------- rooms
def cut(ring, passages):
    """Outline with a point at both ends of every passage without a leaf (centre, direction, width), so that the gap is a side of its own."""
    out = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        p, q = np.array(a, float), np.array(b, float); l = np.linalg.norm(q - p); d = (q - p) / l; n = np.array([-d[1], d[0]]); at = []; out.append(list(a))
        for c, u, w in passages:
            if abs(np.dot(u, n)) > .05 or abs(np.dot(c - p, n)) > .8: continue
            m = np.dot(c - p, d); x, y = max(m - w / 2, 0), min(m + w / 2, l)
            if y - x > .1: at += [x, y]
        last = 0.
        for x in sorted(at):
            if x - last > .1 and l - x > .1: out.append([round(float(v), 3) for v in p + d * x]); last = x
    return out


def said(ring, drawn, words, room):
    """The words that the package gives for the sides of its outline ("sides" in rooms.json, one per side), for the sides of the finished one."""
    D = drawn[:-1] if list(drawn[0]) == list(drawn[-1]) else drawn
    if len(words) != len(D): sys.exit('rooms.json, %s: %d words for %d sides' % (room, len(words), len(D)))
    E = [LineString([a, b]) for a, b in zip(D, D[1:] + D[:1])]; return [words[int(np.argmin([k.distance(Point((np.array(a) + b) / 2)) for k in E]))] for a, b in zip(ring, np.roll(np.array(ring), -1, 0))]


def outline_sides(ring, walls, others, passages):
    """One word per side of a room outline: what stands behind most of its length."""
    P = np.array(ring); out = []; W, O, G = (shapely.union_all(k).buffer(.07) if k else Polygon() for k in (walls, others, passages))
    for a, b in zip(P, np.roll(P, -1, 0)):
        d = b - a; n = np.array([d[1], -d[0]]) / max(np.linalg.norm(d), 1e-9); X = shapely.points([a + d * t + n * .05 for t in np.linspace(.06, .94, 11)])
        out.append('open' if shapely.contains(G, X).mean() > .5 else 'wall' if shapely.contains(W, X).mean() >= .5 else 'other body' if shapely.contains(O, X).mean() >= .5 else 'open')
    return out


def hull(P):
    g = MultiPoint(np.round(P, 4)).convex_hull; return g if g.geom_type == 'Polygon' else LineString(P[:2]).buffer(.01) if len(P) > 1 else Point(P[0]).buffer(.01)


def ceiling_shape(faces, area):
    """flat, sloped, mixed or unknown from the faces of the ceilings of a room that look down (list of (normals, areas)); unknown where they cover less than half of it."""
    n = np.concatenate([k for k, _ in faces]) if faces else np.zeros((0, 3)); a = np.concatenate([k for _, k in faces]) if faces else np.zeros(0); down = n[:, 2] < -.25; n, a = n[down], a[down]
    if not len(a) or (a * -n[:, 2]).sum() < .5 * area: return 'unknown'
    flat = a[n[:, 2] < -.985].sum() / a.sum(); return 'flat' if flat > .9 else 'sloped' if flat < .1 else 'mixed'


# ---------------------------------------------------------------- the whole file
def not_known(reg, uses):
    """Values that nobody knows are said, not left out in silence: "unknown" where the requirements take the word, else left out and their numbers listed ("omit and list"); values outside their range are no values. Returns a count by attribute."""
    n = collections.Counter(); uses = REQ.uses(uses); codes = REQ.type_codes(reg)
    for row in REQ.attributes:
        root, key = REQ.split_key(row)
        if not row['key'] or not root or root in ('openings', 'referencePoints') or row['type'] == 'Quantity' or row['ifUnknown'] not in ('unknown', 'omit and list') or key.endswith('*'): continue
        for _, o in REQ.items(reg, row, codes):
            if row['ifUnknown'] == 'unknown':
                if REQ.need(row, uses) == 'M' and path(o, key) in (None, '', []): *way, last = key.split('.'); at = o; [at := at.setdefault(k, {}) for k in way]; at[last] = 'unknown'; n[row['id'] + ' ' + row['name'] + ' (unknown)'] += 1
                continue
            v = path(o, key); home, last = (o.get('properties') or {}, key[11:]) if key.startswith('properties.') else (o, key)
            if v is not None and v not in ('unknown', '', []) and not (row['type'] in ('Number', 'Integer') and REQ.problem(row, v)): continue
            home.pop(last, None)
            if last == 'roomIds': home[last] = []
            if REQ.need(row, uses) != 'M' and v is None: continue
            box = o['properties'] if root == 'elements' else o; have = several(box['unknownValues']) if box.get('unknownValues') else []; box['unknownValues'] = ', '.join(dict.fromkeys([*have, row['id']])); n[row['id'] + ' ' + row['name']] += 1
    return n


def earlier_release(models, archive, model_id, version, first=None):
    """bim.json of the newest version before this one: in public/models, else (this version is installed already) in work/archive/models/<id>-vNNN. None only for a building without any release, or where "firstVersion" of web_config.json names this very version."""
    number = lambda i: int(m[1]) if (m := re.search(r'-v(\d+)$', i)) else 0; read = lambda f: json.loads(f.read_text(encoding='utf-8')).get('models', []) if f.exists() else []; base = re.sub(r'-v\d+$', '', model_id)
    shown = read(models / 'catalog.json'); L = [(e.get('version') or number(e['id']), e['id'], models / e['bim'] if e.get('bim') else None) for e in shown]
    if not any(n < version and i != model_id for n, i, _ in L):
        named = {e['id']: Path(e['bim']).name for f in sorted([*archive.glob('catalog.json'), *archive.glob('*/catalog.json'), *archive.glob('*/models/catalog.json')]) for e in read(f) if e.get('bim')}; L = []
        for d in archive.glob(base + '-v*'):
            if not d.is_dir() or not re.fullmatch(re.escape(base) + r'-v\d+', d.name): continue
            B = [f for f in d.glob('bim-*.json') if not f.name.endswith('.validation.json')]; L.append((number(d.name), d.name, next((f for f in B if f.name == named.get(d.name)), B[0] if len(B) == 1 else None)))
    L = [k for k in L if k[0] < version and k[1] != model_id]
    if L:
        _, i, f = max(L, key=lambda k: k[:2])
        if f and f.exists(): return f
        if first != model_id: sys.exit('%s is the version before %s, but its bim-*.json is missing (or there are several and no catalog.json names one): %s. Without it nobody knows which ids are gone; nothing was exported' % (i, model_id, f or (models if shown and any(e['id'] == i for e in shown) else archive) / i))
    elif first != model_id and shown: sys.exit('public/ holds %s, and there is no earlier version in %s. Put the files of the version before it there, as %s-vNNN/. If %s is the first version of this building, write "firstVersion": "%s" in web_config.json; nothing was exported' % (', '.join(e['id'] for e in shown), archive, base, model_id, model_id))
    return None


def removed(old, reg, secret, private_words, public_names):
    """(ids of the last version that are gone, those that would name a room that is not public and are only counted)."""
    slug = lambda t: re.sub(r'[^a-z0-9]+', '-', t.lower().translate(str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'é': 'e', 'è': 'e'}))).strip('-'); ok = {slug(n) for n in public_names}; bad = [w for w in map(slug, private_words) if len(w) > 2 and w not in ok]
    now = {e['id'] for e in reg['elements']}; gone, held = [], set()
    for e in old['elements']:
        if e['id'] in now: continue
        closed = [r for r in e.get('roomIds') or () if not any(k and k in slug(r) for k in ok)]
        if secret.search(e['id']) or closed or any(re.search(r'(?<![a-z])%s(?![a-z])' % re.escape(w), slug(e['id'])) for w in bad): held.add(e['id'])
        else: gone.append(e['id'])
    return sorted(gone), held


def short(text): return hashlib.sha1(text.encode()).hexdigest()[:10]


PUBLISHED = [(r'^neutral\.volume$', 'Neutral, light'), (r' \(clear\)$', ', clear'), (r'  +', ' ')]


def publish_words(reg, words, prefix=''):
    """Words of the native model that should not be read by visitors, in the names of elements, families, types and materials: the three above and "publishedWords" of the building ([pattern, text])."""
    W = [(re.compile(a), b) for a, b in (*PUBLISHED, *words)]
    def said(t):
        for a, b in W: t = a.sub(b, t)
        return t[:1].upper() + t[1:]
    for e in reg['elements']:
        e['name'] = said(e['name']); P = e['properties']
        for k in ('material', 'species'):
            if isinstance(P.get(k), str): P[k] = said(P[k])
    for x in (*reg['families'], *reg['types']): x['name'] = said(x['name'])
    for r in reg['rooms'] if prefix else ():      # numbers of the owner start with the number of the property: not for visitors
        if r.get('number'): r['number'] = re.sub('^(?:%s)' % prefix, '', r['number'])


def source_page(reg, cfg):
    """Public list of the sources and decisions named in the BIM data, for the About text, and the numbers without an entry."""
    S = collections.Counter(n for e in reg['elements'] for n in several(e['evidence']['source'])) + collections.Counter(re.findall(r'[A-Z]{2,4}-S\d{3}', reg['project']['positionSource'])); D = {n for e in reg['elements'] for n in several(e['properties'].get('decisionIds') or '') if n}
    rest = re.findall(r'[A-Z]{2,4}-[DS]\d{3}', json.dumps([reg['project'].get('acceptedDeviations'), reg['rooms'], reg['buildings'], reg.get('referencePoints')])); S.update(n for n in rest if '-S' in n); D |= {n for n in rest if '-D' in n}      # the numbers in remarks, rooms and reference points count as well
    miss = [n for n in [*S, *D] if n != 'none' and n not in cfg['sourceList'] and n not in cfg.get('decisionList', {})]; row = lambda n, t: '<li><strong>%s</strong> %s</li>' % (n, t)
    h = '\n<h3>List of sources</h3>\n<ul>\n%s\n</ul>\n' % '\n'.join(row(n, cfg['sourceList'][n]) for n in sorted(S) if n in cfg['sourceList'])
    if D: h += '<h3>List of decisions</h3>\n<ul>\n%s\n</ul>\n' % '\n'.join(row(n, cfg['decisionList'][n]) for n in sorted(D) if n in cfg.get('decisionList', {}))
    return (h if S.keys() & cfg['sourceList'].keys() else ''), miss
