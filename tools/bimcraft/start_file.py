"""Files for people who draw by hand (modelling guide, "Drawing by hand"): the start file, the project workbook, and the step from a drawn file to a package.

    py tools/bimcraft/start_file.py                                        tools/bimcraft/start/start.bimt and project-workbook.xlsx (letters XX, example storeys)
    py tools/bimcraft/start_file.py --code MH --name "My House" --to DIR   the same with the letters and the name of a building
    py tools/bimcraft/start_file.py --workbook                             only the workbook (BIMCraft is not needed)
    py tools/bimcraft/start_file.py take BUILDING FILE.bimc PACKAGE        for the lead: a drawn file becomes the package PACKAGE of the building

`take` gives every element without an id the next free one, fills in what follows from the drawing (work set, building, part, level of detail, tolerance, confidence, date of the source)
and writes out/PACKAGE/ for join.py. It never changes an id or a value that is there. It stops with a list where only a person knows the answer: source, method, open to visitors, room id.
The file that was handed over stays as it is; the drafter goes on in the new file <name>_with-ids.bimc beside it, so that the ids stay."""
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LEVELS = {'site': -.45, 'u1': -2.8, '00': 0.0, '01': 3.0, 'roof': 5.8}       # examples; the drafter enters the real heights
HAND = ('XX_Source', 'XX_Method', 'XX_Assumed', 'XX_Public', 'XX_ElementCode', 'XX_WorkSet')      # what a person fills in or may correct
HELP = {'XX_RegistryId': 'Leave empty: the script start_file.py take gives it. Never change it.', 'XX_WorkSet': 'Leave empty: follows from the element. Fill in only to correct it, for example 10 Envelope.',
        'XX_Building': 'Leave empty: main building. Another building: its name.', 'XX_Part': 'Leave empty: follows from the family.', 'XX_Source': 'FILL IN: number of the source list, for example XX-S001, then sheet or photo.',
        'XX_Method': 'FILL IN: a word of the list Method in the workbook, for example Scaled from drawings.', 'XX_Assumed': 'FILL IN if something is assumed: existence, position, size, shape, material, date.',
        'XX_Confidence': 'Leave empty: the highest that method and tolerance allow.', 'XX_Tol': 'Metres. Leave empty: taken from the sheet Elements.', 'XX_TolHeight': 'Metres. Leave empty: as in plan.',
        'XX_EvidenceDate': 'Leave empty: from the source list.', 'XX_LOD': 'Leave empty: taken from the sheet Elements.', 'XX_Basis': 'Optional: one sentence for the project team.', 'XX_Public': 'Rooms: FILL IN yes if visitors may enter, else no. Other elements: leave empty.',
        'XX_ElementCode': 'Only where the name leaves the kind open, for example E20.2 for front steps.'}


# ---------------------------------------------------------------- families that follow their width and height
def rect(a, b, c, d): p = [(a, b), (c, b), (c, d), (a, d)]; return [{'start': list(map(str, s)), 'end': list(map(str, e))} for s, e in zip(p, p[1:] + p[:1])]


def slab(q, near, far, mat, **more): return {'plane': 'xz', 'sketch': rect(*q), 'from': 'Wall Thickness / 2 - %d' % far, 'to': 'Wall Thickness / 2 - %d' % near, **({'material': mat} if mat else {}), **more}      # depths in mm behind the outer face
def void(): return {'plane': 'xz', 'sketch': rect('-Width / 2', 0, 'Width / 2', 'Height'), 'from': '-Wall Thickness / 2 - 50', 'to': 'Wall Thickness / 2 + 50', 'void': True}
def size(w, h): return [{'name': 'Width', 'kind': 'length', 'value': w}, {'name': 'Height', 'kind': 'length', 'value': h}]


def window(columns, rows, mat, f=70, b=40, reveal=120):
    """Frame, bars between columns x rows, one pane in each field. rows: shares of the height from below."""
    X = lambda i: '-Width / 2 + %d + %d * ((Width - %d) / %d + %d)' % (f, i, 2 * f + (columns - 1) * b, columns, b); Y = lambda k: '%d + %.4f * (Height - %d) + %d' % (f, sum(rows[:k]), 2 * f + (len(rows) - 1) * b, k * b)
    F = [void()] + [slab(q, reveal, reveal + 70, mat) for q in (('-Width / 2', 0, 'Width / 2', f), ('-Width / 2', 'Height - %d' % f, 'Width / 2', 'Height'), ('-Width / 2', f, '-Width / 2 + %d' % f, 'Height - %d' % f), ('Width / 2 - %d' % f, f, 'Width / 2', 'Height - %d' % f))]
    F += [slab((X(i) + ' - %d' % b, f, X(i), 'Height - %d' % f), reveal, reveal + 60, mat) for i in range(1, columns)]
    F += [slab((X(i), Y(k) + ' - %d' % b, X(i + 1) + (' - %d' % b), Y(k)), reveal + 5, reveal + 55, mat) for k in range(1, len(rows)) for i in range(columns)]
    return F + [slab((X(i), Y(k), X(i + 1) + ' - %d' % b, Y(k + 1) + ' - %d' % b), reveal + 25, reveal + 45, 'XX Glass, clear') for i in range(columns) for k in range(len(rows))]


