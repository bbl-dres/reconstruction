"""Information requirements and their checks, on a small invented house. Needs the packages of requirements-bim.txt."""
from pathlib import Path
import contextlib, copy, io, json, math, struct, subprocess, sys, tempfile, unittest, unittest.mock

ROOT = Path(__file__).resolve().parents[1]; REQ = ROOT / 'tools' / 'requirements'
sys.path[:0] = [str(p) for p in (REQ / 'next', REQ, ROOT / 'tools' / 'model-checks', ROOT / 'tools' / 'model-pipeline') if p.exists()]
import build, geodesy
from requirements_check import check
from requirements_data import load

P = {'P1': ((10, 10, 0), (2645003.660, 1220013.660)), 'P2': ((50, 10, 0), (2645038.301, 1220033.660)), 'P3': ((50, 34, 0), (2645026.301, 1220054.445))}      # worked example of the survey review


# ---------------------------------------------------------------- the house: 40 × 24 m, walls 0.80 m, one storey of 4.00 m, flat roof
def grid(xs, ys, z0, z1, holes=()):
    """Closed body over a grid in x and y; holes are cells (i, j) that are left out. Returns triangles, faces outwards."""
    solid = lambda i, j: 0 <= i < len(xs) - 1 and 0 <= j < len(ys) - 1 and (i, j) not in holes; out = []
    quad = lambda a, b, c, d: out.extend([(a, b, c), (a, c, d)])
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            if not solid(i, j): continue
            a, b, c, d = xs[i], xs[i + 1], ys[j], ys[j + 1]; quad((a, c, z1), (b, c, z1), (b, d, z1), (a, d, z1)); quad((a, c, z0), (a, d, z0), (b, d, z0), (b, c, z0))
            if not solid(i - 1, j): quad((a, c, z0), (a, c, z1), (a, d, z1), (a, d, z0))
            if not solid(i + 1, j): quad((b, c, z0), (b, d, z0), (b, d, z1), (b, c, z1))
            if not solid(i, j - 1): quad((a, c, z0), (b, c, z0), (b, c, z1), (a, c, z1))
            if not solid(i, j + 1): quad((a, d, z0), (a, d, z1), (b, d, z1), (b, d, z0))
    return out


def upright(tri, y0=0): return [tuple((x, y0 - z, y) for x, y, z in t) for t in tri]      # grid in x and height, thickness into the wall


