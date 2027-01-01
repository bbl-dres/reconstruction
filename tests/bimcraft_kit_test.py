"""Shared scripts of tools/bimcraft: element words, the list of new names, ids that survive a new name, kinds by code and word, Dollhouse. No BIMCraft needed."""
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]; sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / 'tools/bimcraft'), str(ROOT / 'tools/bimcraft/web_bimcraft'), str(ROOT / 'tools/bimcraft/bimcraft_ws')]
import bim_data  # noqa: E402
import element_ids  # noqa: E402
import elements  # noqa: E402
import glb_release  # noqa: E402
import hanging  # noqa: E402
import kit  # noqa: E402
import limits  # noqa: E402
import names  # noqa: E402
import roof_tiles  # noqa: E402
import room_rules  # noqa: E402
import start_file  # noqa: E402
import type_ids  # noqa: E402
import words  # noqa: E402


def listed(*rows): return names.Names(rows=[dict(zip(names.COLUMNS, r)) for r in rows])


class Words(unittest.TestCase):
    def test_word_is_exact_up_to_the_first_comma(self):
        self.assertEqual(words.word('LL_Window, casement'), 'window'); self.assertEqual(words.word('Garden stair, straight'), 'garden stair')
        self.assertIsNone(words.word('Window casement')); self.assertIsNone(words.word('Windows, casement'))

    def test_every_word_gives_a_kind(self):
        for code, c in words.CODES.items():
            if code.startswith('E40'): continue                             # reference points stay in the native model
            for w in c['elementWord']: self.assertTrue(elements.candidates(w), w)

    def test_refused_families(self):
        for n in ('Standard', 'Door panelled', 'Window, Type 1', 'Window 1200', 'Window, north front', 'Door, a/b', 'door, panelled', 'Thing'): self.assertTrue(words.wrong_family(n), n)
        for n in ('Door, panelled, two leaves', 'XX_Window', 'Opening, plain', 'Origin marker'): self.assertIsNone(words.wrong_family(n), n)
        self.assertTrue(words.wrong_family('Window, casement', 'E15.1')); self.assertIsNone(words.wrong_family('Door, panelled', 'E15.1'))

    def test_native_type(self):
        self.assertEqual(words.native('LL Exterior wall, 400 thick, sandstone'), ('Exterior wall', '400 thick, sandstone'))
        self.assertEqual(words.native('LL Stair, straight, Oak'), ('Stair, straight', 'Oak')); self.assertIsNone(words.native('LL Wall Concrete 220'))


class Names(unittest.TestCase):
    LINES = ['family {"name": "XX_Door panelled", "types": {"Standard": {}, "900 x 2100": {"Width": 900}}, "forms": []}', 'type {"category": "wall", "name": "XX Wall Render 400"}',
             '@w1 = wall {"type": "XX Wall Render 400", "level": "XX_EG"}', '@o1 = door {"wall": "@w1.ids.0", "family": "XX_Door panelled", "type": "900 x 2100"}',
             'modify {"id": "@o1", "params": {"XX_RegistryId": "a"}}', 'modify {"ids": "@w1.ids", "params": {"XX_RegistryId": "b"}}', 'text {"text": "XX_Door panelled"}']

    def test_new_names_and_codes(self):
        out = listed(('Door panelled', '900 x 2100', 'Door, panelled', '900 × 2100, oak', 'E15.1'), ('wall', 'XX Wall Render 400', 'Exterior wall', '400 thick, render', 'E02.1')).apply(self.LINES)
        q = [json.loads(line[line.index('{'):]) for line in out]
        self.assertEqual((q[0]['name'], list(q[0]['types'])), ('XX_Door, panelled', ['One size', '900 x 2100, oak'])); self.assertEqual(q[1]['name'], 'XX Exterior wall, 400 thick, render'); self.assertEqual(q[2]['type'], q[1]['name'])
        self.assertEqual((q[3]['family'], q[3]['type']), ('XX_Door, panelled', '900 x 2100, oak')); self.assertEqual(q[4]['params']['XX_ElementCode'], 'E15.1'); self.assertEqual(q[5]['params']['XX_ElementCode'], 'E02.1'); self.assertEqual(out[6], self.LINES[6])

    def test_without_a_list_nothing_changes(self): self.assertEqual(listed().apply(self.LINES), self.LINES)

    def test_two_names_never_become_one(self):
        with self.assertRaises(SystemExit) as e: listed(('Chair a', '', 'Chair, plain', '', ''), ('Chair b', '', 'Chair, plain', '', '')).apply([])
        self.assertIn('Chair a | Chair b', str(e.exception))
        with self.assertRaises(SystemExit): listed(('Chair a', 'x', 'Chair, plain', '400 x 900', ''), ('Chair a', 'y', 'Chair, plain', '400 × 900', '')).apply([])
        with self.assertRaises(SystemExit): listed(('Door panelled', '', 'Door, panelled', '', '')).apply([*self.LINES, 'family {"name": "XX_Door, panelled", "types": {}, "forms": []}'])      # the new name exists already
        with self.assertRaises(SystemExit): listed(('Door panelled', 'Standard', 'Door, panelled', '900 x 2100', '')).apply(self.LINES)      # so does the type

    def test_wrong_code_and_unused_rows(self):
        self.assertTrue(listed(('Door panelled', '', 'Door, panelled', '', 'E10.1')).bad); n = listed(('Door panelled', '', 'Door, panelled', '', ''), ('Gone', '', 'Table', '', ''))
        self.assertEqual(n.unused(['\n'.join(n.apply(self.LINES))]), ['Gone, '])

    def test_kit_refuses(self):
        s = kit.Script(); f = [{'mesh': []}]
        self.assertEqual(s.family('Table, round', f), 'XX_Table, round'); self.assertIn('One size', s.families['XX_Table, round'][1]['types'])
        for n in ('Thing', 'Table round', 'Table, Standard'): self.assertRaises(AssertionError, s.family, n, f)
        self.assertRaises(AssertionError, s.add_type, 'Table, round', 'Standard', {})