def door(leaves, mat, panels=True, glazed=False, f=50, depth=30):
    F = [void()] + [slab(q, depth, depth + 80, mat) for q in (('-Width / 2', 0, '-Width / 2 + %d' % f, 'Height'), ('Width / 2 - %d' % f, 0, 'Width / 2', 'Height'), ('-Width / 2 + %d' % f, 'Height - %d' % f, 'Width / 2 - %d' % f, 'Height'))]
    X = lambda i: '-Width / 2 + %d + %d * (Width - %d) / %d' % (f, i, 2 * f, leaves)
    for i in range(leaves):
        a, c = X(i), X(i + 1); m = 100
        if glazed:
            F += [slab(q, depth + 10, depth + 55, mat) for q in ((a, 5, c, 700), (a, 700, a + ' + %d' % m, 'Height - %d' % f), (c + ' - %d' % m, 700, c, 'Height - %d' % f), (a + ' + %d' % m, 'Height - %d' % (f + m), c + ' - %d' % m, 'Height - %d' % f))]
            F.append(slab((a + ' + %d' % m, 700, c + ' - %d' % m, 'Height - %d' % (f + m)), depth + 25, depth + 40, 'XX Glass, clear')); continue
        F.append(slab((a, 5, c, 'Height - %d' % f), depth + 10, depth + 50, mat))
        if panels: F += [slab((a + ' + %d' % m, z0, c + ' - %d' % m, z1), n, k, mat) for z0, z1 in ((150, 800), (950, 'Height - %d' % (f + 120))) for n, k in ((depth, depth + 10), (depth + 50, depth + 60))]
    return F


def turned(profile, mat): return {'plane': 'xz', 'profile': [[str(a), str(b)] for a, b in profile], 'axis': [['0', '0'], ['0', '1000']], 'from': 0, 'to': 360, 'material': mat}


def families(s):
    W, D = 'XX Wood, painted white', 'XX Oak, dark'; T = lambda finish, *S: {'%d x %d, %s' % (w, h, finish): {'Width': w, 'Height': h} for w, h in S}
    for n, F, S in (('Window, casement, one leaf', window(1, [1], W), ((600, 1000), (800, 1200))), ('Window, casement, two leaves', window(2, [1], W), ((1000, 1600), (1200, 1800))), ('Window, casement, two leaves, transom light', window(2, [.7, .3], W), ((1000, 2000), (1200, 2200))),
                    ('Window, casement, two leaves, glazing bars', window(2, [1 / 3] * 3, W), ((1000, 1600), (1200, 1800))), ('Window, fixed', window(1, [1], W), ((600, 400), (1000, 1000)))):
        s.family(n, F, 'window', T('painted white', *S), operation='fixed', parameters=size(*S[0]))
    for n, F, S, m, op in (('Door, panelled, one leaf', door(1, W), ((900, 2100), (1000, 2200)), 'painted white', 'swing'), ('Door, panelled, two leaves', door(2, W), ((1400, 2300), (1600, 2400)), 'painted white', 'double-swing'), ('Door, flush', door(1, W, False), ((800, 2000), (900, 2100)), 'painted white', 'swing'),
                           ('Door, glazed, two leaves', door(2, W, glazed=True), ((1400, 2300), (1600, 2400)), 'painted white', 'double-swing'), ('Door, panelled, entrance', door(1, D, depth=120), ((1000, 2200), (1200, 2400)), 'oak', 'swing'), ('Opening, plain', [void()], ((1000, 2100), (1200, 2200)), None, 'swing')):
        s.family(n, F, 'door', T(m, *S) if m else {'%d x %d' % q: dict(zip(('Width', 'Height'), q)) for q in S}, operation=op, parameters=size(*S[0]))
    P = [{'name': 'Height', 'kind': 'length', 'value': 8000}, {'name': 'Crown', 'kind': 'length', 'value': 5000}]; K = lambda *S: {'%d high, %d crown' % (h, c): {'Height': h, 'Crown': c} for h, c in S}
    trunk = lambda top: turned(((0, -300), ('Height * 0.02', -300), ('Height * 0.015', 'Height * %s' % top), (0, 'Height * %s' % top)), 'XX Bark, brown')
    s.family('Tree, broadleaf', [trunk(.4), turned(((0, 'Height * 0.28'), ('Crown * 0.32', 'Height * 0.33'), ('Crown * 0.5', 'Height * 0.55'), ('Crown * 0.42', 'Height * 0.78'), ('Crown * 0.2', 'Height * 0.95'), (0, 'Height')), 'XX Leaves, green')], types=K((6000, 4000), (12000, 8000), (18000, 12000)), parameters=P)
    s.family('Tree, conifer', [trunk(.2), turned(((0, 'Height * 0.12'), ('Crown * 0.5', 'Height * 0.14'), ('Crown * 0.3', 'Height * 0.5'), (0, 'Height')), 'XX Needles, dark green')], types=K((8000, 3500), (15000, 5000), (22000, 7000)), parameters=P)