def house(folder):
    """Writes house.glb and returns the BIM data. Model axes x, y, z up; the file is glTF with y up."""
    bodies, elements, families, types = [], [], {}, {}
    def add(name, code, tri, at, material=0, storey='eg', **props):
        c = load().codes[code]; i = f'example-house-mai-{storey}-{name}'; kind = c['category'][0]; tid = f'type-{kind}-{name}'; q = [[(x - at[0], z - at[2], -(y - at[1])) for x, y, z in t] for t in tri]; bodies.append((i, q, (at[0], at[2], -at[1]), material)); env = props.pop('environment', 'boundary' if code[:3] in ('E02', 'E07') else 'exterior'); refs = props.pop('storeyRefs', []); rooms = props.pop('roomIds', [])
        p = [v for t in tri for v in t]; lo, hi = ([f(v[k] for v in p) for k in range(3)] for f in (min, max)); m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, at[0], at[2], -at[1], 1]
        elements.append(dict(id=i, name=name.replace('-', ' ').capitalize(), category=kind, typeId=tid, rootMatrix=m, components=[dict(id=i + '--0', localMatrix=[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], slot=0)], primaryStorey=storey, storeyRefs=refs, roomIds=rooms, environment=env, ifcClass=c['ifcClass'], predefinedType=c['predefinedType'][0],
                             bounds=[[lo[0], lo[2], -hi[1]], [hi[0], hi[2], -lo[1]]], quantities={}, membership='reviewed', evidence=dict(basis='authored', confidence='high', source='EX-S001', geometry='Invented'),
                             properties=dict(elementCode=code, buildingPart='MAI', method='Drawn dimensions', toleranceHorizontalM=.05, toleranceVerticalM=.05, levelOfDetail='300', material='Lime plaster', assumed='none', evidenceDate='2024', **props)))
        families[kind] = dict(id='family-' + kind, name=c['elementWord'][0], category=kind); types[tid] = dict(id=tid, familyId='family-' + kind, name={'window': '2000 × 1200, clear glass', 'door': '1000 × 2100, oak'}.get(name, name.capitalize()), revision=1, prototypeElementId=i, simplification='None')
    w = .8; wall = dict(thickness=w, height=4.)
    add('wall-s', 'E02.1', upright(grid([10, 20, 22, 30, 31, 50], [0, .9, 2.1, 4], -w, 0, {(1, 1), (3, 0), (3, 1)}), 10), (10, 10, 0), **wall)      # window 2.00 × 1.20, door 1.00 × 2.10
    add('wall-n', 'E02.1', grid([10, 50], [34 - w, 34], 0, 4), (10, 34 - w, 0), **wall)
    add('wall-w', 'E02.1', grid([10, 10 + w], [10 + w, 34 - w], 0, 4), (10, 10 + w, 0), **wall); add('wall-e', 'E02.1', grid([50 - w, 50], [10 + w, 34 - w], 0, 4), (50 - w, 10 + w, 0), **wall)
    add('slab', 'E06.1', grid([10, 50], [10, 34], -.3, -.02), (10, 10, -.3), thickness=.28, environment='boundary'); add('floor', 'E17.1', grid([10 + w, 50 - w], [10 + w, 34 - w], -.02, 0), (10 + w, 10 + w, 0), environment='interior', roomIds=['mai-00-001'])
    add('ceiling', 'E18.1', grid([10 + w, 50 - w], [10 + w, 34 - w], 3.6, 3.7), (10 + w, 10 + w, 3.6), environment='interior', roomIds=['mai-00-001']); add('roof', 'E07.1', grid([10, 50], [10, 34], 4, 4.3), (10, 10, 4), storey='og', pitchAngle=0)
    add('window', 'E10.1', grid([20, 22], [10.3, 10.35], .9, 2.1), (20, 10.3, .9), 1, environment='boundary', overallWidth=2., overallHeight=1.2, sillHeight=.9, roomIds=['mai-00-001']); add('door', 'E11.1', grid([30, 31], [10.3, 10.36], 0, 2.1), (30, 10.3, 0), environment='boundary', overallWidth=1., overallHeight=2.1, operationType='SINGLE_SWING_LEFT', roomIds=['mai-00-001'])
    add('stair', 'E20.1', grid([12, 17], [30, 31.2], 0, 4), (12, 30, 0), environment='interior', storeyRefs=['og'], numberOfRisers=20, riserHeight=.2, treadLength=.27, stairWidth=1.2)
    data, views, access, meshes, nodes = bytearray(), [], [], [], []
    for i, tri, at, mat in bodies:
        v = [c for t in tri for p in t for c in p]; views.append(dict(buffer=0, byteOffset=len(data), byteLength=4 * len(v))); data += struct.pack(f'<{len(v)}f', *v)
        access.append(dict(bufferView=len(views) - 1, componentType=5126, count=len(v) // 3, type='VEC3', min=[min(v[k::3]) for k in range(3)], max=[max(v[k::3]) for k in range(3)])); meshes.append(dict(primitives=[dict(attributes=dict(POSITION=len(access) - 1), material=mat)])); nodes.append(dict(mesh=len(meshes) - 1, translation=list(at), extras=dict(viewer_id=i + '--0')))
    doc = json.dumps(dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=list(range(len(nodes))))], nodes=nodes, meshes=meshes, materials=[dict(name='Plaster', pbrMetallicRoughness=dict(baseColorFactor=[.9, .9, .85, 1])), dict(name='Glass clear', pbrMetallicRoughness=dict(baseColorFactor=[.8, .9, 1, .3]))], buffers=[dict(byteLength=len(data))], bufferViews=views, accessors=access)).encode(); doc += b' ' * (-len(doc) % 4)
    (folder / 'house.glb').write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(doc) + len(data)) + struct.pack('<II', len(doc), 0x4e4f534a) + doc + struct.pack('<II', len(data), 0x004e4942) + data)
    openings = [dict(id='opening-' + n, hostId='example-house-mai-eg-wall-s', fillingId='example-house-mai-eg-' + n, profile=[[0, 0], [b, 0], [b, h], [0, h]], rootMatrix=[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, z, -10, 1], depth=w, source='EX-S001') for n, x, z, b, h in (('window', 20, .9, 2., 1.2), ('door', 30, 0, 1., 2.1))]
    for o in openings: next(e for e in elements if e['id'] == o['fillingId'])['openingId'] = o['id']
    points = [dict(id='P0', role='origin', model=[0, 0, 0])] + [dict(id=k, role='check' if k == 'P3' else 'frame', place='Corner ' + k, model=list(m), measured=[e[0] - .01, e[1] + .02], source='EX-S003') for k, (m, e) in P.items()]
    bim = dict(schemaVersion=1, modelId='example-house-v001', projectId='example-house', projectNamespace='b2ed4189-5941-542d-9227-9b4b3c9a7688', sourceSha256='1' * 64, units='m', coordinateSystem='glTF-Y-up', conversionTolerance=.001,
               project=dict(title='Example house', stateShown='2026', crs='EPSG:2056', verticalDatum='LN02', originE=2645000., originN=1220000., originH=540., rotationDeg=30., requirementsVersion=load().version, uses=['Base'], releaseDate='2026-12-31', licence='unknown', positionToleranceHorizontalM=.2, positionToleranceVerticalM=.2, positionSource='EX-S003, 2025-11',
                            heritageEntries=[dict(list='Example inventory', category='1', authority='Example office', date='1987', covers='MAI exterior')]),
               buildings=[dict(id='MAI', name='Main house', egid='n/a', address='Example street 1', postalCode='0000', town='Example town', yearOfConstruction='1903–1905', isLandmarked=True, legalProtection='inventory only')], storeys=[dict(id='eg', name='Ground floor', originalName='Erdgeschoss', elevation=0., provisional=False, levelNumber='00', buildingId='MAI'), dict(id='og', name='Attic', elevation=4., provisional=False, levelNumber='01', buildingId='MAI')],
               rooms=[dict(id='mai-00-001', storeyId='eg', buildingId='MAI', number='n/a', name='Hall', originalName='Saal', kind='room', public=True, contents='as in the source', netFloorArea=860.16, sourceArea=860., clearHeight=3.6, ceilingShape='flat', polygon=[[10.8, 10.8], [49.2, 10.8], [49.2, 33.2], [10.8, 33.2]], sides=['wall'] * 4)],
               families=list(families.values()), types=list(types.values()), elements=elements, openings=openings, referencePoints=points, removedIds=[], unresolvedComponents=[], coverage=[dict(category=k, status='complete-modeled-category', scope='Invented house') for k in families], caveats=['3D model of an invented building; not a survey'])
    (folder / 'bim.json').write_text(json.dumps(bim, ensure_ascii=False), encoding='utf-8'); return bim


def found(bim, **k): return {r['id']: r['findings'] for r in check(bim, **k)[0] if r['findings']}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.tmp = tempfile.TemporaryDirectory(); cls.folder = Path(cls.tmp.name); cls.bim = house(cls.folder)

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def element(self, bim, name): return next(e for e in bim['elements'] if e['id'].endswith(name))