class Ids(unittest.TestCase):
    def model(self, *T):
        """T = (category, family, type, body, elements); ids as the export makes them from the names."""
        F, Y, E, B, n = {}, {}, {}, {}, {}
        for c, f, y, b, e in T:
            k = 'family:%s:%s' % (c, f.lower().replace(' ', '-').replace(',', '')); F[k] = dict(id=k, name=f, category=c); n[k] = n.get(k, 0) + 1; t = 'type:%s:%d' % (k[7:], n[k]); Y[t] = dict(id=t, familyId=k, name=y); E[t] = e.split(); B[t] = b
        return F, Y, E, B

    def run_(self, rows, *T, taken=()):
        M = self.model(*T); F, Y, rows, notes = type_ids.settle(*M, rows, 'v2', taken); return {e: Y[t] for t, L in M[2].items() for e in L}, {q['name']: F[k] for k, q in M[0].items()}, rows, notes

    A = (('wall', 'Inner wall', 'Inner wall', '3 x 4', 'w1'), ('wall', 'Inner wall', 'Inner wall', '5 x 4', 'w2'), ('door', 'Door panelled', 'Oak', '1 x 2', 'd1 d2'), ('door', 'Door panelled', 'White', '1 x 2', 'd3'))

    def test_order_and_new_names_change_no_id(self):
        first, fam, rows, notes = self.run_([], *self.A); self.assertEqual(len(notes['new']), 4)
        again, _, rows, notes = self.run_(rows, *self.A[::-1]); self.assertEqual(again, first); self.assertFalse(notes['new'] or notes['renamed'])
        B = [(c, f.replace('Inner', 'Interior').replace('Door p', 'Door, p'), y, b, e) for c, f, y, b, e in self.A]; new, fam2, rows, notes = self.run_(rows, *B)
        self.assertEqual(new, first); self.assertEqual(set(fam2.values()), set(fam.values())); self.assertEqual(len(notes['renamed']), 4); self.assertEqual({r['family'] for r in rows}, {'Interior wall', 'Door, panelled'})
        self.assertEqual(self.run_(rows, *B)[0], first)

    def test_new_types_get_free_numbers(self):
        _, _, rows, _ = self.run_([], *self.A); ids, _, rows, notes = self.run_(rows, *self.A[1:], ('wall', 'Inner wall', 'Inner wall', '9 x 9', 'w9'), ('wall', 'Inner wall', 'Other', '8 x 8', 'w8'), taken=['type:wall:inner-wall:7'])
        self.assertEqual(ids['w2'], 'type:wall:inner-wall:2'); self.assertNotIn(ids['w8'], {r['type id'] for r in rows if r['type'] != 'Other'}); self.assertEqual(ids['w8'], 'type:wall:inner-wall:8')

    def test_new_body_keeps_the_id(self):
        a, _, rows, _ = self.run_([], *self.A); b = self.run_(rows, ('wall', 'Inner wall', 'Inner wall', '3 x 5', 'w1'), *self.A[1:])[0]; self.assertEqual(a, b)

    def test_new_name_and_new_category_at_once(self):
        fam = {'family:ornament:stone-rail': dict(id='family:ornament:stone-rail', category='ornament', name='Stone rail')}; typ = {'type:ornament:stone-rail:1': dict(id='type:ornament:stone-rail:1', familyId='family:ornament:stone-rail', name='Stone rail')}
        rows = [{'family id': 'family:balustrade:parapet', 'type id': 'type:balustrade:parapet:1', 'category': 'balustrade', 'family': 'Parapet', 'type': 'Parapet', 'body': '', 'elements': 'a b', 'last release': 'v1'}]; new = lambda *e: type_ids.settle(fam, typ, {'type:ornament:stone-rail:1': list(e)}, {}, rows)[1]['type:ornament:stone-rail:1']
        self.assertEqual((new('a', 'b', 'c'), new('a', 'c')), ('type:balustrade:parapet:1', 'type:ornament:stone-rail:1'))

    def test_split_family(self):
        a, fam, rows, _ = self.run_([], *self.A); b, new, _, _ = self.run_(rows, *self.A[:2], ('door', 'Door, oak', 'Oak', '1 x 2', 'd1 d2'), ('door', 'Door, white', 'White', '1 x 2', 'd3'))
        self.assertEqual(a, b); self.assertEqual(len(set(new.values())), 3); self.assertIn(fam['Door panelled'], new.values())

    def test_retired_id_gets_a_new_one(self):
        A = [('window', 'Window old use', 'White', '1 x 2', 'f1 f2')]; _, _, rows, _ = self.run_([], *A); M = self.model(('window', 'Window new use', 'White', '1 x 2', 'f1 f2'))
        F, T, rows2, notes = type_ids.settle(*M, rows, 'v2', (), ['old-use']); self.assertEqual(list(F.values()), ['family:window:window-new-use']); self.assertEqual(list(T.values()), ['type:window:window-new-use:1']); self.assertEqual(len(notes['replaced']), 2)
        self.assertNotIn('old-use', str(rows2)); self.assertFalse(type_ids.settle(*M, rows2, 'v3', (), ['old-use'])[3]['replaced'])
        with self.assertRaises(SystemExit): type_ids.settle(*self.model(*A), rows, 'v2', (), ['old-use'])      # the name still says it

    def test_file(self):
        _, _, rows, _ = self.run_([], *self.A)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'type_ids.csv'; self.assertEqual(type_ids.read(f), []); type_ids.write(f, rows); self.assertEqual(sorted(r['type id'] for r in type_ids.read(f)), sorted(r['type id'] for r in rows))
            self.assertEqual(next(csv.reader(io.StringIO(f.read_text(encoding='utf-8-sig')), delimiter=';')), list(type_ids.COLUMNS))


