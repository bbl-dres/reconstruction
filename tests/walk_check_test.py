"""Walk test on a small invented house. Needs Node.js and the Python packages numpy, scipy and shapely."""
from pathlib import Path
import contextlib, io, json, struct, sys, tempfile, unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools' / 'model-checks'), str(ROOT / 'tools' / 'requirements')]
try: import walk_check
except ImportError: walk_check = None


# ---------------------------------------------------------------- the house: hall (good), store (hole in the floor), loft (no opening), study (solid door)
def body(x0, x1, y0, y1, z0, z1):
    p = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]; quads = [(1, 5, 7, 3), (0, 2, 6, 4), (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6)]
    return [(p[a], p[b], p[c]) for q in quads for a, b, c in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]


def flat(x0, x1, y0, y1, z): return body(x0, x1, y0, y1, z - .1, z)[:2]


def house(folder, hole=True, door='door', beam=None, extra=()):
    """Writes a building folder. Four rooms of 4 × 4 m in a row along x, walls 0.20 m, a cellar 2.50 m deep below the store.
    beam = height of a beam over three steps in the hall that lead up to the study."""
    parts = []; add = lambda name, role, category, tri, rooms=(): parts.append((name, role, category, sum(tri, []), list(rooms)))
    for n, (i, x) in enumerate((('hall', 0), ('store', 4.2), ('loft', 8.4), ('study', -4.2))):
        cut = n == 1 and hole; add('floor-' + i, 'floor', 'floor-finish', [body(x - .2, x + 4.2, -.2, 1.5, -.2, 0), body(x - .2, x + 4.2, 2.5, 4.2, -.2, 0), body(x - .2, x + 1.5, 1.5, 2.5, -.2, 0), body(x + 2.5, x + 4.2, 1.5, 2.5, -.2, 0)] if cut else [body(x - .2, x + 4.2, -.2, 4.2, -.2, 0)], [i])
    add('walls', 'interior-wall', 'wall', [body(-4.4, 1.5, -.2, 0, 0, 3), body(2.5, 12.6, -.2, 0, 0, 3), body(-4.4, 12.6, 4, 4.2, 0, 3), body(-4.4, -4.2, 0, 4, 0, 3), body(12.4, 12.6, 0, 4, 0, 3), body(8.2, 8.4, 0, 4, 0, 3),      # way in from the south into the hall
                                           body(-.2, 0, 0, 1.5, 0, 3), body(-.2, 0, 2.5, 4, 0, 3), body(4, 4.2, 0, 1.5, 0, 3), body(4, 4.2, 2.5, 4, 0, 3)])
    add('door-study', door, 'door', [body(-.13, -.07, 1.5, 2.5, 0, 3)]); add('cellar', 'floor', 'slab', [body(4.2, 8.2, 0, 4, -2.7, -2.5)])
    if beam: add('steps', 'stair', 'stair', [body(.9 - .3 * k, 1.2 - .3 * k, 1.5, 2.5, 0, .16 * (k + 1)) for k in range(4)]); add('platform', 'floor', 'slab', [body(-4.2, 0, 0, 4, 0, .64)]); add('cheeks', 'interior-wall', 'wall', [body(0, 1.6, 1.4, 1.5, 0, 3), body(0, 1.6, 2.5, 2.6, 0, 3)]); add('beam', 'floor', 'slab', [body(.72, 1.6, .0, 4, beam, 3)])
    ground = [(-25, 30, -25, -10), (-25, -10, -10, 25), (-8, 30, -10, -8), (-10, 30, -8, -.2), (-10, 30, 4.2, 25), (-10, -4.4, -.2, 4.2), (12.6, 30, -.2, 4.2)]      # 2 × 2 m are missing at -9, -9
    add('ground', 'terrain', 'terrain', [flat(*g, 0) for g in ground]); add('plate', 'terrain', 'terrain', [flat(-25, 30, -25, 25, -8)])
    for part in extra: add(*part)
    (folder / 'models').mkdir(); write(folder / 'models' / 'house.glb', parts); shape = lambda x: [[x, 0], [x + 4, 0], [x + 4, 4], [x, 4]]
    rooms = [dict(id=i, storeyId='eg', floorZ=.64 if beam and i == 'study' else 0, public=i != 'loft', polygon=shape(x), clearHeight=3) for i, x in (('hall', 0), ('store', 4.2), ('loft', 8.4), ('study', -4.2))]
    bim = dict(storeys=[dict(id='eg', elevation=0)], rooms=rooms, elements=[dict(id='door-study', category='door', primaryStorey='eg', bounds=[[-.13, 0, -2.5], [-.07, 3, -1.5]])])
    for name, value in (('models/bim.json', bim), ('models/catalog.json', dict(models=[dict(id='house', building='house.glb', bim='bim.json')])), ('building.json', dict(walkStarts=dict(entrance=dict(position=[2, 0, 4]))))): (folder / name).write_text(json.dumps(value), encoding='utf-8')
    return bim


