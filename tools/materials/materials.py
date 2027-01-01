"""The material library: read materials.csv, find a material, put its values on the materials of a web model.

    import materials
    lib = materials.Library()
    names = materials.read_map('reconstructions/<building>/work/build/material_map.csv')
    lib.get('stone.sandstone.green-grey')            # one row, numbers as numbers
    lib.id_of('Parquet oak', names)                  # 'floor.parquet.strip' or None
    notes = lib.apply(gltf['materials'], names)      # after texturise(): roughness, metalness, opacity, sides, materialId

    py tools/materials/materials.py                  # check the table itself
    py tools/materials/materials.py <words>          # find a material by English or German words

A value inside the range of the library stays as the building has it. A value outside becomes the default,
unless the map of the building gives its own value. README.md explains the table and the map.
"""
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLE = HERE / 'materials.csv'
CATEGORIES = HERE.parent / 'requirements' / 'data' / 'values.csv'
NUMBERS = ('Brightness', 'Roughness', 'Metalness', 'Opacity')
MAP_COLUMNS = ('Name', 'Name in the model', 'Material id', 'Colour', 'Roughness', 'Metalness', 'Opacity', 'Reason', 'Colour now', 'Brightness now', 'Roughness now', 'Metalness now', 'Opacity now', 'Pixels per metre now', 'Finding')
# Names that the export chain itself makes; None = never seen, needs no material.
FIXED = {'Window glass outside': 'glass.window.outside', 'Walking limits': None}
HUE_LIMIT = 28.0        # distance in Lab a*, b* from the default colour
BARE_METAL = 0.3        # a material whose range of metalness starts here or higher shows bare metal


def linear(v): return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
def encoded(v): return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
def from_hex(h): return [linear(int(h[i:i + 2], 16) / 255) for i in (1, 3, 5)]
def to_hex(rgb): return '#%02x%02x%02x' % tuple(round(encoded(min(1.0, max(0.0, v))) * 255) for v in rgb[:3])
def brightness(rgb): return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def hue(rgb):
    """a* and b* of a linear colour, scaled to the lightness of a middle grey so that dark and light shades compare."""
    k = 0.35 / max(brightness(rgb), 1e-4); r, g, b = (v * k for v in rgb[:3])
    x, y, z = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505, 0.35, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def hue_distance(a, b):
    p, q = hue(a), hue(b); return ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5


def plain(name): return re.sub(r'\s*\((clear|\d+% clear)\)$', '', (name or '').strip())