class ElementIds(unittest.TestCase):
    def test_every_way_of_older_exports_is_found(self):
        n = ['h-P1-Wall_1', 'h-P1-wall_1', 'h-old', 'h-P2-bath', 'h-snow-guard', 'h-new']; hashed = 'h-p1-wall-1-' + element_ids.short(n[1], 6)
        old = ['h-p1-wall-1', hashed, 'h-old', element_ids.neutral('h-', 'p2', n[3]), 'h-snow-rail', 'h-gone']
        given, lost = element_ids.from_release(old, n, 'h-', ['p1', 'p2'], [['snow-guard', 'snow-rail']])
        self.assertEqual(given, dict(zip(n[:5], old))); self.assertEqual(lost, ['h-gone'])

    def test_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'element_ids.csv'; self.assertEqual(element_ids.read(f), {}); element_ids.write(f, {'A': 'a', 'B': 'b'}, {'A': 'v1'})
            self.assertEqual((element_ids.read(f), element_ids.releases(f)), ({'A': 'a', 'B': 'b'}, {'A': 'v1', 'B': ''}))
            element_ids.write(f, {'A': 'a', 'B': 'a'}, {}); self.assertRaises(AssertionError, element_ids.read, f)

    def test_planter_and_outdoor_lamp(self): self.assertEqual((elements.KINDS['planter'][1], elements.KINDS['garden lamp'][1]), ('E34.2', 'E26.1'))


class Kinds(unittest.TestCase):
    def test_code_then_word_then_old(self):
        D = lambda name, code, old, region='inside', text='': elements.decide(name, code, old, region, text or name.lower() + ' | ')
        self.assertEqual(D('Door panelled', None, 'wall ornament'), 'wall ornament')      # no word: the old answer stays
        self.assertEqual(D('Door, panelled', None, 'outer door'), 'outer door'); self.assertEqual(D('Door, panelled', None, 'wall ornament'), 'inner door'); self.assertEqual(D('Door, panelled', 'E11.1', 'inner door'), 'outer door')
        self.assertEqual(D('Table, round', None, 'decoration', 'furnish'), 'table'); self.assertEqual(D('Garden fitting, letter box', None, None, 'site'), 'letter box'); self.assertEqual(D('Railing, iron', None, 'moulding', 'shell'), 'outer railing')

    def test_vault_of_unknown_build_is_a_ceiling(self):
        D = lambda name, code=None: elements.decide(name, code, 'ceiling', 'finish', name.lower() + ' | ')
        self.assertEqual(D('Vault, groin'), 'ceiling'); self.assertEqual(D('Vault, groin, brick'), 'vault'); self.assertEqual(D('Vault, groin', 'E06.3'), 'vault')

    def test_codes_of_kinds_exist(self):
        for k, v in elements.KINDS.items():
            c = words.CODES[v[1]]; self.assertIn(v[0], c['category'], k); self.assertEqual(v[2], c['ifcClass'], k)


class Rooms(unittest.TestCase):
    def test_values(self):
        D = room_rules.decide; full, blank, guess = room_rules.CONTENTS
        self.assertEqual(D(True, {}, ()), (full, None, None)); self.assertEqual(D(False, {}, ()), (blank, None, None)); self.assertEqual(D(False, {'contents': guess}, ())[0], guess)
        self.assertEqual(D(False, {'contents': full, 'publicSource': 'EX-S014'}, {'EX-S014'}), (full, 'EX-S014', None))
        for given in ({'contents': full}, {'contents': full, 'publicSource': 'EX-S015'}, {'contents': 'all'}, {'publicSource': 'a website'}): self.assertEqual(D(False, given, {'EX-S014'})[:2], (blank, None)); self.assertTrue(D(False, given, {'EX-S014'})[2])

    def test_public_only_if_every_record_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'manifest.json'; r = lambda a, s: {'aliases': [a], **({'availability': {'status': s, 'where': 'x'}} if s else {})}
            f.write_text(json.dumps({'assets': [r('EX-S001', 'public'), r('EX-S002', 'public'), r('EX-S002', None), r('EX-S003', 'not public')]})); self.assertEqual(room_rules.public_numbers(f), {'EX-S001'}); self.assertEqual(room_rules.public_numbers(Path(d) / 'none'), set())

    def test_list(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'rooms_en.csv'; f.write_text('room id;German name;English name;contents;public source\nmai-00-001;Halle;Hall;;\nmai-00-002;;Not public;estimated;n/a\n', encoding='utf-8-sig')
            self.assertEqual(room_rules.read(f, {'_note': 'x', 'mai-00-003': {'contents': 'blank'}}), {'mai-00-002': {'contents': 'estimated'}, 'mai-00-003': {'contents': 'blank'}})

    def test_number_of_a_closed_room(self):
        n = room_rules.free_number; self.assertEqual(n('N016', 'k', False, {'001'}), '016'); self.assertEqual(n('N016', 'k', False, {'016'}), '916'); self.assertNotEqual(n('-1.042', 'k', True, set()), '042'); self.assertEqual(n('-1.042', 'k', True, set()), n('-1.042', 'k', True, set()))

    def test_chair_on_a_landing_is_not_in_the_low_room_below(self): self.assertEqual([room_rules.reaches(z, 3.40) for z in (3.846, 3.35, 1.35)], [False, False, True])

    def test_solid_block(self):
        T = block('b', (0, 0, 0), (4, 3, 5))['tri'].astype(float); self.assertTrue(room_rules.solid(1, 1, 1.3, T)); self.assertFalse(room_rules.solid(1, 3.5, 1.3, T)); self.assertFalse(room_rules.solid(5, 1, 1.3, T)); self.assertFalse(room_rules.solid(1, -1, 1.3, T))


def block(ident, lo, hi, role='interior', category='furniture', text=''):
    (a, b, c), (d, e, f) = lo, hi; P = np.array([(x, y, z) for x in (a, d) for y in (b, e) for z in (c, f)], float)
    return dict(id=ident, role=role, category=category, floors=['eg'], text=text or ident, tri=P[np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])])


def bar(x, y, z0, z1, r=.02): return glb_release.box_prim((x - r, z0, -y - r), (x + r, z1, -y + r))


def rail(a, b, z0, z1, r=.02):
    """A handrail from a to b (x, y), rising from z0 to z1."""
    p = list(glb_release.box_prim(0, .04, ((a[0], -a[1]), (b[0], -b[1])), r)); long = np.linalg.norm(np.subtract(b, a)); t = ((p[1][:, 0] - a[0]) * (b[0] - a[0]) + (-p[1][:, 2] - a[1]) * (b[1] - a[1])) / long ** 2; p[1] = p[1].copy(); p[1][:, 1] += z0 + (z1 - z0) * t; return tuple(p)