def write(file, parts):
    data, views, accessors, meshes, nodes = bytearray(), [], [], [], []
    for i, (name, role, category, tri, rooms) in enumerate(parts):
        p = [(x, z, -y) for t in tri for x, y, z in t]; views.append(dict(buffer=0, byteOffset=len(data), byteLength=12 * len(p))); data += struct.pack(f'<{3 * len(p)}f', *(v for q in p for v in q))
        accessors.append(dict(bufferView=i, componentType=5126, count=len(p), type='VEC3', min=[min(c) for c in zip(*p)], max=[max(c) for c in zip(*p)])); meshes.append(dict(primitives=[dict(attributes=dict(POSITION=i))])); nodes.append(dict(name=name, mesh=i, extras=dict(viewer_id=name, viewer_element_id=name, viewer_role=role, viewer_category=category, viewer_room_ids=rooms, viewer_floor_ids=['eg'])))
    text = json.dumps(dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=list(range(len(nodes))))], nodes=nodes, meshes=meshes, accessors=accessors, bufferViews=views, buffers=[dict(byteLength=len(data))])).encode(); text += b' ' * (-len(text) % 4)
    file.write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(text) + len(data)) + struct.pack('<I4s', len(text), b'JSON') + text + struct.pack('<I4s', len(data), b'BIN\0') + data)


