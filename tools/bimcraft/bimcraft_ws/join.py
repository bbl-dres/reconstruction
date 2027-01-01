"""The single model from the packages.   py join.py            -> out/<id>.bimc: packages inserted, classes, schedules, views; then the checks
                                         py join.py export     -> out/export/<set>.glb with pictures, Exterior.glb, Interior.glb, All.glb
                                         py join.py check      -> lists; hanging lamps and equal planes as well (they need the export)
                                         py join.py shapes     -> only these last two, under a minute
A package's own file stays as it is. Work sets named in house.NOT_EXPORTED (the reference points) stay in the native model only.
Trial into another folder: XX_JOIN_OUT=<folder> py join.py; packages are always read from out/."""
import collections, hashlib, json, math, os, re, shutil, struct, sys, time, uuid
import numpy as np
import shapely, shapely.geometry
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import uniform
from kit import CATS, HERE, LEVELS, MATERIALS, NAMES, OUT, PRE, SETS, Script, cmd, elements, insert, mm, pts, run

import house
import words
PARTS = house.PARTS; MODEL = house.ID + '.bimc'
TO = Path(os.environ.get('XX_JOIN_OUT') or OUT).resolve(); TO.mkdir(parents=True, exist_ok=True)
VIEWS = {'All': list(SETS.values()), 'Exterior': [v for k, v in SETS.items() if k not in (20, 21, 22)], 'Interior': [v for k, v in SETS.items() if k in (20, 21, 22)], **{v: [v] for v in SETS.values()}}
# IFC class of a generic component whose package set none: the element code decides, then the element word of the family (sheet "Codes"), then these patterns: whole words, first hit; the family name decides, the part text only when the name says nothing (lamps, furniture, doors and windows have a native category).
# Exceptions first, then the general words. A family of your house that gets the wrong class: add it to CLASS below.
IFC = [(k, re.compile(r'\b(%s)\b' % r)) for k, r in (
    ('IFCFURNISHINGELEMENT', r'statues?|busts?|vases?|urns?|jars?|planters?|figures?|troughs?'), ('IFCCOVERING', r'^kerb( .*)?|^coping( .*)?|^stair runner.*|^pier facing|^quoin pair|^window breast panel|^panel (over door|under window)( .*)?'), ('IFCFOOTING', r'^foundation .*'),
    ('IFCWALL', r'^stair wall .*|^wall filling( .*)?'), ('IFCGEOGRAPHICELEMENT', r'^plant .*'), ('IFCMEMBER', r'^(trellis|arbour frame|wire mesh)( .*)?'), ('IFCRAILING', r'iron bars|gate iron|baluster .*|balustrade .*'),
    ('IFCBUILDINGELEMENTPROXY', r'^reference point.*|flagpole( .*)?|car parked'), ('IFCTRANSPORTELEMENT', r'lift car|lifts?'), ('IFCTANK', r'hot water cylinder'), ('IFCBOILER', r'boiler'), ('IFCPIPESEGMENT', r'flue pipe|vent pipe|rain pipes?|drain channel|downpipes?|gutters?'), ('IFCSPACEHEATER', r'(tiled )?stoves?|radiators?|convectors?'),
    ('IFCWINDOW', r'skylights?|rooflights?|borrowed light'), ('IFCDOOR', r'jib doors?|shed doors?'), ('IFCCOVERING', r'window casing.*|archivolt( .*)?|chimneypieces?|surround( .*)?|frame( .*)?|entablatures?|.*rustication|coffer( .*)?|column pedestal|pedestals?|(barrel )?vaults?|vaulted ceilings?|ceiling fields?'),
    ('IFCRAMP', r'ramps?'), ('IFCCOVERING', r'tile floor|carpets?|(beam|timber|boarded|panel|lattice|plastered|coffered) ceilings?|cladding|strings?'), ('IFCWALL', r'inner walls?|shed walls?|yard wall|retaining walls?|garden wall|basement wall|gable walls?|wall heads?|merlons?|battlements?|buttress(es)?|stair cores?'),
    ('IFCLIGHTFIXTURE', r'lamps?|chandeliers?|sconces?|(hanging|street) lanterns?|pendants?|ceiling lights?|spotlights?'), ('IFCCOLUMN', r'columns?|colonn?ettes?|half columns?|pilasters?|pillars?|piers?'), ('IFCMEMBER', r'(vault )?ribs?|tie rods?|beams?|trusse?s?|rafters?|purlins?|braces?|posts?|joists?|corbels?|brackets?|consoles?'),
    ('IFCGEOGRAPHICELEMENT', r'trees?|palms?|ivy|vine|rockwork|hedges?|plants?|shrubs?|beds?|topiary|climbers?|context|surroundings|terrain|lawns?|paths?|paving|gravel|water|edging|fountains?|basins?|sundial|boulders?'),
    ('IFCRAILING', r'railings?|balusters?|balustrades?|handrails?|snow guards?|gate lea(f|ves)|gates?|fences?|bollards?'), ('IFCFURNITURE', r'showcases?|curtains?|bench(es)?|tables?|chairs?|desks?|counters?|shel(f|ves)|cabinets?|cupboards?|sideboards?|cases?|sofas?|armchairs?|pergola'),
    ('IFCCURTAINWALL', r'glazing|glazed (partition|opening|screen)s?'), ('IFCCHIMNEY', r'chimneys?|stacks?'),
    ('IFCROOF', r'spires?|lanterns?|roofs?|(glazed |ridge |hip )?tiles?|ridges?|hips?|valleys?|flashings?|aprons?|sheets?|finials?|dormers?|flags?|vents?|hoods?|weather ?vanes?'),
    ('IFCCOVERING', r'paint(ed|ing)?|limewash|dado|panelling|wainscot|embrasures?|reveals?|fireplaces?|mantel|niches?|fabric|marble|stucco|mouldings?|linings?|coat|finish|skirtings?|parquet|boards?|joints|(string |sill |eaves )?courses?|bands?|cornices?|architraves?|friezes?|surrounds?|ashlar|plinths?|sills?|keystones?|pediments?|tympan(um|a)|reliefs?|imposts?|shutters?|blinds?|grilles?|coves?|ceilings?|mosaics?|pinnacles?|boss|shields?|tablets?|arches|arch'),
    ('IFCSTAIR', r'stairs?|steps?|perron'), ('IFCSLAB', r'slabs?|floors?|landings?|thresholds?|platforms?|canop(y|ies)|podium'), ('IFCWALL', r'walls?|kerbs?|partitions?|masonry|infill|parapets?|gables?|turrets?|arcades?|portals?'))]