class Limits(unittest.TestCase):
    """Invisible panels along railings."""
    def boxes(self, prims): return [(np.round(p[1].min(0), 2), np.round(p[1].max(0), 2), len(p[4])) for p in limits.railings(prims)]

    def solid(self, prims, x, y, z):
        """Is there a panel within 0.1 m of the place?"""
        P = np.concatenate([limits.samples(limits.triangles([p]), .05)[0] for p in limits.railings(prims)] or [np.zeros((0, 3))]); return bool(len(P)) and float(np.linalg.norm(P - (x, y, z), axis=1).min()) < .1

    def test_straight_railing_becomes_one_panel_with_few_triangles(self):
        B = self.boxes([rail((0, 0), (6, 0), .9, .9), *(bar(x / 10, 0, 0, .92) for x in range(0, 61, 2))]); self.assertEqual(len(B), 1); lo, hi, n = B[0]
        self.assertLessEqual(n, 12); self.assertLess(lo[1], .01); self.assertGreaterEqual(hi[1], .93); self.assertLess(hi[2] - lo[2], .12)

    def test_loose_balusters_close_and_a_gate_stays_open(self):
        P = [bar(x * .4, 0, 0, 1) for x in range(8)] + [bar(4 + x * .4, 0, 0, 1) for x in range(5)]
        self.assertTrue(self.solid(P, .2, 0, .5)); self.assertFalse(self.solid(P, 3.4, 0, .5)); self.assertEqual(len(self.boxes(P)), 2)

    def test_panel_follows_the_stair(self):
        P = [rail((0, 0), (4, 0), .9, 3.4), *(bar(x * .25, 0, x * .25 * .625, x * .25 * .625 + .92) for x in range(17))]; self.assertTrue(self.solid(P, 3.9, 0, 3)); self.assertTrue(self.solid(P, .1, 0, .5)); self.assertFalse(self.solid(P, 3.9, 0, 1.6)); self.assertFalse(self.solid(P, .1, 0, 1.6))

    def test_railings_above_each_other_stay_apart(self):
        P = [p for z in (0, 3) for p in (rail((0, 0), (4, 0), z + .9, z + .9), *(bar(x * .25, 0, z, z + .92) for x in range(17)))]; self.assertEqual(len(self.boxes(P)), 2); self.assertFalse(self.solid(P, 2, 0, 2))

    def test_rail_on_a_wall_needs_no_panel(self): self.assertEqual(self.boxes([rail((0, 0), (4, 0), .9, 3.4)]), [])

    def test_edge_of_the_ground_faces_inwards(self):
        p = limits.edge([glb_release.box_prim((0, -1, 0), (20, 0, 20))], []); self.assertEqual(len(p[4]), 8); self.assertTrue((((p[1] - (10, 0, 10)) * p[2]).sum(1) < 0).all()); self.assertAlmostEqual(float(p[1][:, 0].min()), .25, delta=.05); self.assertGreaterEqual(p[1][:, 1].max(), 2)

    def test_pane(self): p = limits.pane((0, 0), (2, 0), 1, 3); self.assertEqual((len(p[4]), sorted(set(p[2][:, 2].tolist()))), (4, [-1, 1]))


class EarlierRelease(unittest.TestCase):
    """The version whose ids are compared: never the one that is exported, and never silently none."""
    def setUp(self): t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.models, self.archive = Path(t.name) / 'public/models', Path(t.name) / 'work/archive/models'; self.models.mkdir(parents=True)

    def put(self, folder, *names):
        (folder).mkdir(parents=True, exist_ok=True); [(folder / n).write_text('{}', encoding='utf-8') for n in names]

    def catalog(self, folder, **bim): self.put(folder); (folder / 'catalog.json').write_text(json.dumps(dict(models=[dict(id=i.replace('_', '-'), version=int(i[-3:]), bim=b) for i, b in bim.items()])), encoding='utf-8')

    def find(self, version=3, first=None): f = bim_data.earlier_release(self.models, self.archive, 'house-v%03d' % version, version, first); return f and '/'.join(f.parts[-2:])

    def test_older_version_in_public(self):
        self.put(self.models / 'house-v002', 'bim-b.json'); self.put(self.archive / 'house-v001', 'bim-a.json'); self.catalog(self.models, house_v002='./house-v002/bim-b.json'); self.assertEqual(self.find(), 'house-v002/bim-b.json')

    def test_this_version_in_public_takes_the_archive(self):
        self.catalog(self.models, house_v003='./house-v003/bim-c.json'); self.put(self.archive / 'house-v001', 'bim-a.json'); self.put(self.archive / 'house-v002', 'bim-b.json', 'bim-b.validation.json'); self.put(self.archive / 'house-v004', 'bim-d.json'); self.put(self.archive / 'house-v002-settings')
        self.assertEqual(self.find(), 'house-v002/bim-b.json')
        self.put(self.archive / 'house-v002', 'bim-x.json'); self.assertRaisesRegex(SystemExit, 'house-v002 is the version before', self.find)      # which of the two?
        self.catalog(self.archive / 'house-v002-settings/models', house_v002='./house-v002/bim-x.json'); self.assertEqual(self.find(), 'house-v002/bim-x.json')

    def test_missing_version_stops(self):
        self.catalog(self.models, house_v003='./house-v003/bim-c.json'); self.assertRaisesRegex(SystemExit, 'no earlier version', self.find); self.assertRaises(SystemExit, self.find, first='house-v001'); self.assertIsNone(self.find(first='house-v003'))
        self.catalog(self.models, house_v002='./house-v002/bim-b.json'); self.assertRaisesRegex(SystemExit, 'house-v002 is the version before', self.find)      # named, but the file is gone

    def test_building_without_a_release(self):
        self.assertIsNone(self.find(1)); self.catalog(self.models); self.assertIsNone(self.find(1))


