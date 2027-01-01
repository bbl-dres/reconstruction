"""Package `site`: a flat square of lawn, 40 m beyond the house on every side, with a hole for the house and a block of earth below.   py site.py"""
from shapely.geometry import box

import kit
from kit import LEVELS, MATERIALS, cmd, make, mm, prov, pts

SQUARE = (-30, -30, 60, 58)                                                  # the square of the model (modelling guide, Terrain, plants and surroundings): the same numbers as "crop" in web_config.json
W, S, E, N = 10, 10, 20, 18                                                  # outer faces of the house, as in building.py
IN = .08                                                                     # the ground runs 8 cm into the wall, else a slot shows at its foot
LAWN, EARTH = .1, .75                                                        # thickness of the lawn and of the block of earth that closes the cut edge


def say(number, text, basis): return prov('sit-site-ground-%03d' % number, text, 40, 'placeholder', 'low', .5, basis, 'XX-S001', lod=200, assumed='shape, material', building='Site')


def build(s):
    # a toposolid is one ring without holes: two halves round the house
    s.add(cmd('type', {'category': 'toposolid', 'name': 'XX Lawn, 100 thick', 'layers': [{'function': 'structure', 'material': 'XX Lawn', 'thickness': mm(LAWN)}]})); z = LEVELS['site']
    x0, y0, x1, y1 = SQUARE; w, a, e, n = W + IN, S + IN, E - IN, N - IN; m = (W + E) / 2
    for i, (name, q) in enumerate((('west', [(x0, y0), (m, y0), (m, a), (w, a), (w, n), (m, n), (m, y1), (x0, y1)]), ('east', [(m, y0), (x1, y0), (x1, y1), (m, y1), (m, n), (e, n), (e, a), (m, a)])), 1):
        r = s.ref('t'); s.add(cmd('toposolid', {'type': 'XX Lawn, 100 thick', 'level': 'XX_site', 'offset': 0, 'interval': 0, 'name': 'XX Topo Lawn ' + name, 'points': [[mm(x), mm(y), mm(z)] for x, y in q], 'boundary': pts(q)}, r))
        s.add(cmd('modify', {'id': '@' + r, 'params': s.rid(say(i, 'ground: lawn', 'flat ground at the height of the section'))}))
    s.put('Terrain, block of earth', kit.plate(box(*SQUARE).difference(box(w, a, e, n)), -LAWN - EARTH, -LAWN, 'XX Earth, brown'), 'site', say(3, 'ground: earth below the lawn', 'closes the cut edge of the square'), z=z)
    # the export knows no material of a toposolid: a view filter gives the colour (join.py passes it on)
    s.add(cmd('filter', {'name': 'XX Topo Lawn', 'categories': ['toposolid'], 'rules': [{'field': 'Name', 'op': 'begins-with', 'value': 'XX Topo Lawn '}]})); s.add(cmd('graphics', {'view': '{3D}', 'filters': [{'filter': 'XX Topo Lawn', 'projection': {'fill': MATERIALS['XX Lawn'][0]}}]}))


if __name__ == '__main__': make('site', build)