# ---------------------------------------------------------------- the start file
def workspace(name):
    """house.py and kit.py of the example with the levels of the start file; the materials get what trees need."""
    sys.dont_write_bytecode = True; sys.path.insert(0, str(HERE / 'bimcraft_ws')); import house
    house.LEVELS = LEVELS; house.NAME = name; house.MATERIALS = {**house.MATERIALS, 'XX Bark, brown': ('#5d5044', 0), 'XX Leaves, green': ('#5f7d3a', 0), 'XX Needles, dark green': ('#3f5a3c', 0)}; house.SOURCES = {'XX-S001': ('ref-REPLACE', 'unknown')}; import kit
    return kit


def lines(kit):
    c, mm, house = kit.cmd, kit.mm, kit.house; s = kit.Script(); s.lines = [c('new', {'name': house.NAME, 'language': 'en', 'discard_current': True})]
    s.add(c('units', {'length': 'm', 'decimals': 3, 'area': 'm2', 'volume': 'm3', 'slope': 'deg'})); s.add(c('room_area', {'at': 'finish'}))
    for k, z in LEVELS.items(): s.add(c('level', {'elevation': mm(z), 'name': 'XX_' + k}))
    for K, cats in ((kit.PARAMS, kit.CATS), (kit.TYPED, ['door', 'window'])):
        for n, k in K: s.add(c('parameter', {'name': n, 'kind': k, 'categories': cats, 'sets': {q: 'XX_Provenance' for q in cats}, **({'description': HELP[n]} if n in HELP else {}), 'group': '1 Fill in' if n in HAND[:4] else '2 Usually empty'}))
    for n, (col, t) in house.MATERIALS.items(): s.material(n, col, t)
    R, P, M = 'XX Render, white', 'XX Plaster, white', 'XX Masonry'
    for t in (300, 400, 500, 600):
        for m in (R, 'XX Sandstone, green-grey'): s.type('wall', 'XX Exterior wall, %d thick, %s' % (t, m[3:].lower()), [(m, .03, 'finish'), (M, t / 1000 - .05, 'structure'), (P, .02, 'finish')])
    for t in (100, 150, 200, 300): s.type('wall', 'XX Interior wall, %d thick, plaster, white' % t, [(P, .015, 'finish'), (M, t / 1000 - .03, 'structure'), (P, .015, 'finish')])
    s.type('wall', 'XX Garden wall, 300 thick, sandstone, green-grey', [('XX Sandstone, green-grey', .3, 'structure')])
    for w, T in (('Floor slab', (200, 270, 350)), ('Base slab', (300, 500))): [s.type('floor', 'XX %s, %d thick, masonry' % (w, t), [(M, t / 1000, 'structure')]) for t in T]
    for m in ('XX Parquet, oak', 'XX Tile, grey', 'XX Neutral, light'): s.type('floor', 'XX Floor finish, 15 thick, %s' % m[3:].lower(), [(m, .015, 'finish')])
    for m in ('XX Plaster, off-white', 'XX Neutral, light'): s.type('ceiling', 'XX Ceiling, 15 thick, %s' % m[3:].lower(), [(m, .015, 'finish')])
    for w in ('hipped', 'gable'): s.type('roof', 'XX Roof, %s, 180 thick, clay tile' % w, [('XX Clay tile, red-brown', .18, 'structure')])
    s.add(c('type', {'category': 'toposolid', 'name': 'XX Lawn, 100 thick', 'layers': [{'function': 'structure', 'material': 'XX Lawn', 'thickness': 100}]}))
    s.add(c('type', {'category': 'stair', 'name': 'XX Stair, straight, Oak', 'waist': 150, 'nosing': 0, 'material': 'XX Oak, natural', 'construction': 'monolithic'}))
    s.add(c('type', {'category': 'railing', 'name': 'XX Railing, iron bars, 950 high', 'height': 950, 'rails': [{'name': 'Handrail', 'shape': 'circle', 'width': 42, 'depth': 42, 'height': 950, 'material': 'XX Iron, black'}], 'posts': [{'name': 'Baluster', 'kind': 'baluster', 'shape': 'circle', 'width': 14, 'depth': 14, 'spacing': 120, 'material': 'XX Iron, black'}]}))
    families(s)
    import points                                                            # the same marker as in a scripted model; the lead enters the position later
    s.family('Origin marker', [kit.solid(kit.drum([(.001, 0), (.15, .3)], 12), 'XX Marker, yellow'), points.arrow(2, 'XX Marker, red'), points.arrow(2, 'XX Marker, green', 90), points.arrow(2, 'XX Marker, blue', up=True)])
    s.place('Origin marker', (0, 0), '00', 0, kit.prov('sit-site-point-000', 'reference point P0, origin', 1, 'placeholder', 'low', .5, 'the lead enters the position', 'XX-S001', lod=200, building='Site')); s.add(c('pin', {'ids': ['@k1']}))
    s.add(c('text', {'text': 'P0 = 0, 0, 0. Do not move.\nOuter corner of the house P1 = 10, 10', 'at': [500, -500], 'view': 'XX_00'}))
    all_ = [q + 's' for q in kit.CATS]; other = {k: v for k, v in house.SETS.items()}
    for v in other.values(): s.add(c('filter', {'name': 'Set ' + v, 'categories': all_, 'rules': [{'field': 'XX_WorkSet', 'op': 'equals', 'value': v}]}))
    for k in ('low', 'medium', 'high'): s.add(c('filter', {'name': 'Confidence ' + k, 'categories': all_, 'rules': [{'field': 'XX_Confidence', 'op': 'equals', 'value': k}]}))
    for n in ('Source', 'Method'): s.add(c('filter', {'name': 'No ' + n.lower(), 'categories': [q for q in all_ if q != 'rooms'], 'rules': [{'field': 'XX_' + n, 'op': 'has-no-value'}]}))
    red = lambda v: {'projection': {'fill': v}, 'cut': {'fill': v}}; view = lambda n, F: s.add(c('template', {'name': n, 'kind': '3d', 'controls': ['categories', 'filters'], 'filters': F}))
    view('Everything', []); view('Without furniture and garden', [{'filter': 'Set ' + other[k], 'hidden': True} for k in (22, 40, 41, 50)]); view('Inside', [{'filter': 'Set ' + other[k], 'hidden': True} for k in (10, 11, 40, 41, 50)])
    view('Confidence', [{'filter': 'Confidence ' + k, **red(v)} for k, v in (('low', '#d9603b'), ('medium', '#e8c04a'), ('high', '#5b9a5b'))]); view('Still to fill in', [{'filter': 'No source', **red('#d02020')}, {'filter': 'No method', **red('#e08020')}])
    E = lambda n, q, F, so, fi=None, g=False: s.add(c('schedule', {'name': n, 'category': q, 'fields': F, 'sort': so, 'grouped': g, **({'filters': fi} if fi else {})})); empty = lambda f: [{'field': f, 'op': 'has-no-value'}]
    E('XX Rooms', 'rooms', ['Number', 'Name', 'Level', 'Area', 'XX_Public', 'XX_Source', 'XX_Method'], ['Level', 'Number'])
    for q in ('doors', 'windows'): E('XX %s' % q.capitalize(), q, ['Family', 'Type', 'Width', 'Height', 'Level', 'XX_Source', 'XX_Method'], ['Level', 'Family', 'Type']); E('XX Count of %s' % q, q, ['Level', 'Family', 'Type', 'Count'], ['Level', 'Family', 'Type'], g=True)
    for q in ('walls', 'floors', 'ceilings', 'doors', 'windows', 'components', 'stairs', 'railings', 'roofs', 'rooms'): E('XX Check, no source, %s' % q, q, ['Level', 'XX_Source', 'XX_Method'] if q in ('rooms', 'stairs', 'railings') else ['Type', 'Level', 'XX_Source', 'XX_Method'], ['Level'], empty('XX_Source'))
    E('XX Check, types placed once', 'components', ['Family', 'Type', 'Count'], ['Family', 'Type'], g=True)
    for n, a, b, d in house.ELEVATIONS: s.add(c('elevation', {'name': n, 'start': kit.pts([a])[0], 'end': kit.pts([b])[0], 'depth': mm(d)}))
    for n, a, b, d in (('XX Section, along', (6, 14), (24, 14), 8), ('XX Section, across', (15, 6), (15, 22), 8)): s.add(c('section', {'name': n, 'start': kit.pts([a])[0], 'end': kit.pts([b])[0], 'depth': mm(d)}))
    s.add(c('graphics', {'view': '{3D}', 'template': 'Everything'}))
    return s.lines