class Requirements(Base):
    def test_self_check_and_written_files(self):
        T = build.read_csv(); self.assertEqual(build.self_check(T), []); self.assertEqual(build.JSON.read_text(encoding='utf-8'), build.dump(build.to_json(T)), 'run tools/requirements/build.py')
        self.assertEqual(build.content_hash(build.read_book(build.BOOK)[0]), build.content_hash(T), 'run tools/requirements/build.py')

    def test_self_check_finds_mistakes(self):
        T = build.read_csv(); at = lambda t, i: next(r for r in t['Attributes'] if r['Id'] == i)
        cases = {'id used twice': lambda t: t['Attributes'].append(dict(at(t, 'A12'))), 'was withdrawn': lambda t: t['Attributes'].insert(0, {**at(t, 'A12'), 'Id': 'A23'}), 'does not exist': lambda t: at(t, 'A58').update({'Applies to': 'E02 E77'}), 'is not in Values': lambda t: at(t, 'A44').update(Allowed='list Nothing'),
                 'does not fit the type': lambda t: at(t, 'A62').update(Example='wide'), 'does not have the right format': lambda t: at(t, 'A73').update(Example='Saal 1'), 'is not in bim-registry': lambda t: at(t, 'A62').update(Key='elements[].width'), 'attribute is not in IFC4': lambda t: at(t, 'A12').update({'IFC name': 'Title'}),
                 'not in the standard set': lambda t: at(t, 'A66').update({'IFC name': 'NumberOfRisers'}), 'not stricter than Base': lambda t: at(t, 'A62').update(Cost='E'), 'is not a predefined type': lambda t: t['Codes'][2].update({'Predefined type': 'THICKWALL'}), 'may not begin with "="': lambda t: at(t, 'A12').update(Rule='=1+1')}
        for text, change in cases.items():
            t = copy.deepcopy(T); change(t)
            with self.subTest(text): self.assertTrue(any(text in x for x in build.self_check(t)), build.self_check(t)[:3])

    def run_tool(self, name, *args): return subprocess.run([sys.executable, str(REQ / name), *map(str, args)], capture_output=True, text=True, encoding='utf-8')

    def test_round_trip_through_excel(self):
        from openpyxl import load_workbook
        data, book, out = self.folder / 'data', self.folder / 'book.xlsx', self.folder / 'req.json'; data.mkdir(); T = build.read_csv(); build.write_csv(T, data); common = ('--data', data, '--book', book, '--json', out)
        self.assertEqual({p.name: p.read_bytes() for p in data.iterdir()}, {p.name: p.read_bytes().replace(b'\r\n', b'\n') for p in build.DATA.glob('*.csv')})
        r = self.run_tool('build.py', *common); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertEqual(build.difference(T, build.read_book(book)[0]), [])
        w = load_workbook(book); s = w['Attributes']; row = next(r for r in s.iter_rows(min_row=2) if r[0].value == 'A12'); row[5].value = 'Changed in Excel'; w['Elements']['L2'].value = .25; w.save(book)
        r = self.run_tool('build.py', *common); self.assertEqual(r.returncode, 1); self.assertIn('holds edits', r.stdout); self.assertIn('Changed in Excel', r.stdout)
        r = self.run_tool('from_xlsx.py', book, '--data', data); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('2 differences', r.stdout); new = build.read_csv(data)
        self.assertEqual(sorted(x.split(',')[0] for x in build.difference(T, new)), ['Attributes A12', 'Elements E01']); self.assertEqual(self.run_tool('build.py', *common).returncode, 0); self.assertIn('Changed in Excel', out.read_text(encoding='utf-8'))
        self.assertEqual(self.run_tool('build.py', '--check', *common).returncode, 0)