class ArcWall(unittest.TestCase):
    def test_wide_opening_stays_inside_the_body(self):
        side = lambda n: bim_data.within(np.array([0., 0.]), np.array([1., 0.]), 2., np.array([0., 1.]), (-.3, .3), [[-5, 0, -n], [5, 3, n]])
        for body, want in ((.298, .298), (.4, .3), (.2, .3)): self.assertTrue(np.allclose(side(body), (-want, want), atol=1e-9), (body, side(body)))      # 2 mm outside: moved in; inside, or far outside (another fault): unchanged

    def test_offset_counts_along_the_arc(self):
        for arc, side in ((-90, 1), (90, -1)):                              # quarter circle, radius 2 m, turning right or left
            w = dict(start=[0, 0], end=[2000, 2000 * side], arc=arc); p, u = bim_data.on_wall(w, 1000 * np.pi / 2)
            m = np.array([1, side]) + (1 if arc > 0 else -1) * np.array([-side, 1]); self.assertAlmostEqual(np.linalg.norm(p - m), 2); self.assertAlmostEqual(abs(u @ (p - m)), 0); self.assertGreater(u @ np.array([1, side]), 1)
            np.testing.assert_allclose(bim_data.on_wall(w, 1000 * np.pi)[0], (2, 2 * side), atol=1e-9); self.assertEqual(len(bim_data.wall_points(w)), 19)
        p, u = bim_data.on_wall(dict(start=[0, 0], end=[0, 3000]), 500); self.assertEqual((*p, *u), (0, .5, 0, 1))


class Unreachable(unittest.TestCase):
    def test_rooms_of_the_house_and_of_small_buildings(self):
        self.assertEqual(room_rules.reasons({'N13': 'too low', 'bac-00-000': 'no gate', 'N99': 'typing error', '_note': ''}, [('N13', 'hou-u1-013'), ('N14', 'hou-u1-014'), ('bac-00-000', 'bac-00-000')]), ({'hou-u1-013': 'too low', 'bac-00-000': 'no gate'}, ['N99']))


class TallRoom(unittest.TestCase):
    def test_floor_between_lamp_and_room(self):
        T = np.array([[(0, 3, 0), (4, 3, 0), (0, 3, 4)]], 'f8')
        self.assertEqual([room_rules.over(1, 1, T, .5, 5), room_rules.over(3, 3, T, .5, 5), room_rules.over(1, 1, T, .5, 2.9), room_rules.over(1, 1, T[:, ::-1], .5, 5)], [True, False, False, True])      # under a floor; beside it; the lamp hangs below it


class Doorway(unittest.TestCase):
    def test_steps_in_the_depth_of_the_opening(self):
        T = np.array([[(0, -.4, 0), (1, -.4, 0), (1, -.4, 1)], [(0, -.4, 0), (1, -.4, 1), (0, -.4, 1)]], 'f8'); at = lambda p, top: limits.steps_under(p, 0, top, T)
        self.assertEqual([at((.5, .4), -.17), at((2, .4), -.17), at((.5, .4), -.9), limits.steps_under((.5, .4), 2, 1.9, T)], [True, False, False, False])      # under it; beside it; a stair that ends lower; a flight far below


class Basin(unittest.TestCase):
    def test_closed_body_over_the_whole_outline(self):
        ring = glb_release.box_prim((0, 0, 0), (4, .5, .3)), glb_release.box_prim((0, 0, 2.7), (4, .5, 3)), glb_release.box_prim((0, 0, 0), (.3, .5, 3)), glb_release.box_prim((3.7, 0, 0), (4, .5, 3)); p = limits.basin(ring); T = p[1][p[4]].astype('f8'); n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        self.assertAlmostEqual((T[:, 0] * np.cross(T[:, 1], T[:, 2])).sum() / 6, 4 * 3 * .5, delta=.35); self.assertTrue((np.einsum('ij,ij->i', n, p[2][p[4][:, 0]]) > 0).all())


class SmallRooms(unittest.TestCase):
    """Rooms of a small building in the garden, from its walls, doors and floors."""
    def rooms(self, floors, walls):
        from shapely.geometry import box
        return [(k, tuple(round(v, 1) for v in g.bounds), round(z, 2), h and round(h, 2)) for k, g, z, h in room_rules.small_rooms([(k, box(*b), z, d) for k, b, z, d in floors], [(k, box(*b), z0, z1) for k, b, z0, z1 in walls])]

    HOUSE = [('n', (0, 3.7, 4, 4), 0, 2.5), ('s', (0, 0, 4, .3), 0, 2.5), ('w', (0, 0, .3, 4), 0, 2.5), ('e1', (3.7, 0, 4, 1.5), 0, 2.5), ('e2', (3.7, 2.5, 4, 4), 0, 2.5)]

    def test_walls_and_door_enclose_a_room(self):
        self.assertEqual(self.rooms([('base', (0, 0, 4, 4), .1, False)], self.HOUSE + [('door', (3.8, 1.5, 3.9, 2.5), 0, 2.)]), [('base', (.3, .3, 3.8, 3.7), .1, 2.4)])      # up to the leaf of the door

    def test_open_side_is_no_room_without_a_floor(self):
        self.assertEqual(self.rooms([], self.HOUSE + [('lintel', (3.7, 1.5, 4, 2.5), 2.1, 2.5)]), [])
        self.assertEqual(self.rooms([('f', (.2, .2, 3.8, 3.8), 0, True)], self.HOUSE[:3]), [('f', (.3, .3, 3.8, 3.7), 0, 2.5)])

    def test_one_room_for_each_floor(self):
        self.assertEqual([r[0] for r in self.rooms([('a', (.2, .2, 3.8, 1.9), 0, True), ('b', (.2, 2.1, 3.8, 3.8), .5, True)], self.HOUSE[:3] + [('e', (3.7, 0, 4, 4), 0, 2.5), ('m', (0, 1.9, 4, 2.1), 0, 2.5)])], ['a', 'b'])