@unittest.skipUnless(walk_check, 'needs numpy, scipy and shapely')
class WalkCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as t: folder = Path(t); cls.bim = house(folder); cls.result = walk_check.check(folder)
        cls.found = cls.result['findings']

    def of(self, check, room=None): return [f for f in self.found if f['check'] == check and (room is None or f['room'] == room)]

    def test_good_room(self):
        self.assertEqual([f for f in self.found if f['room'] == 'hall'], [])

    def test_hole(self):
        hole, = [f for f in self.of('floors', 'store') if f['kind'] == 'hole in room']; self.assertAlmostEqual(hole['area'], 1, delta=.25); self.assertAlmostEqual(hole['drop'], 2.5, delta=.05); self.assertTrue(hole['falls'])
        for v, want in zip(hole['at'], (6.2, 2, 0)): self.assertAlmostEqual(v, want, delta=.4)
        fall, = [f for f in self.of('floors', 'store') if f['kind'] == 'fall inside']; self.assertTrue(fall['walked']); self.assertEqual(self.of('reach', 'store'), [])

    def test_hole_in_the_ground(self):
        hole, = [f for f in self.of('floors') if f['kind'] == 'hole in ground']; self.assertAlmostEqual(hole['area'], 4, delta=1.5); self.assertLess(abs(hole['at'][0] + 9) + abs(hole['at'][1] + 9), 2.5)

    def test_stepped_floor_and_ground_beyond_the_limit(self):
        ring = [(-7, -7), (14, -7), (14, 7), (-7, 7)]; panes = [[((*a, -1), (*b, -1), (*b, 2)), ((*a, -1), (*b, 2), (*a, 2))] for a, b in zip(ring, ring[1:] + ring[:1])]; low = [body(5.7, 6.7, 1.5, 2.5, -.95, -.75)]
        for rooms, want in ((['store'], 0), ([], 1)):                                                            # a lower part of the floor of the room itself is no hole, a floor of something else is
            with tempfile.TemporaryDirectory() as t: house(Path(t), extra=[('low', 'floor', 'slab', low, rooms), ('limits', 'collision', 'unclassified', panes)]); kinds = [f['kind'] for f in walk_check.check(Path(t))['findings']]
            self.assertEqual(kinds.count('hole in room'), want); self.assertNotIn('hole in ground', kinds)          # nobody gets to the hole behind the limit

    def test_closed_rooms(self):
        self.assertEqual([f['kind'] for f in self.of('reach', 'loft')], ['no opening']); study, = self.of('reach', 'study')
        self.assertEqual((study['kind'], study['element']), ('door that is solid (role door)', 'door-study')); self.assertEqual({f['room'] for f in self.of('reach')}, {'loft', 'study'})

    def test_published_result_names_no_closed_room(self):
        self.assertNotIn('loft', json.dumps(walk_check.public(self.result))); self.assertIn('study', json.dumps(walk_check.public(self.result)))

    def test_repaired_house(self):
        with tempfile.TemporaryDirectory() as t: house(Path(t), hole=False, door='opening'); found = walk_check.check(Path(t))['findings']
        self.assertEqual({(f['check'], f['room']) for f in found if f['kind'] != 'hole in ground' and f['room']}, {('reach', 'loft')})

    def test_steps_in_a_doorway(self):
        from types import SimpleNamespace as N
        import numpy as np
        steps = np.array(body(0, 1, 0, .3, -.6, -.2) + body(0, 1, .3, .6, -.6, 0)); w = lambda **k: N(meshes=[dict(dict(category='stair', solid=True), **k)], T=steps, mesh=np.zeros(len(steps), int)); P = np.array([(.5, .1), (.5, .5), (1.2, .3)])
        self.assertEqual(walk_check.on_steps(w(), P, 0.).tolist(), [True, True, False])                        # the strip beside the steps stays a hole
        for other, z0 in ((w(), .7), (w(category='slab'), 0.), (w(solid=False), 0.)): self.assertFalse(walk_check.on_steps(other, P, z0).any())

    def test_head_on_a_stair(self):
        """The visitor ducks under a beam on the stair (2.34 m: an upright one hits it with the head on the way up); under 1.80 m nobody gets through."""
        for beam, want in ((1.8, {'loft', 'study'}), (2.34, {'loft'}), (2.9, {'loft'})):
            with tempfile.TemporaryDirectory() as t: house(Path(t), hole=False, door='opening', beam=beam); found = walk_check.check(Path(t))['findings']
            self.assertEqual({f['room'] for f in found if f['check'] == 'reach'}, want, beam)

    def test_requirements(self):
        """R99 and R100 run through requirements_check; a written reason counts for R100 only."""
        from requirements_check import Model
        from requirements_data import load
        bim = dict(self.bim, project=dict(acceptedDeviations=[dict(rule='R100', ids='loft', reason='Hatch only', source='EX-D001'), dict(rule='R99', ids='store', reason='Never mind', source='EX-D001')]))
        with tempfile.TemporaryDirectory() as t: house(Path(t)); rows = walk_check.rules(Model(bim, req=load()), t)
        self.assertEqual([r['id'] for r in rows], ['R99', 'R100']); floors, reach = rows
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); (t / 'web_stage').mkdir(); house(t / 'web_stage'); (t / 'web_bimcraft/web_build').mkdir(parents=True); (t / 'web_bimcraft/web_build/unreachable.json').write_text(json.dumps({'study': 'No way in on the plan'}))
            private = walk_check.rules(Model(bim, req=load()), t / 'web_stage')[1]; self.assertEqual((private['findings'], len(private['accepted'])), ([], 2))
        self.assertTrue(any(f.startswith('store: hole in room') for f in floors['findings'])); self.assertEqual(floors['accepted'], []); self.assertEqual([len(reach['findings']), len(reach['accepted'])], [1, 1]); self.assertTrue(reach['findings'][0].startswith('study: '))


if __name__ == '__main__': unittest.main()