class Checks(Base):
    def test_the_house_passes(self): self.assertEqual(found(self.bim), {})

    def test_internal_or_external_fits_the_code(self):
        bim = copy.deepcopy(self.bim); next(e for e in bim['elements'] if e['id'].endswith('-window'))['environment'] = 'interior'; self.assertEqual(list(found(bim)), ['R82'])

    def test_every_code_has_a_side_or_a_reason_for_none(self):
        from requirements_check import EITHER, ENVIRONMENT
        req = load(); names = set(req.codes) - {c for c in req.codes if req.codes[c]['category'] == ['reference-point']}; self.assertEqual([c for c in sorted(names) if (c in ENVIRONMENT or c.split('.')[0] in ENVIRONMENT) == req.covers(EITHER, c)], [])

    def test_source_none(self):
        import jsonschema; v = jsonschema.Draft202012Validator(json.loads(build.SCHEMA.read_text(encoding='utf-8')))
        for method, ok in (('Inferred', True), ('Placeholder', True), ('Drawn dimensions', False), ('Transferred from a similar part', False)):
            b = copy.deepcopy(self.bim); d = self.element(b, 'door'); d['evidence'].update(source='none', basis='inferred', confidence='low'); d['properties'].update(method=method, assumed='shape')
            with self.subTest(method): self.assertEqual('R03' not in found(b), ok); self.assertEqual(v.is_valid(b), ok)

    def test_accepted_deviations(self):
        b = copy.deepcopy(self.bim); b['rooms'][0]['sourceArea'] = 700.; self.element(b, 'window')['environment'] = 'interior'; entry = dict(rule='R10', ids='mai-00-001', reason='The plan is older than the wall', source='EX-S001'); say = b['project']['acceptedDeviations'] = [entry]
        rows = {r['id']: r for r in check(b)[0]}; self.assertEqual((rows['R10']['findings'], len(rows['R10']['accepted'])), ([], 1)); self.assertEqual(rows['R10']['accepted'][0]['reason'], entry['reason']); self.assertEqual(list(found(b)), ['R50', 'R82']); say.append(dict(entry, rule='R50', ids='eg'))
        say.append(dict(rule='R82', ids=['all'], reason='Inner window', source='EX-D001')); self.assertEqual(found(b), {})
        b['rooms'][0]['sourceArea'] = 860.; self.assertEqual(found(b).keys(), {'R83'}); self.assertEqual(len(found(b)['R83']), 2)                                    # nothing left to accept
        for bad in (dict(entry, reason=''), dict(entry, rule='R99'), dict(entry, rule='R01'), dict(entry, source='by eye'), dict(entry, ids=['mai-00-001', 'mai-00-999'])):
            b['rooms'][0]['sourceArea'] = 700.; say[0] = bad
            with self.subTest(str(bad)): self.assertIn('R83', found(b))
        self.element(b, 'door')['properties'].pop('overallWidth'); say[0] = dict(entry, rule='R01', ids=['all']); self.assertIn('R01', found(b))      # an error stays an error
        say[:] = [dict(entry, rule='R51', ids=['all'])]; self.assertNotIn('R83', found(b))                               # tested by another script

    def test_twelve_planted_faults(self):
        def change(name, path_, v):
            def f(b):
                o = self.element(b, name)
                for k in path_[:-1]: o = o[k]
                o[path_[-1]] = v
            return f
        faults = {'invented door type': ('R03', change('door', ['properties', 'operationType'], 'SWING_THROUGH')), 'width -5': ('R02', change('door', ['properties', 'overallWidth'], -5)), 'width as text': ('R02', change('door', ['properties', 'overallWidth'], '1.00 m')), 'status not in the list': ('R03', change('door', ['properties', 'status'], 'OLD')),
                  'door code on a wall': ('R06', change('wall-n', ['properties', 'elementCode'], 'E11.1')), 'unknown storey': ('R05', change('door', ['primaryStorey'], 'ug9')), 'unknown room': ('R05', change('door', ['roomIds'], ['mai-00-999'])), 'unknown building part': ('R05', change('door', ['properties', 'buildingPart'], 'XYZ')),
                  'invented area kind': ('R03', lambda b: b['rooms'][0].update(areaType='HNF 99')), 'source "none"': ('R03', change('door', ['evidence', 'source'], 'none')), 'room id twice': ('R04', lambda b: b['rooms'].append(copy.deepcopy(b['rooms'][0]))), 'high with unknown tolerance': ('R08', change('door', ['properties', 'toleranceHorizontalM'], 'unknown'))}
        self.assertEqual(len(faults), 12)
        for name, (rule, plant) in faults.items():
            b = copy.deepcopy(self.bim); plant(b)
            with self.subTest(name): self.assertIn(rule, found(b))

    def test_other_rules(self):
        cases = {'R01': lambda b: self.element(b, 'door')['properties'].pop('overallWidth'), 'R09': lambda b: b['rooms'][0].update(netFloorArea=700), 'R10': lambda b: b['rooms'][0].update(sourceArea=700.), 'R11': lambda b: self.element(b, 'stair')['properties'].update(riserHeight=.18), 'R12': lambda b: b['rooms'][0].update(clearHeight=4.2), 'R13': lambda b: b['openings'].pop(),
                 'R16': lambda b: b['rooms'][0].update(public=False), 'R17': lambda b: self.element(b, 'door')['properties'].update(condition='good (scale: good / poor)', conditionDate='2025-01-01', heritageSource='EX-S001'), 'R30': lambda b: b['project'].update(requirementsVersion='0.3.0'), 'R40': lambda b: b['referencePoints'].pop(), 'R41': lambda b: b['project'].update(crs='local'),
                 'R45': lambda b: b['storeys'][1].update(elevation=1.), 'R47': lambda b: self.element(b, 'window').update(primaryStorey='og'), 'R48': lambda b: b['rooms'][0]['polygon'].insert(1, b['rooms'][0]['polygon'].pop(2)), 'R57': lambda b: b['openings'][0]['rootMatrix'].__setitem__(12, 60), 'R61': lambda b: self.element(b, 'door')['properties'].update(constructionPeriod='2030', heritageSource='EX-S001'),
                 'R62': lambda b: self.element(b, 'door')['properties'].update(evidenceDate='1950'), 'R63': lambda b: self.element(b, 'door')['properties'].update(constructionPeriod='1903'), 'R64': lambda b: b['project'].update(heritageEntries='unknown'), 'R67': lambda b: self.element(b, 'door')['properties'].update(assumed='none, shape'), 'R76': lambda b: b['types'].append(dict(b['types'][0], id='type-x')), 'R77': lambda b: b['storeys'].append(dict(b['storeys'][0], id='zg', levelNumber='02', elevation=8.))}
        for rule, plant in cases.items():
            b = copy.deepcopy(self.bim); plant(b)
            with self.subTest(rule): self.assertIn(rule, found(b))
        old = copy.deepcopy(self.bim); b = copy.deepcopy(self.bim); b['elements'].pop(); self.assertIn('R07', found(b, previous=old))

    def test_names(self):
        rename = lambda kind, i, name: lambda b: next(x for x in b[kind] if x['id'].endswith(i)).update(name=name)
        cases = {'R92': (rename('families', 'window', 'Casement'), rename('families', 'window', 'Window, casement')), 'R93': (rename('types', 'door-door', 'Oak'), rename('types', 'door-door', '1000 × 2100 × 60, oak')), 'R94': (rename('families', 'stair', 'Stair, north'), rename('families', 'stair', 'Stair, winding')),
                 'R95': (rename('storeys', 'og', 'Dach'), rename('storeys', 'og', 'First floor, gallery')), 'R97': (rename('types', 'door-door', '1 × 2, oak'), rename('types', 'door-door', '1030 × 2100, oak')), 'R98': (rename('types', 'door-door', '1000 × 2100: oak'), rename('types', 'roof-roof', '300 thick, copper'))}
        for rule, (bad, good) in cases.items():
            b, g = copy.deepcopy(self.bim), copy.deepcopy(self.bim); bad(b); good(g)
            with self.subTest(rule): self.assertIn(rule, found(b)); self.assertEqual(found(g), {})
        for name in ('Standard', 'Door, component', 'Type 1', 'Variant 2'):
            b = copy.deepcopy(self.bim); self.element(b, 'door')['name'] = name
            with self.subTest(name): self.assertIn('R94', found(b))
        severity = {r['id']: r['severity'] for r in check(self.bim)[0]}; self.assertEqual([severity[x] for x in ('R92', 'R93', 'R94', 'R95', 'R97', 'R98')], ['error'] * 6)

    def test_old_source_with_a_decision(self):
        for given, hit in (({}, True), ({'decisionIds': 'EX-D001'}, False), ({'assumed': 'existence'}, False)):
            b = copy.deepcopy(self.bim); self.element(b, 'door')['properties'].update(evidenceDate='1950', **given)
            with self.subTest(given): self.assertEqual('R62' in found(b), hit)

    def test_room_on_a_floor_of_its_own(self):
        b = copy.deepcopy(self.bim); r = b['rooms'][0]; e = self.element(b, 'door'); e['roomIds'] = [r['id']]
        for k in (0, 1): e['bounds'][k][1] -= 1.5
        self.assertIn('R47', found(b)); r['floorZ'] = -1.5; self.assertNotIn('R47', found(b)); r.update(clearHeight=5.2); self.assertNotIn('R12', found(b)); r.update(clearHeight=5.6); self.assertIn('R12', found(b))

    def test_closed_room(self):
        def closed(**k): b = copy.deepcopy(self.bim); b['rooms'][0].update(dict(public=False, name='Not public', number='n/a', originalName='n/a', contents='blank'), **k); return b
        self.assertEqual(found(closed()), {}); self.assertIn('R16', found(closed(name='Room, use not known', contents='estimated')))
        for bad in (dict(name='Vault'), dict(name='Room, use not known'), dict(contents='as in the source'), dict(number='12'), dict(originalName='Tresorraum'), dict(otherNames='Archive'), dict(areaType='HNF 5.8')):
            with self.subTest(str(bad)): self.assertIn('R16', found(closed(**bad)))
        lamp = lambda b: (self.element(b, 'floor')['properties'].update(elementCode='E26.1'), b)[1]; self.assertIn('R16', found(lamp(closed())))
        public = dict(name='Library', originalName='Bibliothek', number='12', contents='as in the source', publicSource='EX-S014'); b = lamp(closed(**public)); self.assertNotIn('R16', found(b)); self.assertIn('R03', found(closed(**{**public, 'publicSource': 'a book'})))
        # the source must be marked as public in the private source list
        rows = lambda status: {r['id']: r for r in check(b, sources=dict(assets=[dict(aliases=['EX-S014'], **({'availability': dict(status=status, where='website')} if status else {}))]))[0]}['R104']
        self.assertTrue({r['id']: r for r in check(b)[0]}['R104']['notTested']); self.assertEqual(rows('public')['findings'], []); self.assertTrue(rows('not public')['findings']); self.assertTrue(rows(None)['findings'])

    def test_estimated_room(self):
        b = copy.deepcopy(self.bim); b['rooms'][0]['contents'] = 'estimated'; self.assertEqual(len(found(b)['R105']), 2)
        for n in ('floor', 'ceiling'): e = self.element(b, n); e['properties']['method'] = 'Inferred'; e['evidence'].update(basis='inferred', confidence='low')
        self.assertNotIn('R105', found(b))

    def test_wall_through_two_storeys(self):
        b = copy.deepcopy(self.bim); w = self.element(b, 'wall-s'); w['bounds'][1][1] = 4.4; self.assertNotIn('R106', found(b))      # the upper floor lies at 4.00
        w['bounds'][1][1] = 7.; self.assertEqual(len(found(b)['R106']), 1)

    def test_word_list(self):
        from requirements_check import security_hits
        def hits(text): b = copy.deepcopy(self.bim); self.element(b, 'door')['name'] = text; return found(b).get('R103', [])
        for text in ('CCTV camera', 'Überwachungskamera', 'ueberwachungs-kamera-3', 'Caméra de surveillance', 'Telecamera', 'Bewegungsmelder', 'MotionDetector', 'Salle de contrôle', 'Wachlokal', 'Guard room', 'Tresorraum', 'Strongroom', 'Cassaforte', 'Sicherheitstür', 'einbruchhemmend', 'Kulturgüterschutzraum', 'Security gate', 'IfcSensor', "Contrôle d'accès", 'Porta blindata', 'Hidden room'):
            with self.subTest(text): self.assertTrue(hits(text))
        for text in ('Fire guard, brass', 'Snow guard', 'Guard rail', 'Gardekorps', 'Garde-corps', 'Camera da letto', 'La camera grande', 'Vault, barrel', 'Blindes Fenster', 'Laser scan of 2023', 'Garderobe', 'Wardrobe', 'Reserved seat', 'GUARDRAIL', 'Schlosserei', 'Alarcon'):
            with self.subTest(text): self.assertEqual(hits(text), [])
        self.assertNotIn('door', hits('Guard room')[0]); self.assertNotIn('Guard room', hits('Guard room')[0])      # the report may be published: it says how often, not where

    def test_reason_for_an_error(self):
        from requirements_check import accept; r = next(r for r in load().rules if r['id'] == 'R100'); row = dict(r, findings=['mai-00-009: no way in', 'mai-00-010: no way in'], accepted=[], notTested=''); b = copy.deepcopy(self.bim); b['project']['acceptedDeviations'] = [dict(rule='R100', ids='mai-00-009', reason='Loft with a hatch only', source='EX-D004')]
        self.assertEqual(accept([row], b), []); self.assertEqual((len(row['findings']), len(row['accepted'])), (1, 1)); self.assertNotIn('R83', found(b))

    def test_closed_room_has_no_original_name(self):
        b = copy.deepcopy(self.bim); r = b['rooms'][0]; r.update(public=False, name='Not public', number='n/a', originalName='Tresorraum'); self.assertTrue(any('originalName' in x for x in found(b)['R16'])); r['originalName'] = 'n/a'; self.assertFalse(any('originalName' in x for x in found(b).get('R16', ())))

    def test_unknown_values(self):
        b = copy.deepcopy(self.bim); d = self.element(b, 'door')['properties']; d.pop('overallWidth'); d['unknownValues'] = 'A62'; self.assertNotIn('R01', found(b)); d['unknownValues'] = 'A999'; self.assertIn('R05', found(b))

    def test_uses_add_up(self):
        r = found(self.bim, uses=['Cost and renovation', 'Conservation']); self.assertTrue(any('A53' in x for x in r['R01'])); self.assertTrue(any('A52' in x for x in r['R01']))
        with self.assertRaises(ValueError): check(self.bim, uses=['Nothing'])

    def test_older_model(self):
        b = {k: v for k, v in self.bim.items() if k not in ('project', 'buildings', 'rooms', 'referencePoints', 'removedIds')}; f = self.folder / 'old.json'; f.write_text(json.dumps(b), encoding='utf-8'); import requirements_check
        r = subprocess.run([sys.executable, requirements_check.__file__, str(f)], capture_output=True, text=True, encoding='utf-8'); self.assertEqual(r.returncode, 2, r.stderr); self.assertIn('Older model', r.stdout); self.assertLess(len(r.stdout.splitlines()), 4)

    def test_schema_and_registry(self):
        import jsonschema; from bim_registry import validate_registry; from bim_geometry import Geometry
        jsonschema.Draft202012Validator(json.loads(build.SCHEMA.read_text(encoding='utf-8'))).validate(self.bim); self.assertEqual(validate_registry(self.bim, Geometry(self.folder / 'house.glb').document)['products'], len(self.bim['elements']))
        for v in (dict(value=1, unit='m', method='x', source='x'), dict(value=-1, unit='m3', method='x', source='x')):
            b = copy.deepcopy(self.bim); b['elements'][0]['quantities'] = dict(netVolume=v)
            with self.assertRaisesRegex(ValueError, 'typed quantity'): validate_registry(b)