def start(to, code, name):
    kit = workspace(name); L = [re.sub(r'(?<![A-Za-z0-9])XX(?![A-Za-z0-9])', code, q) for q in lines(kit)]; to.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='start-') as d:
        D = Path(d); go = lambda: ((D / 's.txt').write_text('\n'.join(L) + '\n', encoding='utf-8'), kit.run(['run', '--script', 's.txt', '--save', 's.bimc', '--save', 'start.bimt'], D))[1]
        L.append(kit.cmd('purge', {'dry_run': True})); r = go()              # the families and types of the program do not follow our names: only ours stay
        if r['code']: sys.exit(r['text'][-2500:])
        out = next(x['removed'] for x in reversed(r['replies']) if isinstance(x, dict) and 'removed' in x); L[-1] = kit.cmd('purge', {'keep': [{'kind': q['kind'], 'name': q['name']} for q in out if re.match(code + '[ _]', q['name'])]})
        alt = [int(k) for k, e in json.loads((D / 's.bimc').read_text(encoding='utf-8'))['elements'].items() if e['category'] == 'level' and not e['name'].startswith(code + '_')]
        if alt: L.append(kit.cmd('delete', {'ids': alt}))                    # the levels that every new project has
        r = go()
        if r['code']: sys.exit(r['text'][-2500:])
        w = [x['warning'] for x in r['replies'] if isinstance(x, dict) and x.get('warning')]; M = json.loads((D / 'start.bimt').read_text(encoding='utf-8')); shutil.copyfile(D / 'start.bimt', to / 'start.bimt')
    count = Counter(e['category'] for e in M['elements'].values()); print(to / 'start.bimt', '\n  levels %d, families %d, filters %d, view templates %d, schedules %d, elevations and sections %d, warnings %d' % (count['level'], len(M['families']), len(M['view_filters']), len(M['view_templates']), count['schedule'], count['elevation'] + count['section'], len(w)), w[:3])


