"""Package `building` of the example house: walls, slabs, openings, stairs, roof, ceiling, floors, rooms.   py building.py -> out/building/building.bimc, .glb, rooms.json
A large house has several such files (envelope, roof, inner, finishes ...); every one ends with kit.make(name, build). Data first, then one function per group. Model coordinates: P1 = (10, 10, 0).
Ids: <part>-<storey code>-<kind>-<nnn>, for example mai-00-door-001, numbered per storey and kind in the order of the lists: add new things at the end, so that an id never changes.
Walls are drawn storey by storey (modelling guide, Structure of the model): each stands on its own level and ends at the next."""
import json
import math

from shapely.geometry import Polygon, box

import kit
from kit import OUT, cmd, mm, pts, prov

SRC = 'XX-S001'
W, S, E, N, T = 10.0, 10.0, 20.0, 18.0, .40                                  # outer faces of the outer walls, their thickness
EAVES, RIDGE, CLEAR, SLAB = 5.8, 7.9, 2.7, .3                                # SLAB: from the ceiling to the finished floor above
FIN = .015                                                                   # finished floor on the slab; walls begin on the slab, 15 mm below the finished floor, else a slot shows
BASE = .6                                                                    # underside of the base slab below the finished floor; the ground lies at -0.45, so the edge of the slab shows as a plinth
Z = {'00': (0.0, 3.0), '01': (3.0, EAVES)}                                   # storey code: finished floor, top of the walls
WINDOWS = {'00': [('S', 16.1), ('S', 18.4), ('E', 12.1), ('E', 16.0)], '01': [('S', 12.1), ('S', 16.1), ('S', 18.4), ('E', 16.0)]}      # front, axis (x or y)
ALONG = {'S': lambda x: E - x, 'E': lambda y: N - y}                         # place of an axis from the start of its wall; the walls run clockwise, so that outside is on their left
XI, YI = 14.075, 14.0                                                        # axes of the inner walls
STAIR = box(10.4, 12.5, 11.5, 16.5)                                          # opening in the upper floor
WEST, NORTH_EAST, SOUTH_EAST = box(10.4, 10.4, 14.0, 17.6), box(14.15, 14.075, 19.6, 17.6), box(14.15, 10.4, 19.6, 13.925)
ROOMS = {'mai-00-001': ('00', 'Hall', WEST), 'mai-00-002': ('00', 'Kitchen', NORTH_EAST), 'mai-00-003': ('00', 'Living room', SOUTH_EAST),
         'mai-01-001': ('01', 'Landing', WEST), 'mai-01-002': ('01', 'Not public', NORTH_EAST), 'mai-01-003': ('01', 'Not public', SOUTH_EAST)}      # room id: part, storey code, clockwise from the entrance
# Rooms that are not open to visitors: a real room with floor, ceiling and a door, but one neutral colour and no contents (modelling guide, Rooms that are not public or not known).
# The same words stand in work/build/rooms_en.csv
CLOSED = {'mai-01-002': 'blank',                                             # no public source: outline from the plan
          'mai-01-003': 'estimated'}                                         # no data at all: outline concluded from the walls and windows around it
TILED = ('mai-00-001', 'mai-00-002')
HINGES = {'mai-00-door-001': ('mai-00-003', 'n'), 'mai-00-door-002': ('mai-00-001', 'w'), 'mai-01-door-001': ('mai-01-003', 'n'), 'mai-01-door-002': ('mai-01-002', 'n')}      # door: (room the leaf opens into, side of the hinge); read by the web files ("hinges" in web_config.json)


def p(rid, part, ws, method='scaled-drawing', conf='medium', tol=.05, basis='read from the sketch', **k): return prov('mai-' + rid, part, ws, method, conf, tol, basis, SRC, **k)


def of_room(n, **k):
    """Evidence of what belongs to a room. A closed one is not public; an estimated one is inferred throughout."""
    guess = dict(method='inferred', conf='low', tol=.5, basis='no data; estimated from the walls and windows around it', assumed='position, size, shape, material')
    return {**k, **({'public': False} if n in CLOSED else {}), **(guess if CLOSED.get(n) == 'estimated' else {})}