class Position(unittest.TestCase):
    def test_worked_example(self):
        o = (2645000., 1220000., 540.); g = geodesy.convergence('EPSG:2056', *o[:2]); self.assertAlmostEqual(g, .4327, 3); self.assertAlmostEqual(geodesy.viewer_angle(30, g), -29.5673, 3); n = geodesy.true_north(30, g); self.assertAlmostEqual(n[0], .4934, 3); self.assertAlmostEqual(n[1], .8698, 3)
        for m, e in P.values(): q = geodesy.to_map(30, o, m); self.assertAlmostEqual(q[0], e[0], 2); self.assertAlmostEqual(q[1], e[1], 2)
        lon, lat = geodesy._swiss(*o[:2]); self.assertAlmostEqual(lon, 8.031731, 4); self.assertAlmostEqual(lat, 47.129457, 4); self.assertEqual(geodesy.dms(-1.5), (-1, -30, 0, 0))


class Export(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass(); from export_ifc import export; from quantities import calculate; import ifcopenshell
        cls.report, cls.b = calculate(cls.bim, cls.folder / 'house.glb'); (cls.folder / 'bim.json').write_text(json.dumps(cls.bim, ensure_ascii=False), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()): cls.done = export(cls.folder / 'house.glb', cls.folder / 'bim.json', cls.folder / 'house.ifc', name='Example')
        cls.ifc = ifcopenshell.open(str(cls.folder / 'house.ifc'))

    def q(self, x, k): return x['quantities'][k]['value']

    def test_quantities_by_hand(self):
        e = lambda n: self.element(self.bim, n); q = self.q; s = e('wall-s'); self.assertEqual((q(s, 'length'), q(s, 'grossSideArea'), q(s, 'netSideArea'), q(s, 'netVolume')), (40, 160, 155.5, 124.4)); self.assertEqual(q(e('wall-w'), 'netVolume'), 71.68)
        self.assertEqual((q(e('slab'), 'netArea'), q(e('slab'), 'netVolume'), q(e('floor'), 'netArea'), q(e('roof'), 'projectedArea'), q(e('stair'), 'projectedArea')), (960, 268.8, 860.2, 960, 6)); self.assertAlmostEqual(q(e('roof'), 'netArea'), 960, delta=5)
        st, h, r = self.bim['storeys'][0], self.bim['buildings'][0], self.bim['rooms'][0]; self.assertEqual((q(st, 'grossHeight'), q(st, 'grossFloorArea'), q(st, 'netFloorArea'), q(h, 'footprintArea'), q(r, 'netVolume'), q(r, 'netPerimeter')), (4, 960, 860, 960, 3097, 120.6)); self.assertEqual([q(o, 'area') for o in self.bim['openings']], [2.4, 2.1])
        self.assertIn('Q29', self.report['leftOut']); self.assertIn('Q27', self.report['leftOut'])      # the upper storey has no walls
        self.assertEqual(found(self.bim), {})

    def test_geometry_rules(self):
        from quantities import run; import quantities
        rows = {r['id']: r['findings'] for r in run(load().rules, 'quantities', vars(quantities), self.b)}; self.assertEqual({k: v for k, v in rows.items() if v}, {})

    def door_between_rooms(self, role='door', public=True, turned=False):
        from quantities import Building, Shape, closed_leaves; b = Building(copy.deepcopy(self.bim), self.b.g); e = self.element(b.bim, 'door'); e['properties']['elementCode'] = 'E15.1'; b.bim['rooms'].append(dict(b.bim['rooms'][0], id='mai-00-002', public=public)); e['roomIds'] = ['mai-00-001', 'mai-00-002']; node = b.g.nodes[e['components'][0]['id']]; old = dict(node['extras']); node['extras']['viewer_role'] = role
        b = Building(b.bim, self.b.g); o = b.opening_of[e['id']]; shape = lambda g, x: Shape(g, x)
        if turned:      # the leaf stands at a right angle to the wall
            import numpy as np; s = Shape(b.g, e); c = s.tri - [30, 10, 0]; s.tri = np.stack([c[..., 1] * -1 + 30.4, c[..., 0] + 10.4, c[..., 2]], -1); shape = lambda g, x: s
        with unittest.mock.patch('quantities.Shape', shape): out = closed_leaves(b)
        node['extras'].clear(); node['extras'].update(old); return out

    def test_moulding_across_a_door(self):
        from quantities import crossed_openings
        for name, x, z, bad in (('band through the door', (28, 33), (.9, 1.1), 1), ('lintel moulding', (28, 33), (2.05, 2.3), 0), ('ends in front of the frame', (22.2, 29.95), (.9, 1.1), 0), ('band across window and door', (12, 40), (1., 1.2), 2)):
            b, e, s = self.solid(grid(x, [9.9, 10], *z)); e['properties']['elementCode'] = 'E14.1'
            with self.subTest(name): self.assertEqual(len(crossed_openings(b)), bad)

    def test_door_leaf_in_walk(self):
        self.assertEqual(len(self.door_between_rooms()), 1); self.assertEqual(self.door_between_rooms('decoration'), []); self.assertEqual(self.door_between_rooms(public=False), []); self.assertEqual(self.door_between_rooms(turned=True), [])

    def test_a_bad_body_does_not_stop_the_run(self):
        import numpy as np, quantities as q, shapely; from requirements_check import run; union = q.union
        def refuses(t):      # the wall in the south: the geometry library gives up, as it did on a real tower wall
            if len(t) and abs(np.ptp(t[..., 0]) - 40) < .01 and t[..., 1].max() < 4.01: raise q.fault(shapely.errors.GEOSException('TopologyException: unable to assign free hole'))
            return union(t)
        with unittest.mock.patch('quantities.union', refuses): bim = copy.deepcopy(self.bim); rep, b = q.calculate(bim, self.b.g)
        wall = self.element(bim, 'wall-s'); self.assertIn(wall['id'], rep['faults']); self.assertIn('TopologyException', rep['faults'][wall['id']]); self.assertNotIn('netSideArea', wall['quantities']); self.assertIn('Q03', wall['properties']['unknownValues']); self.assertEqual(self.q(self.element(bim, 'wall-w'), 'netVolume'), 71.68)
        # no faces, no body at all, an opening without an outline: each is named, the rest is calculated
        bim = copy.deepcopy(self.bim); self.element(bim, 'wall-n')['components'] = []; self.element(bim, 'slab')['components'][0]['id'] = 'nothing'; bim['openings'][0]['profile'] = [[0, 0], [1, 0]]; rep, b = q.calculate(bim, self.b.g)
        self.assertEqual({i.rpartition('-eg-')[2] for i in rep['faults']}, {'wall-n', 'slab', 'opening-window'}); self.assertNotIn('grossSideArea', self.element(bim, 'wall-s')['quantities']); self.assertNotIn('grossFloorArea', bim['storeys'][0]['quantities']); self.assertEqual(self.q(self.element(bim, 'wall-w'), 'netVolume'), 71.68)
        rows = {r['id']: r['findings'] for r in run(load().rules, 'quantities', vars(q), q.Building(bim, self.b.g))}; self.assertEqual(len([x for x in rows['R53'] if 'fault in the body' in x]), 2)
        out = io.StringIO(); f = self.folder / 'faults.json'; f.write_text(json.dumps(bim), encoding='utf-8')
        with contextlib.redirect_stdout(out), unittest.mock.patch('sys.argv', ['quantities.py', str(f), str(self.folder / 'house.glb'), '--check']): q.main()
        self.assertIn('Bodies with a fault, left out: 3', out.getvalue())

    def solid(self, tri, at=(0, 0, 0), code='E02.1', **more):
        """A model with one more body: (Building, element)"""
        from quantities import Building, Shape; b = Building(copy.deepcopy(self.bim), self.b.g); e = self.element(b.bim, 'wall-n'); e['properties'].update(more); s = object.__new__(Shape); import numpy as np
        s.tri = np.array(tri, float); s.vector = np.cross(s.tri[:, 1] - s.tri[:, 0], s.tri[:, 2] - s.tri[:, 0]) / 2; s.area = np.linalg.norm(s.vector, axis=1); s.normal = s.vector / s.area[:, None]; s.low, s.high = s.tri.min((0, 1)), s.tri.max((0, 1)); s.mat = np.zeros(len(tri)); b.cache[e['id']] = s; return b, e, s

    def test_mitred_short_thick_wall(self):
        from quantities import volume_fits
        inner, outer, h = ((.8, .8), (3.2, .8)), ((0, 0), (4, 0)), 3.; ring = [outer[0], outer[1], inner[1], inner[0]]; tri = []                  # 0.80 m thick, 4.00 m outside, 2.40 m inside
        for p, q in zip(ring, ring[1:] + ring[:1]): tri += [((*p, 0), (*q, 0), (*q, h)), ((*p, 0), (*q, h), (*p, h))]
        tri += [((*ring[0], h), (*ring[1], h), (*ring[2], h)), ((*ring[0], h), (*ring[2], h), (*ring[3], h)), ((*ring[0], 0), (*ring[2], 0), (*ring[1], 0)), ((*ring[0], 0), (*ring[3], 0), (*ring[2], 0))]
        b, e, s = self.solid(tri, thickness=.8); self.assertTrue(s.closed); self.assertAlmostEqual(s.middle, 9.6, 4); self.assertAlmostEqual(s.volume, 7.68, 4); self.assertEqual(volume_fits(b), []); e['properties']['thickness'] = .7; self.assertEqual(len(volume_fits(b)), 1)

    def test_small_holes_are_ignored(self):
        from quantities import walls
        for size, net in ((.05, 40), (.5, 39.8)):      # a hole of 0.0025 m² and one of 0.25 m²
            b, e, s = self.solid(upright(grid([0, 5, 5 + size, 10], [0, 1, 1 + size, 4], -.8, 0, {(1, 1)})), thickness=.8); walls(b)
            with self.subTest(size): self.assertEqual(e['quantities']['netSideArea']['value'], net); self.assertEqual('grossSideArea' in e['quantities'], True)

    def test_room_under_a_slope_has_a_body(self):
        from export_ifc import export; import ifcopenshell
        b = copy.deepcopy(self.bim); r = b['rooms'][0]; r.pop('clearHeight'); r.update(ceilingShape='slope', clearHeightHighest=3.5); b['project']['acceptedDeviations'] = [dict(rule='R10', ids=['mai-00-001'], reason='Old plan', source='EX-S001')]; (self.folder / 'slope.json').write_text(json.dumps(b), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()): export(self.folder / 'house.glb', self.folder / 'slope.json', self.folder / 'slope.ifc', name='Example')
        f = ifcopenshell.open(str(self.folder / 'slope.ifc')); s = f.by_type('IfcSpace')[0]; self.assertEqual(s.Representation.Representations[0].Items[0].Depth, 3.5); self.assertIn('highest clear height', s.Description)
        self.assertIn('rule: R10; ids: mai-00-001; reason: Old plan; source: EX-S001', [p.NominalValue.wrappedValue for p in f.by_type('IfcPropertySingleValue') if p.Name == 'AcceptedDeviations'])

    def test_validation_in_shares(self):
        import ifcopenshell; from ifc_validate import validate; f = ifcopenshell.file.from_string(self.ifc.to_string()); w = f.by_type('IfcWall'); w[0].GlobalId = w[1].GlobalId; f.by_type('IfcQuantityArea')[0].AreaValue = -1.; f.by_type('IfcDirection')[0].DirectionRatios = (0., 0., 0.); file = self.folder / 'bad.ifc'; f.write(str(file))
        key = lambda rows: sorted({(x.get('attribute') or '', str(x.get('instance'))) for x in rows if 'UR1' not in x['message']}); one, three = validate(file, 1), validate(file, 3); self.assertGreater(len(key(one)), 1); self.assertEqual(key(one), key(three))
        for rows in (one, three): self.assertTrue(any('UR1' in x['message'] for x in rows))
        self.assertEqual(validate(self.folder / 'house.ifc', 2), [])

    def test_facade_directions(self):
        from quantities import Building, storeys_and_buildings; bim = copy.deepcopy(self.bim); bim['storeys'][1]['levelNumber'] = 'n/a'; h = bim['buildings'][0]; b = Building(bim, self.b.g); b.glazed = set(); storeys_and_buildings(b)
        # model x points 30° north of east: the south front looks to azimuth 150°, that is SE; the east front to 60°, NE
        self.assertEqual({k: v['value'] for k, v in h['quantities'].items() if k.startswith('facade')}, {'facadeNetArea_SE': 156, 'facadeNetArea_NW': 160, 'facadeNetArea_SW': 90, 'facadeNetArea_NE': 90}); self.assertAlmostEqual(h['quantities']['windowShare_SE']['value'], .015, delta=.0051)      # 2.4 of 160 m²

    def test_ifc(self):
        from ifc_mapping_check import File, file_report; import ifcopenshell.util.element as UE
        m = File(self.ifc, load()); self.assertFalse(m.older); self.assertEqual(file_report(m), []); f = self.ifc; self.assertEqual(self.done['geometryErrors'], [])
        c = f.by_type('IfcMapConversion')[0]; self.assertEqual((c.Eastings, c.TargetCRS.Name, c.TargetCRS.VerticalDatum, c.TargetCRS.MapUnit.Name), (2645000, 'EPSG:2056', 'LN02', 'METRE')); self.assertAlmostEqual(f.by_type('IfcGeometricRepresentationContext', include_subtypes=False)[0].TrueNorth.DirectionRatios[0], .4934, 3)
        self.assertIsNone(UE.get_psets(f.by_type('IfcBuilding')[0])['Pset_BuildingCommon'].get('IsPermanentID')); self.assertEqual(f.by_type('IfcDoor')[0].OperationType, 'SINGLE_SWING_LEFT'); self.assertIn('VOLUMEUNIT', {u.UnitType for u in f.by_type('IfcUnitAssignment')[0].Units}); self.assertEqual(f.by_type('IfcBuildingStorey')[0].Name, 'Ground floor'); self.assertEqual((UE.get_psets(f.by_type('IfcBuildingStorey')[0])['ReconstructionStorey']['OriginalName'], UE.get_psets(f.by_type('IfcSpace')[0])['ReconstructionSpace']['OriginalName']), ('Erdgeschoss', 'Saal'))
        q = next(s for s in f.by_type('IfcElementQuantity') if s.Name == 'Qto_WallBaseQuantities'); self.assertIn('Information requirements', q.MethodOfMeasurement); self.assertIn('IfcQuantityVolume', {x.is_a() for x in q.Quantities}); self.assertEqual(sorted(p.Name for p in m.points), ['P0', 'P1', 'P2', 'P3'])

    def test_no_glass_is_a_valid_value(self):
        from export_ifc import export; from ifc_validate import validate; bim = copy.deepcopy(self.bim); q = dict(value=0, unit='ratio', method='Calculated', source='Model', confidence='high')
        for t in bim['types']:
            if t['id'].startswith('type-door'): t.setdefault('quantities', {})['glassShare'] = q
        self.assertTrue(any((t.get('quantities') or {}).get('glassShare') is q for t in bim['types']))
        (self.folder / 'opaque.json').write_text(json.dumps(bim), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()): export(self.folder / 'house.glb', self.folder / 'opaque.json', self.folder / 'opaque.ifc', name='Example')
        self.assertEqual(validate(self.folder / 'opaque.ifc', 2), [])

    def test_ifc_faults_are_found(self):
        import ifcopenshell; from ifc_mapping_check import File, file_report; f = ifcopenshell.file.from_string(self.ifc.to_string())
        door = f.by_type('IfcDoor')[0]; door.OverallWidth = None; p = next(p for p in f.by_type('IfcPropertySingleValue') if p.Name == 'Confidence' and p.NominalValue.wrappedValue == 'high'); p.NominalValue = f.create_entity('IfcLabel', 'certain'); out = file_report(File(f, load()))
        self.assertTrue(any(x.startswith('A62') and 'missing' in x for x in out), out); self.assertTrue(any(x.startswith('A45') and 'wrong' in x for x in out), out)

    def test_position(self):
        from georeference_check import check as position
        P0 = self.bim['project']; g = geodesy.convergence('EPSG:2056', P0['originE'], P0['originN']); w = geodesy.to_wgs84('EPSG:2056', P0['originE'], P0['originN']); rec = dict(modelId='x', projected=dict(crs='EPSG:2056', origin_E=P0['originE'], origin_N=P0['originN'], model_x_from_grid_east_degrees=30.), vertical=dict(datum='LN02', origin_height_m=540.), origin_wgs84=[*w, None], architectural_rotation_degrees=round(-30 + g, 4),
                                             reference_points=[dict(id='P1', difference_m=round(math.dist(geodesy.to_map(30, (2645000., 1220000.), P['P1'][0][:2]), self.bim['referencePoints'][1]['measured']), 3))])
        cat = dict(models=[dict(id='example-house-v001', enuToModelDegrees=round(-30 + g, 3))]); bad = lambda *a, b=self.bim: {r['id']: r['findings'] for r in position(b, *a) if r['findings']}; rows = position(self.bim, rec, cat, self.ifc); self.assertEqual([(r['id'], r['findings'], r['notTested']) for r in rows if r['findings'] or r['notTested']], []); self.assertEqual(len(rows), 9)
        r = copy.deepcopy(rec); r['projected']['origin_E'] += 1; self.assertIn('R31', bad(r)); r = copy.deepcopy(rec); r['architectural_rotation_degrees'] = 30.; self.assertIn('R33', bad(r)); r = copy.deepcopy(rec); r['origin_wgs84'][0] += .001; self.assertIn('R34', bad(r))
        b = copy.deepcopy(self.bim); b['referencePoints'][3]['measured'][0] += 1; self.assertIn('R35', bad(b=b)); b = copy.deepcopy(self.bim)
        for p in b['referencePoints'][1:]: p['measured'] = geodesy.to_map(30, (2645000., 1220000.), p['model'][:2])
        self.assertIn('R36', bad(b=b)); b = copy.deepcopy(self.bim); b['project'].update(originE=1220000., originN=2645000.); self.assertIn('R37', bad(b=b)); b = copy.deepcopy(self.bim); b['referencePoints'][1]['model'] = [9, 9, 0]; self.assertIn('R38', bad(b=b)); self.assertIn('R39', bad(None, None, self.ifc, b=b))
        quoin = copy.deepcopy(self.element(self.bim, 'wall-s')); quoin.update(id='quoin', bounds=[[8.9, 0, -9.4], [9.4, 1, -8.9]]); quoin['properties']['elementCode'] = 'E14.2'; b['elements'].append(quoin); self.assertNotIn('R38', bad(b=b)); quoin['bounds'][0][1], quoin['bounds'][1][1] = 5, 6; self.assertIn('R38', bad(b=b))      # a corner stone counts, an ornament high above does not
        # a coarse map that shows the eaves: a cornice around the house, 0.60 m in front of the walls, and a point 1.20 m off
        b = copy.deepcopy(self.bim); cornice = copy.deepcopy(quoin); cornice.update(id='cornice', bounds=[[9.4, 3.6, -34.6], [50.6, 4, -9.4]]); cornice['properties']['elementCode'] = 'E14.1'; b['elements'].append(cornice); p = b['referencePoints'][1]; p.update(model=[9.4, 9.4, 4.]); at = geodesy.to_map(30, (2645000., 1220000.), (9.4, 9.4)); p['measured'] = [at[0] + 1.2, at[1]]
        self.assertEqual({'R35', 'R38'} & bad(b=b).keys(), {'R35', 'R38'}); p['shows'] = 'eaves'; self.assertEqual({'R35', 'R38'} & bad(b=b).keys(), {'R35'}); p['mapScale'] = 5000; b['project']['positionToleranceHorizontalM'] = 1.5; self.assertEqual({'R35', 'R38'} & bad(b=b).keys(), set())
        p['mapScale'] = 1000; self.assertIn('R35', bad(b=b)); p['mapScale'] = 5000; b['project']['positionToleranceHorizontalM'] = 1.; self.assertIn('R35', bad(b=b)); p['model'] = [20, 20, 4.]; self.assertIn('R38', bad(b=b)); p['shows'] = 'plinth'; self.assertIn('R38', bad(b=b)); p['model'] = [10, 10, 0]; self.assertNotIn('R38', bad(b=b))


if __name__ == '__main__': unittest.main()