def ifc(part, family='', code=None):
    known = words.one('ifcClass', family, code)
    if known: return known.upper()
    for q in (re.sub(r'^XX[_ ]', '', family).lower(), re.split(r',| over | in | of | above | beside | on ', (part or '').lower())[0]):
        if q == 'neighbour' or 'neighbour' in q: return 'IFCBUILDINGELEMENTPROXY'
        q = re.sub(r'\b(stair hall|roof terrace)\b', '', q)      # a place, not a thing
        k = next((k for k, r in IFC if r.search(q)), None)
        if k: return k
    return 'IFCBUILDINGELEMENTPROXY'


CLASS = {}      # family -> IFC class, for families whose class the words above do not give, for example {'XX_Washing machine': 'IFCELECTRICAPPLIANCE'}
SAME = {}       # material -> the material that replaces it, when two packages made the same one


def materials(M):
    """SAME, then every material XX that nothing uses goes. Layers and family forms hold the id of a material, stair types (and what else the program writes so) its name: both count as use."""
    g = {v['name']: v['guid'] for v in M['library'].values() if v['kind'] == 'material'}; S = {b: a for b, a in SAME.items() if a in M['materials'] and b in M['materials']}; ids, used = {v: k for k, v in g.items()}, set()
    def walk(o, key=''):
        if isinstance(o, dict): return {k: walk(v, k) for k, v in o.items()}
        if isinstance(o, list): return [walk(v, key) for v in o]
        if not isinstance(o, str): return o
        if o in ids: n = S.get(ids[o], ids[o]); used.add(n); return g[n]
        if o in M['materials']: n = S.get(o, o) if 'material' in key.lower() else o; used.add(n); return n
        return o
    M.update({k: walk(v, k) for k, v in M.items() if k not in ('library', 'materials')}); off = {n for n in M['materials'] if n.startswith('XX ') and n not in used}
    for n in off: del M['materials'][n]
    for i in [i for i, v in M['library'].items() if v['kind'] == 'material' and v['name'] in off]: del M['library'][i]
    for n, (_, tr) in MATERIALS.items(): assert not tr or n not in M['materials'] or M['materials'][n].get('transparency') == tr, 'glass lost: ' + n
    print('materials', len(M['materials']), '; unused', len(off))


def go(args, what):
    r = run(args, TO)
    if r['code']: sys.exit('%s FAILED: %s' % (what, r['text'][-1500:]))
    print('%s %.0f s' % (what, r['seconds']), flush=True); return r