def picture(data):
    """Mean linear colour of the covered part, mean opacity and width in pixels of a picture file (bytes)."""
    import io
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(data)); width = im.size[0]; im = im.convert('RGBA'); k = max(1, min(im.size) // 256)
    a = np.asarray(im.reduce(k) if k > 1 else im); on = a[..., 3] > 127; table = np.array([linear(v / 255) for v in range(256)])
    return (table[a[..., :3][on]].mean(0).tolist() if on.any() else [0, 0, 0]), float(a[..., 3].mean() / 255), width


def rows(path):
    with open(path, encoding='utf-8-sig', newline='') as f: return list(csv.DictReader(f, delimiter=';'))


def read_map(path):
    """{name in the web file or in the model: row of the map}. A row without an id says: known, but no material (Walking limits)."""
    out = {}
    for r in rows(path):
        for n in [r['Name']] + r['Name in the model'].split(' | '):
            if n: out.setdefault(plain(n), r)
    return out


class Library:
    def __init__(self, path=TABLE):
        self.rows = rows(path)
        for r in self.rows:
            for n in NUMBERS:
                for k in (n, n + ' min', n + ' max'): r[k] = float(r[k])
            for k in ('Picture width m', 'Pixels per metre', 'Pixels min'): r[k] = float(r[k]) if r[k] else None
            r['Two-sided'] = r['Two-sided'] == 'yes'
        self.ids = {r['Id']: r for r in self.rows}
        self.english = {r['English']: r['Id'] for r in self.rows}

    def get(self, material_id): return self.ids[material_id]

    def id_of(self, name, names=None):
        """Id for a name: map of the building, names of the export, an id itself, an English name. None = unknown."""
        name = plain(name)
        if names and name in names: return names[name]['Material id'] or None
        return FIXED.get(name) or (name if name in self.ids else self.english.get(name))

    def known(self, name, names=None): return plain(name) in FIXED or plain(name) in (names or {}) or self.id_of(name) is not None

    def finish(self, material_id): r = self.ids[material_id]; return dict(roughness=r['Roughness'], metalness=r['Metalness'], opacity=r['Opacity'])

    def inside(self, r, key, value, slack=0.005): return r[key + ' min'] - slack <= value <= r[key + ' max'] + slack

    def judge(self, material_id, colour=None, roughness=None, metalness=None, opacity=None, pixels=None):
        """[(kind, text)] for the values of one web material. Colour = linear, factor times mean of the picture."""
        r = self.ids[material_id]; out = []; glass = material_id.startswith('glass.') and r['Opacity max'] < 1
        say = lambda kind, key, v: out.append((kind, '%s %.2f, library %g to %g' % (key.lower(), v, r[key + ' min'], r[key + ' max'])))
        if opacity is not None and not self.inside(r, 'Opacity', opacity): say('opaque glass' if glass and opacity > 0.99 else 'opacity', 'Opacity', opacity)
        if metalness is not None and not self.inside(r, 'Metalness', metalness): say('metal without metalness' if r['Metalness min'] >= BARE_METAL and metalness < r['Metalness min'] else 'metalness', 'Metalness', metalness)
        if roughness is not None and not self.inside(r, 'Roughness', roughness): say('roughness', 'Roughness', roughness)
        if colour is not None:
            y = brightness(colour)
            if not self.inside(r, 'Brightness', y, 0.012): say('too light' if y > r['Brightness max'] else 'too dark', 'Brightness', y)
            if r['Hue'] == 'near' and y > 0.02:
                d = hue_distance(colour, from_hex(r['Colour']))
                if d > HUE_LIMIT: out.append(('hue', 'colour %s is far from %s (%.0f, limit %.0f)' % (to_hex(colour), r['Colour'], d, HUE_LIMIT)))
        if pixels and r['Pixels min'] and pixels < r['Pixels min'] * 0.98: out.append(('coarse picture', '%.0f pixels per metre, library at least %.0f' % (pixels, r['Pixels min'])))
        return out

    def apply(self, gltf_materials, names=None, picture_mean=None):
        """Write the library values on glTF materials in place. Returns [(name, text)] for what a person must do.

        Call it after the pictures are on the materials: the colour is still the key for them.
        picture_mean(material) gives the mean linear colour of its picture: picture(bytes)[0]. Without it no colour with a
        picture is changed."""
        notes = []; number = lambda row, key, now, r: float(row[key]) if row.get(key) else now if self.inside(r, key, now) else r[key]
        for m in gltf_materials:
            name = m.get('name', ''); i = self.id_of(name, names)
            if i is None:
                if not self.known(name, names): notes.append((name, 'not in the map of the building'))
                continue
            r = self.ids[i]; row = (names or {}).get(plain(name), {}); p = m.setdefault('pbrMetallicRoughness', {}); f = list(p.get('baseColorFactor', [1, 1, 1, 1])); cut = m.get('alphaMode') == 'MASK'
            p['roughnessFactor'] = number(row, 'Roughness', p.get('roughnessFactor', 1), r); p['metallicFactor'] = number(row, 'Metalness', p.get('metallicFactor', 1), r)
            if row.get('Colour'):
                want = from_hex(row['Colour'])
                if 'baseColorTexture' not in p: f[:3] = want
                elif picture_mean:
                    mean = picture_mean(m); g = [w / max(v, 1e-4) for w, v in zip(want, mean)]
                    if max(abs(w - v * k) for w, v, k in zip(want, mean, f)) < 0.03: g = f[:3]      # it has this colour already
                    if max(g) > 1.02: notes.append((name, 'the picture is darker than %s: change it in texturen.py' % row['Colour']))
                    f[:3] = [min(1.0, v) for v in g]
                else: notes.append((name, 'colour %s: change the picture in texturen.py' % row['Colour']))
            if not cut and 'baseColorTexture' not in p or row.get('Opacity'):
                f[3] = number(row, 'Opacity', f[3] if m.get('alphaMode') == 'BLEND' else 1.0, r)
                if f[3] < 0.999: m['alphaMode'] = 'BLEND'
                else: f[3] = 1.0; m.pop('alphaMode', None) if not cut else None
            p['baseColorFactor'] = [round(v, 5) for v in f]
            if r['Two-sided']: m['doubleSided'] = True
            m.setdefault('extras', {})['materialId'] = i
        return notes

    def check(self):
        """Errors in the table itself."""
        out = []; allowed = {r['Value'] for r in rows(CATEGORIES) if r['List'] == 'Material category'} if CATEGORIES.is_file() else set(); seen = set(); words = set()
        for r in self.rows:
            i = r['Id']; bad = lambda t: out.append('%s: %s' % (i, t))
            if not re.fullmatch(r'[a-z]+(\.[a-z]+(-[a-z]+)*)*', i): bad('an id has small letters, points and hyphens only')
            if i in seen: bad('id twice')
            if r['English'] in words: bad('English name twice')
            seen.add(i); words.add(r['English'])
            if allowed and r['Category'] not in allowed: bad('category "%s" is not in the list Material category' % r['Category'])
            if not (r['English'] and r['German'] and r['IFC name'] and r['Use'] and r['Basis']): bad('empty cell')
            for n in NUMBERS:
                if not 0 <= r[n + ' min'] <= r[n] <= r[n + ' max'] <= 1: bad('%s: least, usual and most are not in order between 0 and 1' % n)
            if abs(brightness(from_hex(r['Colour'])) - r['Brightness']) > 0.008: bad('brightness does not fit the colour')
            if r['Hue'] == 'near':
                for key, end in (('Darkest', 'Brightness min'), ('Lightest', 'Brightness max')):
                    if abs(brightness(from_hex(r[key])) - r[end]) > 0.012: bad('%s does not fit %s' % (key, end))
            elif r['Hue'] != 'any' or r['Darkest'] != 'any' or r['Lightest'] != 'any': bad('hue is near or any')
        return out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); lib = Library(); words = [w.lower() for w in sys.argv[1:]]
    if words:
        for r in lib.rows:
            if all(w in ' '.join((r['Id'], r['English'], r['German'], r['Use'])).lower() for w in words): print('%-32s %-40s %s  brightness %g (%g–%g)  roughness %g  metalness %g  opacity %g' % (r['Id'], r['English'], r['Colour'], r['Brightness'], r['Brightness min'], r['Brightness max'], r['Roughness'], r['Metalness'], r['Opacity']))
    else:
        errors = lib.check(); print(*errors, sep='\n', end='\n' if errors else ''); print('%d materials, %d errors' % (len(lib.rows), len(errors))); sys.exit(bool(errors))