def families(s):
    w, h, f = 1.2, 1.4, .07; ring = box(-w / 2, 0, w / 2, h).difference(box(-w / 2 + f, f, w / 2 - f, h - f)).union(box(-f / 2, 0, f / 2, h))
    kit.opening_family(s, 'Window, casement, two leaves', box(-w / 2, 0, w / 2, h), [(ring, .12, .19, 'XX Wood, painted white'), (box(-w / 2 + f, f, w / 2 - f, h - f).difference(ring), .145, .165, 'XX Glass, clear')])
    for n, w, h, a in (('Door, panelled, entrance', 1.0, 2.1, .12), ('Door, panelled', .9, 2.05, .03)):
        fr = box(-w / 2, 0, w / 2, h).difference(box(-w / 2 + .05, 0, w / 2 - .05, h - .05)); kit.opening_family(s, n, box(-w / 2, 0, w / 2, h), [(fr, a - .01, a + .08, 'XX Oak, dark'), (box(-w / 2 + .05, .005, w / 2 - .05, h - .05), a, a + .045, 'XX Oak, dark')], 'door')
    kit.opening_family(s, 'Opening, plain', box(-.5, 0, .5, 2.1), [], 'door')
    steps = Polygon([(0, -.55), (0, 0), (-1.2, 0), (-1.2, -.15), (-1.5, -.15), (-1.5, -.3), (-1.8, -.3), (-1.8, -.55)])      # (y, z): landing at the threshold, three risers of 0.15 down to the ground; its foot stands 0.10 in the ground
    s.family('Stair, front steps', kit.ext(steps, -.9, .9, 'XX Sandstone, green-grey', 'yz'), types={'1800 x 1800 x 450, sandstone': {}})