def colours():
    """{material: '#rrggbb'} of the joined project: the kit's, then what the packages define (first definition wins, as with insert)."""
    C = {k: c.lower() for k, (c, _) in MATERIALS.items()}
    for p in PARTS:
        f = OUT / p / (p + '.txt')
        for l in f.read_text(encoding='utf-8').splitlines() if f.exists() else []:
            if l.startswith('material '):
                q = json.loads(l.split(' ', 1)[1])
                if q.get('color'):
                    c = q['color'].lower(); C.setdefault(q['name'], c)
                    if C[q['name']] != c: print('  material with two colours', q['name'], C[q['name']], c, p)
    seen = set()
    for n, c in C.items():                                                  # a GLB names a material by its colour only: every material gets one of its own, one step of 255 beside it
        k = 0
        while c in seen: k += 1; v = [int(C[n][i:i + 2], 16) for i in (1, 3, 5)]; v[(k - 1) % 3] += (1 if v[(k - 1) % 3] < 128 else -1) * ((k + 2) // 3); c = '#%02x%02x%02x' % tuple(v)
        seen.add(c); C[n] = c
    return C


def union(n, v, SRC, bad):
    """One family from several with the same name: every type brings its own forms (parameter Variant). A type name used for two shapes gets its size, in the package's copy too."""
    T, forms, seen = {}, [], {}
    for p, q in v:
        ty = q.get('types') or {'Standard': {}}; ren = {}
        if any(set(x) - {'Variant'} for x in ty.values()) or any(f.get('visible') and not re.fullmatch(r'Variant = \d+', f['visible']) for f in q['forms']): bad.append('family %s (%s) is built from parameters: cannot be united' % (n, p)); return None
        for k, x in ty.items():
            F = [{a: b for a, b in f.items() if a != 'visible'} for f in q['forms'] if not f.get('visible') or f['visible'] == 'Variant = %d' % x.get('Variant', 0)]; key = json.dumps(F, sort_keys=True); name = k
            P = np.array([c for f in F for tri in f.get('mesh', []) for c in tri], float) if all('mesh' in f for f in F) else np.zeros((1, 3))
            if name in seen and seen[name] != key or name in ('Standard', words.ONE): name = ' x '.join('%d' % round(s) for s in np.ptp(P, 0)[[0, 2, 1]])      # width, height, depth
            while name in seen and seen[name] != key: name += ' ' + p
            if name not in seen: seen[name] = key; T[name] = {'Variant': len(T) + 1}; forms += [{**f, 'visible': 'Variant = %d' % len(T)} for f in F]
            if name != k: ren[k] = name
        if ren:
            f = SRC / p / (p + '.bimc'); M = json.loads(f.read_text(encoding='utf-8')); fam = M['families'][n]; fam['types'] = {ren.get(k, k): x for k, x in fam['types'].items()} or {ren['Standard']: {}}; hit = 0
            for g in M['library'].values():
                for k, w in ren.items():
                    if g['kind'] == 'family-type' and g['name'] == '%s: %s' % (n, k): g['name'] = '%s: %s' % (n, w); hit += 1; break
            assert hit == len(ren), (n, p, ren, hit); f.write_text(json.dumps(M, ensure_ascii=False), encoding='utf-8')
    return {**v[0][1], 'types': T, 'parameters': [{'name': 'Variant', 'kind': 'integer', 'value': 1}], 'forms': forms}


def clashes(parts, SRC=OUT):
    """Families, types and materials that several packages define. Same design with other sizes: one family with all types, declared before the packages come in (insert keeps the first definition).
    Different things under one name: listed, and the join stops."""
    D = collections.OrderedDict(); bad = []; L = []
    for p in parts:
        for l in (SRC / p / (p + '.txt')).read_text(encoding='utf-8').splitlines():
            m = re.match(r'(?:@\w+ = )?(family|type) (\{.*)', l)
            if m: q = json.loads(m[2]); D.setdefault((m[1], q.get('category') if m[1] == 'type' else '', q['name']), []).append((p, q))
    for (c, _, n), v in D.items():
        if len({p for p, _ in v}) < 2: continue
        if c == 'type':
            if len({json.dumps(q, sort_keys=True) for _, q in v}) > 1: bad.append('type %s: %s' % (n, [p for p, _ in v]))
            continue
        if len({json.dumps({k: x for k, x in q.items() if k != 'types'}, sort_keys=True) for _, q in v}) > 1:
            q = union(n, v, SRC, bad)
            if q: L.append('family ' + json.dumps(q, ensure_ascii=False)); print('  one family for', [p for p, _ in v], n, len(q['types']), 'types')
            continue
        T = {}
        for p, q in v:
            for k, x in (q.get('types') or {}).items():
                if T.setdefault(k, x) != x: bad.append('family %s, type %s has two sizes' % (n, k))
        L.append('family ' + json.dumps({**v[0][1], 'types': T} if T else v[0][1], ensure_ascii=False)); print('  one family for', [p for p, _ in v], n, len(T), 'types')
    if bad and os.environ.get('XX_JOIN_TRIAL'): print('IGNORED IN THE TRIAL', bad); bad = []
    if bad: sys.exit('one name for different things:\n  ' + '\n  '.join(bad))
    return L


def build():
    parts = [p for p in PARTS if (OUT / p / (p + '.bimc')).exists()]; print('packages', parts, '->', TO); SRC = TO / 'join_src'
    for p in parts:                                                         # own copies: agents may rebuild a package while the join runs
        (SRC / p).mkdir(parents=True, exist_ok=True)
        for x in ('.txt', '.bimc'):
            a, b = OUT / p / (p + x), SRC / p / (p + x)
            for _ in range(60):
                if a.exists() and time.time() - a.stat().st_mtime > 4: break
                time.sleep(1)
            if not b.exists() or b.stat().st_mtime != a.stat().st_mtime: shutil.copy2(a, b)
    F = clashes(parts, SRC); C = colours(); clear = {}; tw = collections.defaultdict(list); [tw[c].append(m) for m, c in C.items()]; print('one colour for several materials', {c: v for c, v in tw.items() if len(v) > 1})
    lost = NAMES.unused((SRC / p / (p + '.txt')).read_text(encoding='utf-8') for p in parts)
    if lost: print('rows of names.csv that no package uses:', len(lost), lost[:8])
    s = Script('j_')
    for p in parts:
        T = (SRC / p / (p + '.txt')).read_text(encoding='utf-8').splitlines()
        for l in T:
            if l.startswith('material '): q = json.loads(l[9:]); clear.setdefault(q['name'], q.get('transparency', 0))
        s.lines += [l for l in T if re.match(r'type .*"category": "toposolid"', l)] + [l for l in T if l.startswith('filter ')]
    s.lines = [cmd('material', {'name': m, 'color': c, 'transparency': MATERIALS[m][1] if m in MATERIALS else clear.get(m, 0)}) for m, c in C.items()] + s.lines + F      # colour always together with the transparency: a colour alone makes glass opaque
    s.add(cmd('room_area', {'at': 'finish'})); s.add(cmd('project_info', {'name': house.NAME, 'building': house.NAME}))
    G = house.GEOREF; s.add(cmd('georeference', {**G, **{k: mm(G[k]) for k in ('eastings', 'northings', 'height')}}))
    for k in SETS.values(): s.add(cmd('filter', {'name': 'Set ' + k, 'categories': [c + 's' if c[-1] != 's' else c for c in CATS if c not in ('toposolid',)] + ['toposolids'], 'rules': [{'field': 'XX_WorkSet', 'op': 'equals', 'value': k}]}))
    G = [q for p in parts for l in (SRC / p / (p + '.txt')).read_text(encoding='utf-8').splitlines() if l.startswith('graphics ') for q in json.loads(l[9:]).get('filters', [])]      # ground colours: a toposolid shows its type's colour only through a view filter
    for v, show in VIEWS.items(): s.add(cmd('template', {'name': v, 'kind': '3d', 'controls': ['categories', 'filters'], 'filters': [{'filter': 'Set ' + k, 'hidden': True} for k in SETS.values() if k not in show] + G}))
    s.add(cmd('graphics', {'view': '{3D}', 'template': 'All'}))
    import texturen; s.lines += texturen.lines(C)
    for n in ('XX_TypeMark', 'XX_RoomA', 'XX_RoomB'): s.add(cmd('parameter', {'name': n, 'kind': 'text', 'categories': ['door', 'window', 'component'], 'sets': {c: 'XX_Provenance' for c in ('door', 'window', 'component')}}))
    s.add(cmd('parameter', {'name': 'XX_Class', 'kind': 'text', 'categories': ['component'], 'sets': {'component': 'XX_Provenance'}})); S3 = ['Width', 'Depth', 'Height', 'Material']; cl = lambda v: [{'field': 'XX_Class', 'op': 'equals', 'value': v}]
    is_, no = (lambda f, v: {'field': f, 'op': 'begins-with', 'value': v}), (lambda f, v: {'field': f, 'op': 'not-begins-with', 'value': v}); D = ['XX_TypeMark', 'Family', 'Type', 'Width', 'Height']; W = [no('Family', 'XX_Niche'), no('Family', 'XX_Opening')]; O = [no('Family', 'XX_Opening')]
    for n, c, fl, so, gr, fi in (('XX Rooms', 'rooms', ['Number', 'Name', 'Level', 'Area'], ['Level', 'Number'], False, []), ('XX Windows', 'windows', D + ['XX_RoomA', 'Level', 'XX_RegistryId'], ['XX_TypeMark', 'XX_RegistryId'], False, W), ('XX Window types', 'windows', D + ['Count'], ['XX_TypeMark', 'Family', 'Type'], True, W),
                                 ('XX Doors', 'doors', D + ['XX_RoomA', 'XX_RoomB', 'Level', 'XX_RegistryId'], ['XX_TypeMark', 'XX_RegistryId'], False, O), ('XX Door types', 'doors', D + ['Count'], ['XX_TypeMark', 'Family', 'Type'], True, O),
                                 ('XX Openings', 'doors', D + ['XX_RoomA', 'XX_RoomB', 'Level', 'XX_RegistryId'], ['XX_TypeMark', 'XX_RegistryId'], False, [is_('Family', 'XX_Opening')]), *((n, 'components', ['XX_RoomA', 'Family', 'Type', *S3, 'Level', 'Count'], ['XX_RoomA', 'Family', 'Type'], True, cl(n[3:])) for n in ('XX Furniture', 'XX Lamps', 'XX Sanitary ware and kitchen')), *((n, 'components', ['Family', 'Type', *S3, 'Level', 'Count'], ['Family', 'Type', 'Level'], True, cl(n[3:])) for n in ('XX Columns and pilasters', 'XX Trees and planting')),
                                 ('XX Furnishing by room', 'components', ['XX_RoomA', 'XX_Class', 'Family', 'Type', 'Count'], ['XX_RoomA', 'XX_Class', 'Family', 'Type'], True, [{'field': 'XX_WorkSet', 'op': 'equals', 'value': SETS[22]}]), ('XX Walls by type, volume of native walls only', 'walls', ['Type', 'Thickness', {'name': 'Area', 'total': True}, {'name': 'Volume', 'total': True}, 'Count'], ['Type'], True, []), ('XX Parts', 'components', ['XX_WorkSet', 'XX_Part', 'Count'], ['XX_WorkSet', 'XX_Part'], True, []),
                                 *(('XX Low confidence ' + k, k, ['XX_RegistryId', 'XX_WorkSet', 'XX_Part', 'XX_Method', 'XX_Tol', 'XX_Basis'], ['XX_WorkSet', 'XX_RegistryId'], False, [{'field': 'XX_Confidence', 'op': 'equals', 'value': 'low'}]) for k in ('components', 'doors', 'windows', 'walls', 'floors', 'ceilings', 'roofs', 'rooms', 'railings', 'stairs', 'beams'))):      # a multi-category schedule does not know project parameters
        s.add(cmd('schedule', {'name': n, 'category': c, 'fields': fl, 'sort': so, 'grouped': gr, **({'filters': fi} if fi else {})}))
    for n, a, b, d in house.ELEVATIONS: s.add(cmd('elevation', {'name': n, 'start': pts([a])[0], 'end': pts([b])[0], 'depth': mm(d)})); s.add(cmd('crop', {'view': n, 'region': [[0, mm(house.VIEW_Z[0])], [mm(math.dist(a, b)), mm(house.VIEW_Z[1])]]}))
    for n, a, b, d in house.SECTIONS: s.add(cmd('section', {'name': n, 'start': pts([a])[0], 'end': pts([b])[0], 'depth': mm(d)})); s.add(cmd('crop', {'view': n, 'region': [[0, mm(house.VIEW_Z[0])], [mm(math.dist(a, b)), mm(house.VIEW_Z[1])]]}))
    (TO / 'join0.txt').write_text('\n'.join(s.lines) + '\n', encoding='utf-8'); go(['run', OUT / 'base.bimc', '--script', 'join0.txt', '--save', 'join0.bimc'], 'project, materials, views')
    (TO / 'join1.txt').write_text('\n'.join(insert(SRC / p / (p + '.bimc')) for p in parts) + '\n', encoding='utf-8'); r = go(['run', 'join0.bimc', '--script', 'join1.txt', '--save', MODEL], 'insert')
    for x in r['replies']:
        if isinstance(x, dict) and x.get('left_out'): print('  left out', str(x['left_out'])[:300])
    w = [x for x in r['replies'] if isinstance(x, dict) and x.get('warning')]; print('warnings', len(w)); [print('  ', str(x.get('name', '')), x['warning'][:160]) for x in w[:12]]
    M = json.loads((TO / MODEL).read_text(encoding='utf-8')); uniform.names(M); uniform.fill(M); lib = {v['guid']: v['name'] for v in M['library'].values()}; pk = next(g for g, k in lib.items() if k == 'XX_Part'); ws = next(g for g, k in lib.items() if k == 'XX_WorkSet'); ec = next((g for g, k in lib.items() if k == 'XX_ElementCode'), None); part, codes = {}, {}; n = 0      # classes straight into the file: the command `family` takes over a second for each
    for e in M['elements'].values():
        if e['category'] == 'component': part.setdefault(lib[e['family']], (e.get('params') or {}).get(pk)); codes[lib[e['family']]] = codes.get(lib[e['family']]) or (e.get('params') or {}).get(ec)
    for k, p in part.items():
        if CLASS.get(k) in ('IFCELECTRICAPPLIANCE', 'IFCSPACEHEATER'): M['families'][k]['category'] = 'generic'      # a furniture family is always written as IfcFurniture
        if (M['families'][k]['category'] == 'generic' or k in CLASS) and not (M['families'][k].get('ifc') or {}).get('class'): M['families'][k]['ifc'] = {'class': CLASS.get(k) or ifc(p, k, codes.get(k))}; n += 1
    c = collections.Counter()
    for e in M['elements'].values():                                        # lamps are furnishing
        q = e.get('params') or {}
        if e['category'] == 'component' and M['families'][lib[e['family']]]['category'] == 'lighting' and q.get(ws) in (SETS[20], SETS[21]): q[ws] = SETS[22]; c['lamps to set 22'] += 1
    for e in M['elements'].values():                                        # the reference points are locked
        if str((e.get('params') or {}).get(ws) or '')[:2] in house.NOT_EXPORTED: e['pinned'] = True; c['locked'] += 1
    uniform.rooms(M); materials(M); (TO / MODEL).write_bytes(json.dumps(M, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    print('families %d, types %d' % (len(M['families']), sum(len(f['types']) for f in M['families'].values())), dict(c), 'IFC classes', n, '; proxies', collections.Counter(p for k, p in part.items() if ((M['families'][k].get('ifc') or {}).get('class') or '').endswith('PROXY')).most_common(12)); check()


def check():
    E = elements(MODEL, cwd=TO); ids, bad, sets = collections.Counter(), collections.Counter(), collections.Counter()
    for c, L in E.items():
        for e in L:
            p = e.get('params') or {}; ids[p.get('XX_RegistryId')] += 1; sets[p.get('XX_WorkSet')] += 1
            for k in ('XX_RegistryId', 'XX_WorkSet', 'XX_Source', 'XX_Method'):
                if not p.get(k): bad[c, k] += 1
    print('elements', {c: len(L) for c, L in E.items() if L}); print('sets', dict(sets)); print('without', dict(bad)); print('ids used twice', [(k, n) for k, n in ids.items() if n > 1][:12])
    inst = collections.Counter(e['family'] for e in E['component']); print('families', len(inst), 'placed more than once', sum(n > 1 for n in inst.values()))
    f = OUT / house.ROOM_PACKAGE / 'rooms.json'; R = {k: shapely.geometry.Polygon(q['polygon']).area for k, q in json.loads(f.read_text(encoding='utf-8')).items()} if f.exists() else {}; H = {e.get('number'): round(e.get('area_m2') or 0, 1) for e in E['room']}
    print('rooms', len(H), 'missing', sorted(set(R) - set(H)), 'new', sorted(set(H) - set(R), key=str)); print('area differs from rooms.json by more than 8 % and 1.5 m2', [(k, H[k], round(R[k], 1)) for k in sorted(set(H) & set(R)) if abs(H[k] - R[k]) > max(1.5, .08 * R[k])])
    marks = collections.defaultdict(lambda: collections.defaultdict(int))
    for e in E['door'] + E['window']:
        k = (e.get('params') or {}).get('XX_TypeMark')
        if k: marks[k][e['family'][3:], round(e['width']), round(e['height'])] += 1
    print('one mark on several sizes', sum(len(v) > 1 for v in marks.values())); [print('  ', k, dict(v)) for k, v in sorted(marks.items()) if len(v) > 1]
    odd = collections.Counter((e['family'], e['type'], round(e['width']), round(e['height'])) for e in E['door'] + E['window'] if (m := re.match(r'(\d+) x (\d+)', str(e['type']))) and (abs(int(m[1]) - e['width']) > 10 or abs(int(m[2]) - e['height']) > 10)); print('type name against size', len(odd)); [print('   %s "%s" is %d x %d (%d)' % (*k, n)) for k, n in odd.items()]
    shapes()


HANG = re.compile(r'lamp|spotlight|pendant|chandelier|track rail|light rail', re.I); STAND = re.compile(r'wall|task|pole|mast|desk|table|floor|standing|street|bollard|lantern skirt', re.I); ACCEPTED = {}



def shapes():
    """Two tests on the exported triangles: lamps that hang on nothing, and faces of two materials in one plane that can be seen."""
    from glbtool import read
    t0 = time.time(); D = TO / 'export'; F = [f for k in SETS.values() if k[:2] not in ('40', '41', '50', *house.NOT_EXPORTED) and (f := D / (k + '.glb')).exists()]
    if not F or min(f.stat().st_mtime for f in F) < (TO / MODEL).stat().st_mtime: return print('hanging lamps and equal planes: not tested, no export newer than the model (py join.py export)')
    M = json.loads((TO / MODEL).read_text(encoding='utf-8')); lib = {v['guid']: v['name'] for v in M['library'].values()}; rid = next(g for g, n in lib.items() if n == 'XX_RegistryId'); info = {int(i): (e['category'], lib.get(e.get('family'), ''), (e.get('params') or {}).get(rid, '').replace(PRE, '')) for i, e in M['elements'].items()}      # from the file: the query of all elements takes minutes
    P, own, mat, names = [], [], [], {}
    for f in F:
        g, b = read(f); DT = {5126: '<f4', 5125: '<u4', 5123: '<u2'}
        def get(i): a = g['accessors'][i]; v = g['bufferViews'][a['bufferView']]; w = {'SCALAR': 1, 'VEC3': 3}[a['type']]; return np.frombuffer(b, DT[a['componentType']], a['count'] * w, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, w)
        for n in g['nodes']:
            if 'mesh' not in n: continue
            for q in g['meshes'][n['mesh']]['primitives']:
                X = get(q['attributes']['POSITION']).astype('f8')[:, [0, 2, 1]] * [1, -1, 1]; X = X[get(q['indices']).astype('i8').reshape(-1, 3)]; m = g['materials'][q['material']]; m = names.setdefault(m.get('name') or json.dumps(m.get('pbrMetallicRoughness', {}).get('baseColorFactor')), len(names)); P.append(X); own.append(np.full(len(X), int(n['extras']['id']))); mat.append(np.full(len(X), m))
    P, own, mat = np.concatenate(P), np.concatenate(own), np.concatenate(mat); C = 2.0; lo, hi = P.min(1), P.max(1); O = lo[:, :2].min(0); a, b = ((q[:, :2] - O) // C for q in (lo, hi)); a, b = a.astype(int), b.astype(int); n = b - a + 1; big = n.prod(1) > 64; W = int(b[:, 0].max()) + 1; idx = np.nonzero(~big)[0]
    r = np.repeat(idx, n[idx].prod(1)); s = np.arange(len(r)) - np.repeat(np.r_[0, np.cumsum(n[idx].prod(1))[:-1]], n[idx].prod(1)); cell = a[r, 0] + s % n[r, 0] + W * (a[r, 1] + s // n[r, 0]); o = np.argsort(cell, kind='stable'); cell, r = cell[o], r[o]; big = np.nonzero(big)[0]
    def near(x0, y0, x1, y1):
        i0, j0, i1, j1 = (int(v) for v in ((x0 - O[0]) // C, (y0 - O[1]) // C, (x1 - O[0]) // C, (y1 - O[1]) // C)); R = [big]
        for j in range(max(j0, 0), j1 + 1): R.append(r[np.searchsorted(cell, max(i0, 0) + W * j):np.searchsorted(cell, min(i1, W - 1) + W * j, 'right')])
        return np.concatenate(R)
    def ray(p, d, far, skip=()):
        """(distance, front face?) of the first hit."""
        p, d = np.asarray(p, float), np.asarray(d, float); q = p + d * far; u, v = np.minimum(p, q), np.maximum(p, q); i = near(u[0], u[1], v[0], v[1]); i = i[((lo[i] <= v + 1e-6) & (hi[i] >= u - 1e-6)).all(1)]
        if len(skip): i = i[~np.isin(own[i], skip)]
        A = P[i, 0]; e1, e2 = P[i, 1] - A, P[i, 2] - A; h = np.cross(d, e2); det = (e1 * h).sum(1); ok = np.abs(det) > 1e-12; f = np.where(ok, 1 / np.where(ok, det, 1), 0); s = p - A; x = f * (s * h).sum(1); k = np.cross(s, e1); y = f * (k @ d); t = f * (e2 * k).sum(1); ok &= (x >= -1e-6) & (y >= -1e-6) & (x + y <= 1 + 1e-6) & (t > 0) & (t < far)
        if not ok.any(): return None
        j = np.nonzero(ok)[0][np.argmin(t[ok])]; return float(t[j]), bool(det[j] > 0)
    # hanging lamps: straight up from the highest points
    o = np.argsort(own, kind='stable'); so = own[o]; bad = collections.defaultdict(list); n = 0
    for i, (c, fam, name) in info.items():
        if c != 'component' or not HANG.search(fam) or STAND.search(fam): continue
        X = P[o[np.searchsorted(so, i):np.searchsorted(so, i, 'right')]].reshape(-1, 3)
        if not len(X): continue
        z = X[:, 2].max(); X = X[X[:, 2] > z - .02]; _, k = np.unique((X[:, :2] // .25).astype(int), axis=0, return_index=True); X = X[k[np.linspace(0, len(k) - 1, min(4, len(k))).astype(int)]]; n += 1
        g = min((h[0] - .03 for p in X if (h := ray(p - [0, 0, .03], [0, 0, 1], 25, [i]))), default=99.)
        if g > ACCEPTED.get(fam, .03): bad[fam].append((round(g, 2), name))
    print('hanging lamps', n, '; with a gap above', sum(map(len, bad.values()))); [print('   %-34s %3d, gap %.2f to %s m, %s' % (k, len(v), min(v)[0], 'nothing above' if max(v)[0] == 99 else '%.2f' % max(v)[0], max(v)[1])) for k, v in sorted(bad.items(), key=lambda k: -len(k[1]))[:15]]
    # equal planes
    N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); l = np.linalg.norm(N, axis=1); i = np.nonzero(l > 2e-4)[0]; N = N[i] / l[i, None]; d = (N * P[i, 0]).sum(1); area = l[i] / 2; seen = {}; rng = np.random.default_rng(1)
    for shift in (0, .5):
        K = np.c_[np.round(N * 500), np.floor(d * 1000 + shift)].astype('i8'); _, G = np.unique(K, axis=0, return_inverse=True); G = G.reshape(-1); U = np.c_[G, own[i], mat[i]]; Q, u = np.unique(U, axis=0, return_inverse=True); u = u.reshape(-1); A = np.bincount(u, area); o2 = np.argsort(u, kind='stable'); st = np.r_[0, np.cumsum(np.bincount(u))]; ok = np.nonzero(A > .5)[0]
        for grp in np.split(ok, np.nonzero(np.diff(Q[ok, 0]))[0] + 1):
            if len(set(Q[grp, 1])) < 2 or len(set(Q[grp, 2])) < 2: continue
            nn = N[o2[st[grp[0]]]]; ax = [k for k in range(3) if k != int(np.argmax(np.abs(nn)))]; f = abs(nn[3 - sum(ax)]); T = {k: P[i[o2[st[k]:st[k + 1]]]] for k in grp}; B = {k: (v[:, :, ax].min((0, 1)), v[:, :, ax].max((0, 1))) for k, v in T.items()}; S = {}
            def shape(k):
                if k not in S: S[k] = shapely.union_all(shapely.make_valid(shapely.set_precision(shapely.polygons(T[k][:, :, ax]), 1e-4)))
                return S[k]
            for x, k in enumerate(grp):
                for m in grp[x + 1:]:
                    if Q[k, 1] == Q[m, 1] or Q[k, 2] == Q[m, 2] or np.prod(np.clip(np.minimum(B[k][1], B[m][1]) - np.maximum(B[k][0], B[m][0]), 0, None)) < .5 * f: continue
                    try: h = shape(k).intersection(shape(m))
                    except shapely.errors.GEOSException: continue
                    if h.area / f < .5: continue
                    c = T[k][0, 0]; H = [q for q in getattr(h, 'geoms', [h]) if q.geom_type == 'Polygon']; tri = [w for q in H for w in shapely.delaunay_triangles(q).geoms if q.contains(w.representative_point())] or H; w = np.array([q.area for q in tri]); free = 0
                    for q in rng.choice(len(tri), 12, p=w / w.sum()):
                        c2 = np.array(tri[q].centroid.coords[0]); p = np.zeros(3); p[ax] = c2; z = 3 - sum(ax); p[z] = c[z] - (nn[ax] * (c2 - c[ax])).sum() / nn[z]; y = ray(p + nn * .0012, nn, 3.0); free += not y or (y[1] and y[0] > .02)
                    v = h.area / f * free / 12; key = (*sorted((int(Q[k, 1]), int(Q[m, 1]))), *(np.round(nn, 1) + 0.0).tolist())
                    if v > .5 and v > seen.get(key, (0,))[0]: seen[key] = (v, Q[k], Q[m], p.round(1).tolist())
    hexes = {}; [hexes.setdefault('#%02x%02x%02x' % tuple(v['color'][:3]), k) for k, v in M['materials'].items() if k.startswith('XX ') and v.get('color')]; nm = [hexes.get(k, k) for k in names]; L = sorted(seen.values(), key=lambda k: -k[0]); say = lambda q: '%s (%s)' % (info[int(q[1])][2] or str(q[1]), nm[q[2]].replace('XX ', '')); print('equal planes that show, above 0.5 m2:', len(L), 'places, %.0f m2' % sum(k[0] for k in L)); [print('   %5.1f m2  %s = %s at %s' % (v, say(a), say(b), at)) for v, a, b, at in L[:20]]
    print('tests on %d triangles, %.0f s' % (len(P), time.time() - t0))


GROUPS = house.GROUPS      # work sets that need each other (inner walls end at roofs); the program writes at most 1.6 million triangles into one file


def split(f, ws, D):
    """One GLB of a group -> one per work set; every node carries the id of its element."""
    from glbtool import read
    g, b = read(f); W = {5126: 4, 5125: 4, 5123: 2, 5121: 1}; N = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}; out = {}
    for n in g['nodes']:
        if 'mesh' in n: out.setdefault(ws.get(str(n['extras']['id'])), []).append(n)
    for k, L in out.items():
        if not k: print('  parts without a work set', len(L), L[0]); continue
        if k == 'host': continue
        h = {q: v for q, v in g.items() if q not in ('nodes', 'meshes', 'accessors', 'bufferViews', 'buffers', 'scenes')}; h.update(scene=0, scenes=[{'nodes': list(range(len(L)))}], nodes=[], meshes=[], accessors=[], bufferViews=[]); B = [bytearray(), bytearray()]
        def take(i, w):
            a = dict(g['accessors'][i]); v = g['bufferViews'][a['bufferView']]; s = W[a['componentType']] * N[a['type']]; assert v.get('byteStride', s) == s; o = v.get('byteOffset', 0) + a.get('byteOffset', 0); d = b[o:o + s * a['count']]
            a.update(bufferView=w, byteOffset=len(B[w])); B[w] += d + b'\0' * (-len(d) % 4); h['accessors'].append(a); return len(h['accessors']) - 1
        for n in L:
            m = json.loads(json.dumps(g['meshes'][n['mesh']]))
            for p in m['primitives']: p['attributes'] = {q: take(i, 0) for q, i in p['attributes'].items()}; p['indices'] = take(p['indices'], 1)
            h['nodes'].append({**n, 'mesh': len(h['meshes'])}); h['meshes'].append(m)
        h['bufferViews'] = [{'buffer': 0, 'byteOffset': 0, 'byteLength': len(B[0]), 'byteStride': 12, 'target': 34962}, {'buffer': 0, 'byteOffset': len(B[0]), 'byteLength': len(B[1]), 'target': 34963}]; c = bytes(B[0] + B[1]); h['buffers'] = [{'byteLength': len(c)}]
        q = json.dumps(h, ensure_ascii=False, separators=(',', ':')).encode(); q += b' ' * (-len(q) % 4); (D / (k + '.glb')).write_bytes(struct.pack('<III', 0x46546C67, 2, 28 + len(q) + len(c)) + struct.pack('<II', len(q), 0x4E4F534A) + q + struct.pack('<II', len(c), 0x004E4942) + c)
    return {k: len(L) for k, L in out.items()}


def export():
    from glbtool import merge, read, triangles
    D = TO / 'export'; D.mkdir(exist_ok=True); M = json.loads((TO / MODEL).read_text(encoding='utf-8')); S = set(SETS.values()); ws = {k: next((v for v in (e.get('params') or {}).values() if isinstance(v, str) and v in S), None) for k, e in M['elements'].items()}
    used = {v for v in ws.values() if v and v[:2] not in house.NOT_EXPORTED}; todo = [k for k in SETS.values() if k in used]
    byg = {e['guid']: k for k, e in M['elements'].items()}
    def one(q):
        n = 'g' + q[0]; p = D / (n + '.bimc'); own = {k: e for k, e in M['elements'].items() if (ws[k] or '  ')[:2] in q + ('  ',) and e['category'] not in ('room', 'roomseparator', 'schedule')}; host = {byg[e['host']] for e in own.values() if e.get('host') in byg} - set(own); mine = {M['elements'][k]['guid'] for k in own}; host |= {k for k, e in M['elements'].items() if e.get('host') in mine and k not in own}
        p.write_text(json.dumps({**M, 'elements': {**own, **{h: M['elements'][h] for h in host}}}, ensure_ascii=False), encoding='utf-8'); at = {**ws, **{h: 'host' for h in host}}       # walls of another work set that carry a door of this one: written only so that the door has its wall; and openings of other sets in walls of this one: without them the wall would be closed
        r = run(['run', p, '--save', D / (n + '.glb')], TO); p.unlink()
        if r['code']: return n, r['text'][-400:]
        c = split(D / (n + '.glb'), at, D); t = triangles(read(D / (n + '.glb'))[0]); (D / (n + '.glb')).unlink(); return n, t, c
    with ThreadPoolExecutor(3) as ex:
        for q in ex.map(one, [g for g in GROUPS if any(k[:2] in g for k in todo)]):
            print(q, flush=True)
            if isinstance(q[1], str): sys.exit('export stopped')
    print('triangles', sum(triangles(read(D / (k + '.glb'))[0]) for k in todo if (D / (k + '.glb')).exists()))
    import texturen; C = colours()
    for k in todo: print('  pictures', k, texturen.texturise(D / (k + '.glb'), C), flush=True)
    for v in ('Exterior', 'Interior', 'All'):
        F = [D / (k + '.glb') for k in VIEWS[v] if k in used and (D / (k + '.glb')).exists()]
        if F: print(v, merge(D / (v + '.glb'), F), 'triangles')


if __name__ == '__main__': {'': build, 'check': check, 'export': export, 'shapes': shapes}[sys.argv[1] if len(sys.argv) > 1 else '']()