class Dollhouse(unittest.TestCase):
    def test_picture_goes_with_its_wall(self):
        B = [block('floor', (0, -.3, 0), (6, 0, 6), category='slab'), block('outer', (0, 0, -.4), (6, 3, 0), 'enclosure', 'exterior-wall', 'exterior wall'), block('inner', (3, 0, 0), (3.2, 3, 6), category='interior-wall', text='interior wall'),
             block('p1', (1, 1.4, 0), (2, 2.2, .04), category='painting', text='picture'), block('p2', (3.2, 1.4, 2), (3.24, 2.2, 3), category='painting', text='picture'), block('table', (1, 0, .1), (2, .8, .9), category='table', text='table')]
        moved, left = hanging.settle(hanging.ready(B)); self.assertEqual({b['id'] for b, *_ in moved}, {'p1'}); self.assertFalse(left)

    def wings(self):
        return [block('pit', (0, -6.5, 0), (4, -6, 6), category='foundation'), block('low', (0, -5.5, 0), (4, -5.3, 6), category='slab'), block('high', (10, -3.4, 0), (16, -3.2, 6), category='floor-finish'), block('table', (11, -3.2, 2), (12, -2.4, 3), category='table', text='table'),
                block('outer', (9.8, -3.4, -.4), (16, 0, 0), 'enclosure', 'exterior-wall', 'exterior wall'), block('shelf', (12, -1.5, .5), (13, -1.4, .9), category='shelving', text='board')]

    def test_wings_of_one_storey_at_different_heights(self):
        B = self.wings(); moved, left = hanging.settle(B); self.assertFalse([b['id'] for b, *_ in moved if b['id'] in ('pit', 'low', 'high', 'table')]); self.assertEqual({b['id'] for b in B if b['role'] == 'interior'}, {'pit', 'low', 'high', 'table'} | {b['id'] for b in left})

    def test_cover_and_gallery(self):
        def result(zones, size=6):
            B = [block('floor', (0, -.3, 0), (6, 0, 6), category='slab'), block('upper', (0, 3, 0), (size, 3.2, 2), category='slab'), block('chair', (1, 3.2, .5), (1.5, 4, 1), category='chair', text='chair'), block('outer', (0, 0, -.4), (6, 5, 0), 'enclosure', 'exterior-wall', 'exterior wall')]
            hanging.settle(B, zones); return {b['id']: b['role'] for b in B if b['id'] in ('floor', 'upper', 'chair')}
        room = lambda z, level='eg', inside=True: dict(level=level, floor=z, inside=inside, rings=[[[.2, -1.8], [5.8, -1.8], [5.8, -.2], [.2, -.2]]])
        self.assertEqual(result([room(0)])['upper'], 'enclosure')                                          # the cover of a corridor hides its room
        self.assertEqual(result([room(0), room(3.2)]), dict(floor='interior', upper='interior', chair='interior'))      # a gallery over the chamber, in the same storey
        self.assertEqual(result([room(3.2, inside=False)])['upper'], 'enclosure'); self.assertEqual(result([room(3.2, 'og1')])['upper'], 'enclosure')
        self.assertEqual(result([], 20)['upper'], 'interior')                                              # most of it lies over no other floor: another wing

    def test_gallery_with_raked_floor(self):
        B = hanging.ready([block('floor', (0, -.3, 0), (6, 0, 6), category='slab'), block('raked', (0, 4.1, 0), (6, 6.7, 2), category='slab')]); B[1]['floors'] = ['og2', 'eg']; room = dict(level='og2', floor=4.45, inside=True, rings=[[[.2, -1.8], [5.8, -1.8], [5.8, -.2], [.2, -.2]]])
        self.assertEqual(hanging.covers(B, [True, True]), {1}); self.assertEqual(hanging.covers(B, [True, True], [room]), set())

    def test_slab_without_its_top_carries(self):
        b = block('slab', (0, 0, 0), (5, .3, 5), category='slab'); b['tri'] = b['tri'][b['tri'][:, :, 1].min(1) < .3]; self.assertAlmostEqual(hanging.level_area(hanging.ready([b])[0]), 25); b['category'] = 'stair'; self.assertEqual(hanging.level_area(b), 0)

    def test_share_of_floors_shown(self):
        ring = lambda x0, x1: [[[x0, -5], [x1, -5], [x1, -1], [x0, -1]]]; Z = [dict(level='eg', inside=True, rings=ring(1, 3)), dict(level='eg', inside=True, rings=ring(11, 15)), dict(level='eg', inside=False, rings=ring(30, 40))]
        B = hanging.ready(self.wings()); self.assertAlmostEqual(hanging.floors_shown(B, Z)['eg'], 1); next(b for b in B if b['id'] == 'high')['role'] = 'enclosure'; self.assertAlmostEqual(hanging.floors_shown(B, Z)['eg'], 1 / 3, 2)

    def house(self):
        """Two rooms of 5 x 6 m side by side, outer walls .5 m, an inner wall between them with a door; y up, rooms in x and -z."""
        wall = lambda k, lo, hi, role='enclosure', cat='exterior-wall': dict(block(k, lo, hi, role, cat, cat.replace('-', ' ')), inside=cat != 'exterior-wall')
        B = [block('floor', (-.5, -.3, -.5), (10.7, 0, 6.5), category='slab'), wall('north', (-.5, 0, -.5), (10.7, 3, 0)), wall('south', (-.5, 0, 6), (10.7, 3, 6.5)), wall('west', (-.5, 0, 0), (0, 3, 6)), wall('east', (10.2, 0, 0), (10.7, 3, 6))]
        B += [wall('inner', (5, 0, 0), (5.2, 3, 4), 'interior', 'interior-wall'), wall('lost', (5, 0, 5), (5.2, 3, 6), 'enclosure', 'interior-wall'), wall('door', (5.05, 0, 4), (5.1, 2.1, 5), 'enclosure', 'door')]
        B += [wall('lining', (1, 0, 0), (4, 2.5, .03), 'interior', 'wall-finish'), wall('inner frame', (2, .8, .05), (3, 2.2, .1), 'interior', 'window'), wall('panel', (5.2, 0, 1), (5.23, 2.5, 3), 'interior', 'wall-finish'), wall('cupboard', (.05, 0, 2), (.5, 2, 3), 'interior', 'cabinet')]
        B += [wall('pedestal', (7, 0, 2), (8, 2.6, 3), 'interior', 'ornament'), wall('statue', (7.2, 2.6, 2.2), (7.8, 4.5, 2.8), 'overhead', 'sculpture'), wall('hanging figure', (2, 2.6, 2.2), (2.5, 2.9, 2.8), 'overhead', 'sculpture')]
        ring = lambda x0, x1: [[[x0, 0], [x1, 0], [x1, -6], [x0, -6]]]; return B, [dict(level='eg', floor=0., top=3., inside=True, rings=r) for r in (ring(0, 5), ring(5.2, 10.2))]

    def test_what_stands_between_room_and_open_air_goes(self):
        B, rooms = self.house(); hanging.settle(B, rooms, rooms); role = {b['id']: b['role'] for b in B}
        self.assertEqual({k for k, r in role.items() if r == 'enclosure'}, {'north', 'south', 'west', 'east', 'lining', 'inner frame', 'cupboard'}); self.assertEqual(role['hanging figure'], 'overhead')
        self.assertEqual({k for k, r in role.items() if r == 'interior'}, {'floor', 'inner', 'lost', 'door', 'panel', 'pedestal', 'statue'})

    def test_parts_high_in_a_hall_and_through_storeys_are_judged(self):
        B, rooms = self.house(); wall = lambda k, lo, hi, floors: B.append(dict(block(k, lo, hi, 'enclosure', 'wall-ornament', 'ornament'), inside=True, floors=floors))
        wall('cornice inside', (4.9, 7, 1), (5, 8, 5), ['eg']); wall('frame from the cellar', (4.8, .2, 1), (5, 6, 3), ['ug', 'eg']); wall('cornice at the outer wall', (1, 7, 0), (4, 8, .1), ['eg']); rooms += [dict(r, level='ug', floor=-3., top=-.3) for r in rooms[1:]]
        hanging.envelope.sides(hanging.ready(B), rooms); role = {b['id']: b['role'] for b in B}; self.assertEqual([role[k] for k in ('cornice inside', 'frame from the cellar', 'cornice at the outer wall')], ['interior', 'interior', 'enclosure'])

    def test_the_settings_of_a_building_win(self):
        B, rooms = self.house(); [b.update(said=True) for b in B if b['id'] in ('lining', 'statue')]; hanging.settle(B, rooms, rooms); role = {b['id']: b['role'] for b in B}; self.assertEqual((role['lining'], role['statue']), ('interior', 'overhead'))

    def test_only_the_lid_of_the_uppermost_rooms_comes_off(self):
        lid = hanging.ready([block('ceiling', (0, 2.9, 0), (5, 3, 6), 'overhead', 'ceiling')])[0]; room = lambda x, **k: dict(level='og', floor=3.4, top=6., rings=[[[0, 0], [x, 0], [x, -6], [0, -6]]], **k)
        self.assertTrue(hanging.envelope.covered(lid, [room(5)])); self.assertFalse(hanging.envelope.covered(lid, [room(1)])); self.assertFalse(hanging.envelope.covered(lid, [room(5, gap=True)])); self.assertFalse(hanging.envelope.covered(lid, []))

    def test_a_face_cut_into_loose_triangles_is_one_piece(self):
        q = np.array([[[0, 0, 0], [2, 0, 0], [2, 3, 0]], [[0, .0005, 0], [2, 3.001, 0], [0, 3, 0]], [[5, 0, 0], [6, 0, 0], [6, 1, 0]], [[0, 0, 0.5], [0, 0, 1], [0, 1, 1]]], 'f8'); k = hanging.pieces(q); self.assertEqual((k[0], len(set(k))), (k[1], 3))

    def test_floor_of_a_picture_gallery_is_no_picture(self):
        self.assertFalse(hanging.fixed(block('f', (0, 0, 0), (1, 1, 1), category='floor-finish', text='Picture gallery floor')))