# ---------------------------------------------------------------- the project workbook
def workbook(to, code, name):
    from openpyxl import Workbook; from openpyxl.worksheet.properties import PageSetupProperties
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    V = defaultdict(list); [V[r['List']].append(r['Value']) for r in csv.DictReader((REPO / 'tools/requirements/data/values.csv').open(encoding='utf-8-sig'), delimiter=';')]
    R = list(csv.DictReader((REPO / 'tools/requirements/data/codes.csv').open(encoding='utf-8-sig'), delimiter=';')); M = list(csv.DictReader((REPO / 'tools/materials/materials.csv').open(encoding='utf-8-sig'), delimiter=';'))
    lists = {'Method': V['Method'], 'Storey name': V['Storey name'], 'Yes or no': ['yes', 'no'], 'Public': ['public', 'not public', 'unknown'], 'Contents': ['as in the source', 'blank', 'estimated'], 'Front': ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west']}
    S = [  # sheet, what it is for, columns (heading, width, list), example rows
        ('Sources', 'One row per plan, photograph, text or data set. The lead gives the number.', (('Number', 11, None), ('Title', 34, None), ('Kind', 16, None), ('Date it shows', 14, None), ('Shows', 30, None), ('Can anyone see it?', 18, 'Public'), ('Where (page or link)', 34, None), ('File', 28, None), ('Rights', 16, None)), [(code + '-S001', 'Example: floor plan, ground floor', 'drawing', '1921', 'ground floor, main building', 'not public', '', '', 'unknown')]),
        ('Storeys', 'Height of the finished floor above the ground floor at the main entrance (= 0), in metres. The storey code is the name of the level in the start file.', (('Storey code', 12, None), ('Name', 22, 'Storey name'), ('Name on the plan', 22, None), ('Level number', 13, None), ('Finished floor (m)', 18, None), ('Clear height (m)', 16, None), ('Source', 12, None), ('Method', 32, 'Method')),
         [('u1', 'Basement', '', '-1', None, None, '', ''), ('00', 'Ground floor', '', '00', 0, None, '', ''), ('01', 'First floor', '', '01', None, None, '', ''), ('roof', '', 'eaves, no storey', 'n/a', None, None, '', ''), ('site', 'Grounds', '', 'n/a', None, None, '', '')]),
        ('Rooms', 'Rooms are numbered clockwise from the entrance. Room id = field Number in the program.', (('Room id', 13, None), ('Name', 24, None), ('Name on the plan', 24, None), ('Number on the door', 18, None), ('Open to visitors', 16, 'Yes or no'), ('Contents', 18, 'Contents'), ('Public source', 14, None), ('Source', 12, None), ('Open question', 34, None)), [('mai-00-001', '', '', 'n/a', '', '', '', '', '')]),
        ('Window axes', 'Per front, seen from outside, from left to right. Distances in metres from the left outer corner.', (('Front', 13, 'Front'), ('Storey code', 12, None), ('Axis number', 12, None), ('Axis from left corner (m)', 22, None), ('Width (m)', 11, None), ('Sill above floor (m)', 18, None), ('Head above floor (m)', 19, None), ('Mark', 9, None), ('Source', 12, None), ('Second source', 14, None), ('Difference (m)', 14, None)), []),
        ('Doors and windows', 'One row per type. Size = opening in the wall. Count first, then draw.', (('Mark', 9, None), ('Family', 38, None), ('Type (size in mm, finish)', 30, None), ('Width (m)', 11, None), ('Height (m)', 11, None), ('Reveal (m)', 11, None), ('Number counted', 15, None), ('Number drawn', 13, None), ('Places', 28, None), ('Photo', 14, None)), [('W01', 'Window, casement, two leaves', '1000 x 1600, painted white', 1.0, 1.6, .12, None, None, '', ''), ('D01', 'Door, panelled, one leaf', '900 x 2100, painted white', .9, 2.1, None, None, None, '', '')]),
        ('Types', 'Other things that repeat: columns, railings, lamps, ornaments, furniture, trees. First words: sheet Element words.', (('Family', 38, None), ('Type', 30, None), ('Element code', 13, None), ('Material', 26, None), ('Number counted', 15, None), ('Number drawn', 13, None), ('Places', 28, None), ('Photo', 14, None)), []),
        ('Materials', 'One row per material of the building. The colour comes from a photograph in daylight. Ids: sheet Material library.', (('Name', 28, None), ('Library id', 30, None), ('Colour (#rrggbb)', 16, None), ('Photo', 14, None), ('Where used', 34, None)), []),
        ('Joints', 'Which package owns which wall, slab, joint and lining.', (('Joint', 36, None), ('Owner (package)', 20, None), ('Other package', 20, None), ('Rule', 40, None)), [('Ground and exterior wall', 'site', 'building', 'ground runs 5 to 10 cm into the wall')]),
        ('Open questions', 'Differences between sources, things that are assumed, questions to the lead.', (('Date', 12, None), ('Where', 26, None), ('Question or difference', 46, None), ('Used in the model', 34, None), ('Source', 12, None), ('Answer', 34, None), ('Closed', 9, 'Yes or no')), [])]
    B = Workbook(); w = B.active; w.title = 'Read me'; head = PatternFill('solid', fgColor='2F4858'); grey = Font(italic=True, color='808080')
    for i, (t, bold) in enumerate([('Project workbook: %s' % name, True), ('For people who draw a building by hand. Rules: docs/modeling-guide.md, "Drawing by hand".', False), ('', False), *(('%s: %s' % q[:2], False) for q in S), ('', False), ('Rows in grey italics are examples: overwrite them. All lengths in metres. Not known: write "unknown", never 0.', False),
                                   ('Fields to fill in for the elements in BIMCraft (group "1 Fill in"): source, method, what is assumed; for rooms also open to visitors.', False), ('This file belongs in the work folder of the building. It is not published.', False)], 1): w.cell(i, 1, t).font = Font(bold=bold, size=14 if bold else 11); w.cell(i, 1).alignment = Alignment(wrap_text=True, vertical='top')
    w.column_dimensions['A'].width = 120; L = B.create_sheet('Lists'); at = {}
    for j, (k, v) in enumerate(lists.items(), 1):
        L.cell(1, j, k).font = Font(bold=True); L.column_dimensions[get_column_letter(j)].width = 36; at[k] = "Lists!$%s$2:$%s$%d" % (get_column_letter(j), get_column_letter(j), len(v) + 1)
        for i, x in enumerate(v, 2): L.cell(i, j, x).number_format = '@'

    def table(t, columns, rows, example=True):
        t.freeze_panes = 'A2' if t.max_row < 2 else t.freeze_panes
        for j, (h, width, lst) in enumerate(columns, 1):
            q = t.cell(1, j, h); q.font = Font(bold=True, color='FFFFFF'); q.fill = head; q.alignment = Alignment(wrap_text=True, vertical='center'); t.column_dimensions[get_column_letter(j)].width = width
            if lst: v = DataValidation(type='list', formula1='=' + at[lst], allow_blank=True); v.error = 'Choose a word of the list'; t.add_data_validation(v); v.add('%s2:%s500' % (get_column_letter(j), get_column_letter(j)))
            if example and '(m)' not in h and 'Number ' not in h:
                for i in range(2, 501): t.cell(i, j).number_format = '@'     # text: 00 and 01 must not become 0 and 1
        for i, r in enumerate(rows, 2):
            for j, x in enumerate(r, 1):
                if x not in (None, ''): t.cell(i, j, x).font = grey if example else Font()
        t.auto_filter.ref = 'A1:%s%d' % (get_column_letter(len(columns)), max(500 if example else len(rows) + 1, 2))
    for n, about, columns, rows in S: table(B.create_sheet(n), columns, rows)
    table(B.create_sheet('Element words'), (('Element code', 13, None), ('Use it for', 44, None), ('First word of the family', 46, None)), [(r['Id'], r['Use it for'], r['Element word']) for r in R], False)
    table(B.create_sheet('Material library'), (('Id', 34, None), ('Name', 44, None), ('German', 44, None), ('Usual colour', 13, None)), [(r['Id'], *(r.get(k) or '' for k in ('Name', 'German', 'Colour'))) for r in M], False)
    for row in w.iter_rows():
        for c in row: c.alignment = Alignment(wrap_text=True, vertical='top')
    for s in B:      # one page wide on paper, the head on every page
        s.page_setup.orientation = 'landscape'; s.page_setup.paperSize = 9; s.page_setup.fitToHeight = 0; s.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        if s is not w: s.print_title_rows = '1:1'
    B.move_sheet('Lists', offset=len(B.sheetnames)); to.mkdir(parents=True, exist_ok=True); B.save(to / 'project-workbook.xlsx'); print(to / 'project-workbook.xlsx', '\n  sheets:', ', '.join(B.sheetnames))


# ---------------------------------------------------------------- a drawn file becomes a package
SET = [(r'E02|E04\.[13]|E06\.2|E10|E11|E12|E13|E14|E20\.2|E21\.2|E22\.2', 10), (r'E07|E08|E09', 11), (r'E17|E18|E19', 21), (r'E24|E25|E26|E27|E28', 22), (r'E29|E30|E31|E32|E33|E34|E36\.2', 40), (r'E35|E36', 41), (r'E37', 50), (r'E40', 1), (r'E', 20)]
KIND = {'wall': 'wall', 'door': 'door', 'window': 'window', 'floor': 'slab', 'ceiling': 'ceiling', 'roof': 'roof', 'room': 'room', 'stair': 'stair', 'railing': 'railing', 'toposolid': 'ground', 'column': 'column', 'beam': 'beam', 'ramp': 'ramp'}


def take(building, file, package):
    ws = (Path(building) if Path(building).is_dir() else REPO / 'reconstructions' / building).resolve() / 'work/build/bimcraft_ws'
    if not (ws / 'kit.py').exists(): sys.exit('%s has no kit.py' % ws)
    if not re.fullmatch(r'[a-z][a-z0-9_]*', package): sys.exit('package %r: small letters, digits and _' % package)
    sys.dont_write_bytecode = True; sys.path.insert(0, str(ws)); import kit; import words
    house = kit.house; X = kit.PARAMS[0][0][:3]; code = X[:2]; text = Path(file).read_text(encoding='utf-8')
    if code != 'XX': text = re.sub(r'(?<![A-Za-z0-9])XX(?=[_ \-])', code, text)      # drawn from the general start file
    M = json.loads(text); lib = {v['guid']: v for v in M['library'].values()}; name = lambda g: (lib.get(g) or {}).get('name') or ''; key = {v['name']: v['guid'] for v in lib.values() if v['kind'] == 'parameter'}; E = [e for e in M['elements'].values() if e['category'] in kit.CATS]; [e.__setitem__('id', k) for k, e in M['elements'].items()]
    lost = [n for n, _ in kit.PARAMS if n not in key]
    if lost: sys.exit('%s was not begun from the start file: the fields %s are missing' % (file, ', '.join(lost)))
    REQ = json.loads((REPO / 'tools/requirements/requirements.json').read_text(encoding='utf-8'))['elements']; by = {e['guid']: e for e in E}; level = {e['guid']: e['name'].removeprefix(X) for e in M['elements'].values() if e['category'] == 'level'}
    P = lambda e, n: (e.get('params') or {}).get(key[X + n]); main = next(iter(house.BUILDINGS.values())); site = house.BUILDINGS.get('SITE', 'Site'); storeys = [k for k in house.LEVELS if k.lower() not in ('site', 'roof', 'rf')]; bad = defaultdict(list); used = Counter(P(e, 'RegistryId') for e in E); last = Counter(); new = 0
    twice = [k for k, n in used.items() if k and n > 1]
    if twice: sys.exit('ids used twice, for example after copying elements: %s. Empty the field %sRegistryId of the copy' % (', '.join(twice[:12]), X))
    for f in (kit.OUT).glob('*/*.bimc') if kit.OUT.exists() else ():       # numbers that other packages use are taken as well
        if f.stem == f.parent.name and f.stem != package: used.update(re.findall(re.escape(house.PRE) + r'[a-z0-9-]+-\d{3}\b', f.read_text(encoding='utf-8')))
    for k in used:
        if k and (m := re.fullmatch(r'(.+)-(\d{3})', k)): last[m[1]] = max(last[m[1]], int(m[2]))
    for e in sorted(E, key=lambda e: int(e['id'])):
        cat = e['category']; host = by.get(e.get('host')) or {}; fam = words.bare(name(e.get('family'))) if e.get('family') else (words.native(name(e.get('type')) or str(e.get('type') or '')) or (cat.capitalize(),))[0]; C = words.codes(fam, P(e, 'ElementCode')); label = '%s %s, %s' % (cat, e['id'], fam if cat != 'room' else e.get('number'))
        if words.bare(name(e.get('family'))) == 'Origin marker': continue
        if cat in ('door', 'window') and len(C) > 1: inner = 'interior' in (name(host.get('type')) or str(host.get('type') or '')).lower(); C = [c for c in C if c == {'door': 'E15.1' if inner else 'E11.1', 'window': 'E10.2' if inner else 'E10.1'}[cat]] or C
        n = next((v for p, v in SET if re.match(p, C[0])), 20) if C else {'room': 20, 'toposolid': 40, 'roof': 11, 'ceiling': 21}.get(cat, 20)
        if cat in ('door', 'window') and (h := P(host, 'WorkSet') if host else None): n = int(h[:2])
        elif cat == 'door' and not C and 'exterior' in (name(host.get('type')) or str(host.get('type') or '')).lower(): n = 10
        out = n in (1, 40, 41, 50); l = level.get(e.get('level') or host.get('level'), ''); st = 'site' if out or l.lower() == 'site' else storeys[-1] if l.lower() in ('roof', 'rf') else l; method = kit.LISTED.get(str(P(e, 'Method') or '').strip(), str(P(e, 'Method') or '').strip()); source = str(P(e, 'Source') or '')
        number = next((k for k in re.findall(r'\b[A-Z]{2,4}-S\d{3}\b', source) if k in house.SOURCES), None)
        if not number: bad['no source with a number of SOURCES in house.py'].append(label)
        if method not in kit.METHODS: bad['no method, or a word that is not in the list Method: "%s"' % (P(e, 'Method') or '')].append(label)
        if not st: bad['no level'].append(label)
        if cat != 'room' and not (words.word(n_ := name(e.get('family')) or name(e.get('type')) or str(e.get('type') or '')) or words.native(n_)) and cat not in ('toposolid',): bad['the family or type is not one of ours: rename it, first an element word'].append('%s, "%s"' % (label, n_))
        if cat == 'room' and P(e, 'Public') is None: bad['open to visitors not said (%sPublic)' % X].append(label)
        if cat == 'room' and not re.fullmatch(r'[a-z]{2,4}-(u\d|\d{2})-\d{3}', str(e.get('number') or '')): bad['Number is not a room id such as mai-00-001'].append(label)
        if bad: continue
        row = REQ.get(C[0].split('.')[0], {}) if C else {}; tol = P(e, 'Tol') or float(re.match(r'[\d.]+', str(row.get('tolerance') or '0.5'))[0] if re.match(r'[\d.]+', str(row.get('tolerance') or '')) else .5); order = ('low', 'medium', 'high'); best = min(order.index(kit.METHODS[method]), 2 if tol <= .1 else 1 if tol <= .3 else 0)
        kind = 'opening' if fam.startswith('Opening') else 'finish' if fam.startswith('Floor finish') else KIND.get(cat) or re.sub(r'[^a-z0-9]+', '-', fam.split(',')[0].lower()).strip('-')
        fill = dict(WorkSet=house.SETS[n], Building=site if out else main, Part='plain opening' if kind == 'opening' else fam.lower(), Confidence=order[best], Tol=tol, TolHeight=P(e, 'Tol') or tol, EvidenceDate=house.SOURCES[number][1], LOD=int(re.match(r'\d{3}', str(row.get('level') or '200'))[0]), Basis='drawn by hand', Public=True, Method=method)
        if method in ('lidar', 'measured-vector', 'measured', 'scaled-drawing', 'photo-scaled'): fill['Assumed'] = 'none'
        elif method == 'placeholder': fill['Assumed'] = 'shape'
        elif not P(e, 'Assumed'): bad['what is assumed is not said (method "%s")' % P(e, 'Method')].append(label); continue
        if not P(e, 'RegistryId'): b = '%s%s-%s-%s' % (house.PRE, 'sit' if out else 'mai', st, kind); last[b] += 1; new += 1; fill['RegistryId'] = '%s-%03d' % (b, last[b])
        q = e.setdefault('params', {})
        for k, v in fill.items():
            if q.get(key[X + k]) in (None, '') or k == 'Method': q[key[X + k]] = v
    if bad: sys.exit('Not taken over, nothing was written. A person must fill in:\n' + '\n'.join('  %s: %d elements: %s' % (k, len(v), '; '.join(v[:10]) + (' ...' if len(v) > 10 else '')) for k, v in bad.items()))
    for i, e in enumerate((e for e in E if e['category'] == 'toposolid'), 1): e['name'] = '%s, %d' % (name(e['type']) or e['type'], i)      # filters know the ground by its name only
    for e in M['elements'].values(): e.pop('id')                             # only for the lists above: in the file the id is the key
    marker = [k for k, e in M['elements'].items() if e['category'] == 'component' and words.bare(name(e.get('family'))) == 'Origin marker']; T = json.dumps(M, ensure_ascii=False, separators=(',', ':')); next_ = Path(file).with_name(Path(file).stem + '_with-ids.bimc'); next_.write_text(T, encoding='utf-8')
    for k in marker: del M['elements'][k]                                   # the package `points` brings its own
    D = kit.OUT / package; D.mkdir(parents=True, exist_ok=True); (D / (package + '.bimc')).write_text(json.dumps(M, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    hexa = lambda c: c if isinstance(c, str) else '#%02x%02x%02x' % tuple(c[:3]); L = [kit.cmd('material', {'name': n, 'color': hexa(m['color']), 'transparency': m.get('transparency') or 0}) for n, m in M['materials'].items() if n.startswith(code + ' ') and m.get('color')]
    for g in sorted({e['type'] for e in M['elements'].values() if e['category'] == 'toposolid' and e.get('type')}):      # the join makes the types of the ground itself; the export knows no material of the ground: a view filter gives the colour
        n = name(g) or g; T = M['types']['toposolid'][n]['layers']; m = next((name(q.get('material')) or q.get('material') for q in T if q.get('material')), None); L.append(kit.cmd('type', {'category': 'toposolid', 'name': n, 'layers': [{**q, 'material': name(q.get('material')) or q.get('material')} for q in T]}))
        L += [kit.cmd('filter', {'name': 'Ground ' + n, 'categories': ['toposolids'], 'rules': [{'field': 'Name', 'op': 'begins-with', 'value': n + ', '}]}), kit.cmd('graphics', {'view': '{3D}', 'filters': [{'filter': 'Ground ' + n, 'projection': {'fill': hexa(M['materials'][m]['color'])}, 'cut': {'fill': hexa(M['materials'][m]['color'])}}]})] if m in M['materials'] else []
    (D / (package + '.txt')).write_text('\n'.join(L) + '\n', encoding='utf-8'); print('%d elements, %d new ids\n  package: %s\n  go on drawing in: %s' % (len(E) - len(marker), new, D / (package + '.bimc'), next_))
    if package not in house.PARTS: print('  add %r to PARTS in house.py, then: py join.py' % package)


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr): stream.reconfigure(encoding='utf-8', errors='replace')
    if sys.argv[1:2] == ['take']:
        if len(sys.argv) != 5: sys.exit(__doc__)
        take(*sys.argv[2:])
    else:
        a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('--code', default='XX'); a.add_argument('--name', default='New building'); a.add_argument('--to', type=Path, default=HERE / 'start'); a.add_argument('--workbook', action='store_true'); a = a.parse_args()
        if not re.fullmatch(r'[A-Z]{2}', a.code): sys.exit('--code: exactly two capital letters')
        workbook(a.to.resolve(), a.code, a.name)
        if not a.workbook: start(a.to.resolve(), a.code, a.name)