def build(s):
    families(s); corners = [(W, S), (W, N), (E, N), (E, S)]; inside = box(W + T, S + T, E - T, N - T)
    for st in Z:
        z0, z1 = Z[st]; b0 = z0 - FIN; room = lambda i: 'mai-%s-%03d' % (st, i)
        out = {f: s.wall([a, b], T, b0 if st == '00' else z0, z1, st, p('%s-wall-%03d' % (st, i), 'exterior wall', 10), location='exterior-finish') for i, (f, a, b) in enumerate(zip('WNES', corners, corners[1:] + corners[:1]), 1)}      # one call per wall: all walls of one call would share one id
        a = s.wall([(XI, S + T), (XI, N - T)], .15, b0, z0 + CLEAR, st, p(st + '-wall-005', 'interior wall', 20), material='XX Plaster, white')
        b = s.wall([(XI + .075, YI), (E - T, YI)], .15, b0, z0 + CLEAR, st, p(st + '-wall-006', 'interior wall', 20), material='XX Plaster, white')
        for i, (f, at) in enumerate(WINDOWS[st], 1):
            s.opening('@%s.ids.0' % out[f], ALONG[f](at), 'Window, casement, two leaves', .9 + (FIN if st == '00' else 0), p('%s-window-%03d' % (st, i), 'window', 10), type_mark='W1')
        s.opening('@%s.ids.0' % a, 12.45 - S - T, 'Door, panelled', 0, p(st + '-door-001', 'inner door', 20), 'door', type_mark='D1', rooms=(room(1), room(3)))
        guess = dict(method='inferred', conf='low', tol=.3, basis='the sketch shows no way into this room', assumed='existence, position, size')
        if st == '00': s.opening('@%s.ids.0' % b, .8, 'Opening, plain', 0, p('00-opening-001', 'plain opening', 20, **guess), 'door', type_mark='O1', rooms=(room(3), room(2)))      # kitchen from the living room: a passage without a leaf
        else: s.opening('@%s.ids.0' % a, 15.8 - S - T, 'Door, panelled', 0, p('01-door-002', 'inner door', 20, **guess), 'door', type_mark='D1', rooms=(room(1), room(2)))      # a room that is not public has a door like any other
        if st == '00': s.opening('@%s.ids.0' % out['S'], E - 12.0, 'Door, panelled, entrance', 0, p('00-door-002', 'entrance door', 10), 'door', type_mark='E1', rooms=(room(1),))
    # slabs: structure up to 15 mm below the finished floor; the finish is an element of its own per room
    slab, base = (s.type('floor', 'XX %s, %d thick, masonry' % (w, round(t * 1000)), [('XX Masonry', t, 'structure')]) for w, t in (('Floor slab', SLAB - 2 * FIN), ('Base slab', BASE - FIN)))      # a ceiling of 15 mm lies under the upper one
    s.floor(box(W, S, E, N), -FIN, '00', p('00-slab-001', 'base slab', 20, 'inferred', 'low', .2, 'not drawn', assumed='size, material'), base)
    s.place('Stair, front steps', (12.0, S), '00', 0, p('00-stair-002', 'front steps', 10, code='E20.2', basis='three risers counted on the sketch'), type_='1800 x 1800 x 450, sandstone')      # part of the building, on the storey of the door
    s.floor(inside.difference(STAIR), 3.0 - FIN, '01', p('01-slab-001', 'floor slab', 20), slab)
    for n, (st, name, g) in ROOMS.items():
        m = 'XX Neutral, light' if n in CLOSED else 'XX Tile, grey' if n in TILED else 'XX Parquet, oak'; t = s.type('floor', 'XX Floor finish, 15 thick, %s' % m[3:].lower(), [(m, FIN, 'finish')])
        s.floor(g.difference(STAIR) if name == 'Landing' else g, Z[st][0], st, p('%s-finish-%s' % (st, n[-3:]), 'floor finish', 21, **of_room(n, method='inferred', conf='low', tol=.02, basis='material not drawn', assumed='size, material')), t)
        d, c = FIN if st == '00' else .1, 'XX Neutral, light' if n in CLOSED else 'XX Plaster, off-white'; s.floor(g.difference(STAIR) if name == 'Hall' else g, Z[st][0] + CLEAR, st, p('%s-ceiling-%s' % (st, n[-3:]), 'ceiling', 21, **of_room(n)), s.type('ceiling', 'XX Ceiling, %d thick, %s' % (round(d * 1000), c[3:].lower()), [(c, d, 'finish')]), 'ceiling')
    # stair: 17 risers, 16 treads of 0.25
    s.add(cmd('type', {'category': 'stair', 'name': 'XX Stair, straight, Oak', 'waist': 150, 'nosing': 0, 'material': 'XX Oak, natural', 'construction': 'monolithic'})); r = s.ref('s')
    s.add(cmd('stair', {'start': pts([(10.95, 12.5)])[0], 'end': pts([(10.95, 16.5)])[0], 'level': 'XX_00', 'height': 3000, 'width': 1000, 'riser': math.ceil(3000 / 17 + .001), 'tread': 250, 'type': 'XX Stair, straight, Oak', 'railings': False}, r)); s.add(cmd('modify', {'id': '@' + r, 'params': s.rid(p('00-stair-001', 'stair', 20))}))
    flight = '@' + r
    # the opening in the floor ends where the flight arrives; a railing stands on its open sides, else visitors fall
    s.add(cmd('type', {'category': 'railing', 'name': 'XX Railing, iron bars, 950 high', 'height': 950, 'rails': [{'name': 'Handrail', 'shape': 'circle', 'width': 42, 'depth': 42, 'height': 950, 'material': 'XX Iron, black'}], 'posts': [{'name': 'Baluster', 'kind': 'baluster', 'shape': 'circle', 'width': 14, 'depth': 14, 'spacing': 120, 'material': 'XX Iron, black'}]})); r = s.ref('g')
    s.add(cmd('railing', {'type': 'XX Railing, iron bars, 950 high', 'path': pts([(11.55, 16.5), (11.55, 12.45), (10.45, 12.45)]), 'level': 'XX_01', 'base_offset': 0}, r)); s.add(cmd('modify', {'ids': '@' + r + '.ids', 'params': s.rid(p('01-railing-001', 'railing at the stair opening', 20, 'inferred', 'low', .1, 'needed for safety, not drawn', assumed='existence, shape, material'))}))
    r = s.ref('h'); s.add(cmd('railing', {'type': 'XX Railing, iron bars, 950 high', 'host': flight, 'side': 'right'}, r)); s.add(cmd('modify', {'ids': '@' + r + '.ids', 'params': s.rid(p('00-railing-001', 'railing on the open side of the flight', 20, 'inferred', 'low', .1, 'needed for safety, not drawn', assumed='existence, shape, material'))}))
    # hipped roof: the pitch follows from the ridge height of the section
    roof = s.type('roof', 'XX Roof, hipped, 180 thick, clay tile', [('XX Clay tile, red-brown', .18, 'structure')]); r = s.ref('r'); pitch = math.degrees(math.atan((RIDGE - EAVES) / ((N - S) / 2)))
    s.add(cmd('roof', {'level': 'XX_roof', 'boundary': pts(corners[::-1]), 'offset': 0, 'slope': round(pitch, 3), 'overhang': 500, 'type': roof}, r)); s.add(cmd('modify', {'id': '@' + r, 'params': s.rid(p('01-roof-001', 'hipped roof', 11, tol=.1))}))
    # rooms last: they need the walls. The outlines go into rooms.json for the join and the web files
    for n, (st, name, g) in ROOMS.items():
        c = g.difference(STAIR.buffer(.1)).representative_point(); r = s.ref('m')
        s.add(cmd('room', {'point': pts([(c.x, c.y)])[0], 'level': 'XX_' + st, 'name': name, 'number': n, 'top_level': 'XX_' + st, 'limit_offset': mm(CLEAR), 'base_offset': 0}, r)); s.add(cmd('modify', {'id': '@' + r, 'params': s.rid(p('%s-room-%s' % (st, n[-3:]), 'room', 20, **of_room(n)))}))
    f = OUT / 'building/rooms.json'; f.write_text(json.dumps({n: {'level': st, 'polygon': [list(c) for c in g.exterior.coords], 'floor_z': Z[st][0], 'ceiling_z': Z[st][0] + CLEAR, 'ceiling': 'flat'} for n, (st, _, g) in ROOMS.items()}, indent=1), encoding='utf-8')


if __name__ == '__main__': kit.make('building', build)