class Pictures(unittest.TestCase):
    def file(self, folder, name, colours, materials):
        """A GLB with one triangle per material; its pictures are plain colours."""
        import struct
        from PIL import Image
        b = bytearray(); V, A, I = [], [], []
        def view(d): b.extend(b'\0' * (-len(b) % 4)); V.append(dict(buffer=0, byteOffset=len(b), byteLength=len(d))); b.extend(d); return len(V) - 1
        for c in colours: o = io.BytesIO(); Image.new('RGB', (8, 8), c).save(o, 'PNG'); I.append(dict(bufferView=view(o.getvalue()), mimeType='image/png'))
        def acc(a, kind, number): A.append(dict(bufferView=view(a.tobytes()), componentType=number, count=len(a), type=kind)); return len(A) - 1
        P = acc(np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0)], '<f4'), 'VEC3', 5126); N = acc(np.array([(0, 0, 1)] * 3, '<f4'), 'VEC3', 5126); U = acc(np.array([(0, 0), (1, 0), (0, 1)], '<f4'), 'VEC2', 5126); F = acc(np.array([(0,), (1,), (2,)], '<u2'), 'SCALAR', 5123)
        g = dict(asset=dict(version='2.0'), images=I, textures=[dict(source=i) for i in range(len(I))], materials=materials, accessors=A, bufferViews=V, buffers=[dict(byteLength=len(b))], meshes=[dict(primitives=[dict(attributes=dict(POSITION=P, NORMAL=N, TEXCOORD_0=U), indices=F, material=i)]) for i in range(len(materials))], nodes=[dict(mesh=i, extras={}) for i in range(len(materials))])
        j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4); f = Path(folder) / name; f.write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + len(b)) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(b), b'BIN\0') + bytes(b)); return f

    def test_glow_keeps_its_picture(self):
        glow = lambda i, **k: dict(name='glass %d' % i, pbrMetallicRoughness=dict(baseColorTexture=dict(index=i)), emissiveTexture=dict(index=i), **k)
        with tempfile.TemporaryDirectory() as t:
            s = glb_release.Source([self.file(t, 'a.glb', ['red', 'green'], [glow(1), glow(0)]), self.file(t, 'b.glb', ['blue', 'white'], [glow(0, normalTexture=dict(index=1)), dict(name='lamp', emissiveTexture=dict(index=1))])])
        self.assertEqual([[q['index'] for q in glb_release.pictures(m)] for m in s.materials], [[1, 1], [0, 0], [2, 3, 2], [3]]); self.assertTrue(all(p[3] is not None for _, prims in s.nodes for p in prims))
        w = glb_release.Writer('t', 'g', s, 'c', lambda n: n); [w.material(i) for i in (2, 0, 3)]; M = w.d['materials']; self.assertEqual([[q['index'] for q in glb_release.pictures(m)] for m in M], [[0, 1, 0], [2, 2], [1]]); self.assertEqual(len(w.d['textures']), 3)


