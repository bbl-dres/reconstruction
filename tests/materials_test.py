"""Material library: the table is sound, names lead to ids, values are written and faults are found."""
import copy, csv, io, json, struct, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools/materials'), str(ROOT / 'tools/model-checks')]
import materials
import materials_check


def glb(folder, mats, picture=None, metres=1.0):
    """One square of 1 m for each material; the first carries the picture, which is as wide as said."""
    P = struct.pack('<12f', 0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0); u = 1 / metres; U = struct.pack('<8f', 0, 0, u, 0, u, u, 0, u); I = struct.pack('<6H', 0, 1, 2, 0, 2, 3); parts = [P, U, I] + ([picture + bytes(-len(picture) % 4)] if picture else []); views, at = [], 0
    for x in parts: views.append(dict(buffer=0, byteOffset=at, byteLength=len(x))); at += len(x)
    doc = dict(asset=dict(version='2.0'), nodes=[dict(mesh=i) for i in range(len(mats))], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, TEXCOORD_0=1), indices=2, material=i)]) for i in range(len(mats))], materials=mats, buffers=[dict(byteLength=at)], bufferViews=views,
               accessors=[dict(bufferView=0, componentType=5126, count=4, type='VEC3'), dict(bufferView=1, componentType=5126, count=4, type='VEC2'), dict(bufferView=2, componentType=5123, count=6, type='SCALAR')], **(dict(textures=[dict(source=0)], images=[dict(bufferView=3, mimeType='image/png')]) if picture else {}))
    j = json.dumps(doc).encode(); j += b' ' * (-len(j) % 4); body = b''.join(parts); f = Path(folder) / 'x.glb'; f.write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + at) + struct.pack('<II', len(j), 0x4e4f534a) + j + struct.pack('<II', at, 0x4e4942) + body); return f


def mat(name, colour=(.4, .4, .4, 1), rough=.85, metal=0, **more): return dict(name=name, pbrMetallicRoughness=dict(baseColorFactor=list(colour), roughnessFactor=rough, metallicFactor=metal), **more)


class MaterialLibrary(unittest.TestCase):
    def setUp(self): self.lib = materials.Library()

    def map(self, *rows):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'm.csv'
            with open(f, 'w', encoding='utf-8-sig', newline='') as h: w = csv.DictWriter(h, materials.MAP_COLUMNS, delimiter=';'); w.writeheader(); w.writerows(rows)
            return materials.read_map(f)

    def findings(self, mats, names=None, bim=None, **k):
        with tempfile.TemporaryDirectory() as d: rows, m = materials_check.check([glb(d, mats, **k)], bim, names)
        return {r['id']: r['findings'] for r in rows}, m

    def test_table(self):
        self.assertEqual(self.lib.check(), []); self.assertGreater(len(self.lib.ids), 60)
        bad = materials.Library(); bad.rows[0]['Roughness'] = 2; bad.rows[1]['Id'] = bad.rows[2]['Id']; self.assertEqual(len(bad.check()), 2)

    def test_names(self):
        names = self.map({'Name': 'Glass', 'Name in the model': 'XX Fensterglas | XX Glas', 'Material id': 'glass.window'}, {'Name': 'Helper'})
        for n in ('Glass', 'Glass (clear)', 'XX Glas'): self.assertEqual(self.lib.id_of(n, names), 'glass.window')
        self.assertEqual(self.lib.id_of('Wallpaper'), 'wall.paper'); self.assertEqual(self.lib.id_of('roof.slate'), 'roof.slate'); self.assertIsNone(self.lib.id_of('Helper', names)); self.assertTrue(self.lib.known('Helper', names)); self.assertFalse(self.lib.known('Helper'))

    def test_apply(self):
        names = self.map({'Name': 'Glass', 'Material id': 'glass.window'}, {'Name': 'Gold', 'Material id': 'metal.gilding'}, {'Name': 'Oak', 'Material id': 'floor.parquet.strip'}, {'Name': 'Wall', 'Material id': 'plaster.render.white', 'Colour': '#e5e1d6', 'Reason': 'too light'}, {'Name': 'Leaf', 'Material id': 'plant.leaves'})
        m = [mat('Glass', (.2, .3, .3, 1)), mat('Gold', (.5, .3, .05, 1)), mat('Oak', rough=.45), mat('Wall', (.9, .9, .9, 1)), mat('Leaf', alphaMode='MASK'), mat('New')]
        self.assertEqual(self.lib.apply(m, names), [('New', 'not in the map of the building')]); p = [x['pbrMetallicRoughness'] for x in m]
        self.assertEqual((m[0]['alphaMode'], p[0]['baseColorFactor'][3], p[0]['roughnessFactor']), ('BLEND', .22, .08)); self.assertEqual((p[1]['metallicFactor'], p[1]['roughnessFactor']), (.5, .38)); self.assertEqual(p[2]['roughnessFactor'], .45)      # inside the range: kept
        self.assertAlmostEqual(materials.brightness(p[3]['baseColorFactor']), .75, 2); self.assertEqual((m[4]['alphaMode'], m[4]['doubleSided']), ('MASK', True)); self.assertEqual(m[1]['extras']['materialId'], 'metal.gilding'); self.assertNotIn('extras', m[5])
        again = copy.deepcopy(m); self.lib.apply(again, names); self.assertEqual(again, m)

    def test_faults_are_found(self):
        out, _ = self.findings([mat('Window glass, clear'), mat('Gilding', (.5, .3, .05, 1)), mat('Lawn', (.8, .8, .8, 1), 1), mat('What'), mat('Wallpaper', extras=dict(materialId='no.such'))]); out = out['R85']
        for word in ('Window glass, clear: opaque glass', 'Gilding: metal without metalness', 'Lawn: too light', 'What: not in the library', 'Wallpaper: not in the library'): self.assertTrue(any(x.startswith(word) for x in out), (word, out))
        self.assertEqual(len(out), 5)

    def test_picture_and_reason(self):
        from PIL import Image
        b = io.BytesIO(); Image.new('RGB', (100, 100), '#aeaa97').save(b, 'PNG'); m = mat('Sandstone, green-grey', (1, 1, 1, 1), .9); m['pbrMetallicRoughness']['baseColorTexture'] = dict(index=0); k = dict(picture=b.getvalue())
        self.assertEqual(self.findings([m], metres=.5, **k)[0]['R85'], []); self.assertIn('coarse picture', self.findings([m], metres=2, **k)[0]['R85'][0])
        wall = [mat('Wall', (.02, .02, .02, 1))]; row = {'Name': 'Wall', 'Material id': 'plaster.wall.white', 'Reason': 'black on the photograph'}
        self.assertEqual(len(self.findings(wall, self.map(row))[0]['R85']), 1); out, m = self.findings(wall, self.map(dict(row, Colour=materials.to_hex([.02] * 3)))); self.assertEqual((out['R85'], len(m.reasons)), ([], 1))

    def test_bim(self):
        bim = dict(types=[dict(id='t', materialCategory='brick')], elements=[dict(id='a', typeId='t', properties=dict(materialId='brick.red')), dict(id='b', typeId='t', properties=dict(materialId='roof.slate')), dict(id='c', typeId='t', properties=dict(materialId='nothing')), dict(id='d', properties={})])
        self.assertEqual([x.split(':')[0] for x in self.findings([mat('Wallpaper')], bim=bim)[0]['R84']], ['b', 'c'])


if __name__ == '__main__': unittest.main()