class Places(unittest.TestCase):
    def test_what_a_visitor_can_stand_on(self):
        self.assertEqual([elements.stands(*q) for q in (('floor', 'floor-finish', 'floor'), ('component', 'slab', 'floor'), ('component', 'landing', 'floor'), ('component', 'stair', 'stair'), ('component', 'floor-finish', 'decoration'), ('component', 'table', 'furniture'))], [True] * 4 + [False] * 2)      # a carpet is no floor


class FloorOfSmallBuilding(unittest.TestCase):
    def test_stays_in_dollhouse(self):
        at = lambda kind, text='floor', size=(4, 3), z=0: elements.ground_floor(kind, text, (0, 0, z), (*size, z + .2), 0)
        self.assertEqual([at('base slab'), at('base slab', z=-.5), at('footing'), at('base slab', 'roof slab', z=.5), at('floor finish', size=(1.2, .3)), at('base slab', z=2.6)], [True, True, False, False, False, False])      # threshold and ceiling slab are not

    def test_only_where_the_house_asks_for_it(self):
        text = (ROOT / 'tools/bimcraft/web_bimcraft/web_bimcraft.py').read_text(encoding='utf-8')
        self.assertRegex(text, r'DEFAULTS = dict\([^\n]*\bsmallBuildingFloors=False\b'); self.assertEqual(text.count('ground_floor('), 1); self.assertIn("if CFG['smallBuildingFloors'] and out and elements.ground_floor(", text)


class Voids(unittest.TestCase):
    def test_void_has_no_area_or_height(self):
        self.assertLessEqual({'id', 'name', 'kind', 'public', 'polygon', 'holes'}, set(room_rules.VOID))
        self.assertEqual([k for k in room_rules.VOID if any(w in k.lower() for w in ('area', 'height', 'volume', 'perimeter', 'floorz'))], [])


class StarterKit(unittest.TestCase):
    def element(self, **p): return {'category': 'wall', 'guid': 'g', 'p': {'RegistryId': 'a-1', 'WorkSet': '10 Envelope', 'Building': 'Main house', 'Part': 'wall', 'Method': 'scaled-drawing', **p}}

    def test_method_words_of_both_lists(self):
        listed_ = {r['Value'] for r in csv.DictReader((ROOT / 'tools/requirements/data/values.csv').open(encoding='utf-8-sig'), delimiter=';') if r['List'] == 'Method'}
        self.assertEqual(set(kit.LISTED), listed_); self.assertEqual({k.lower(): v for k, v in kit.LISTED.items()}, bim_data.WORDS); self.assertLessEqual(set(kit.LISTED.values()), set(kit.METHODS))
        L = [self.element(Method='Scaled from drawings'), self.element()]; self.assertEqual(bim_data.settle(L, {'scaled-drawing': 1}), []); self.assertEqual([e['p']['Method'] for e in L], ['scaled-drawing'] * 2)

    def test_export_stops_with_a_list(self):
        said = '\n'.join(bim_data.settle([self.element(RegistryId=''), self.element(Method='Guess')], {'scaled-drawing': 1})); self.assertIn('1 elements without XX_RegistryId', said); self.assertIn('"Guess"', said)

    def test_missing_level_comes_from_the_table(self): self.assertEqual((bim_data.level(None, 'E15.1'), bim_data.level(None, ''), bim_data.level(200, 'E15.1')), ('300', '100', '200'))

    def test_storey_codes(self):
        import house, re
        self.assertEqual(list(house.LEVELS), ['site', '00', '01', 'roof']); pattern = json.loads((ROOT / 'docs/building.schema.json').read_text(encoding='utf-8'))['properties']['planLevel']['pattern']
        for k in ('u1', '00', '01', 'gat-01', 'eg', 'og1'): self.assertTrue(re.fullmatch(pattern, k), k)

    def test_start_file(self):
        for n in ('start.bimt', 'project-workbook.xlsx'): self.assertTrue((ROOT / 'tools/bimcraft/start' / n).exists(), n)
        M = json.loads((ROOT / 'tools/bimcraft/start/start.bimt').read_text(encoding='utf-8')); fields = {v['name'] for v in M['library'].values() if v['kind'] == 'parameter'}; self.assertLessEqual({n for n, _ in kit.PARAMS}, fields)
        self.assertEqual({e['name'] for e in M['elements'].values() if e['category'] == 'level'}, {'XX_' + k for k in start_file.LEVELS})
        for n in M['families']: self.assertIsNone(words.wrong_family(n), n)

    def test_workbook_keeps_the_storey_code(self):
        import openpyxl
        with tempfile.TemporaryDirectory() as d:
            start_file.workbook(Path(d), 'MH', 'Test'); B = openpyxl.load_workbook(Path(d) / 'project-workbook.xlsx'); self.assertEqual([r[0].value for r in B['Storeys'].iter_rows(min_row=2, max_row=4)], ['u1', '00', '01']); self.assertEqual(B['Sources']['A2'].value, 'MH-S001')

class RoofTiles(unittest.TestCase):
    def test_tones_are_spread_evenly(self):
        v = roof_tiles.spread((56, 48), 3); m = sum(np.roll(v, (i, j), (0, 1)) for i in range(4) for j in range(4)) / 16; self.assertEqual(len(np.unique(v)), v.size); self.assertLess(m.std(), .04)       # plain random numbers: 0.07
        P = roof_tiles.apart((58, 48), 90, 1); d = np.abs(P[:, None] - P[None]); d = np.minimum(d, [58, 48] - d); d = (d ** 2).sum(2) + 999 * np.eye(90, dtype=int); self.assertEqual(len({tuple(p) for p in P}), 90); self.assertGreaterEqual(d.min(), 4)

    def test_no_repeat_is_seen(self):
        im = roof_tiles.plain_tiles('#6f5549', {'#594a42': 3, '#75604f': 2}, {'#8a5a40': .05}, size=768); a = np.asarray(im, float); self.assertLess(roof_tiles.repeat(im, 8.16), 1); self.assertTrue(np.allclose(a.mean((0, 1)), (0x6f, 0x55, 0x49), atol=1.5))
        step = lambda x: np.abs(np.diff(x, axis=0)).mean((1, 2)); e = np.abs(a[0] - a[-1]).mean(); self.assertLessEqual(e, step(a).max() * 1.1)          # upper and lower edge fit together


if __name__ == '__main__': unittest.main()
