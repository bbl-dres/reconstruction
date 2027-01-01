"""Web and IFC release of a BIMCraft model, staged for a local preview (nothing is written to public/). One code for all buildings; what belongs to one building stands in
its folder work/build/web_bimcraft/ (web_config.json, texts.py, views.json, routes.json, web_public/), what an element is in elements.py.

    py tools/bimcraft/web_bimcraft/web_bimcraft.py <building>             all steps below, one after the other: the one command after every join of the model (py join.py, py join.py export)
    py ... <building> take       copies the model, its GLBs, the room lists and the reference points to web_build/in/; stops if they do not belong together or are still being written
    py ... <building> build      web_build/in/ -> web_build/: building.glb, surroundings.glb, whole.glb (floors closed again, for quantities and IFC), bim.json, viewer.json, georeference
    py ... <building> views      viewer.json, standing points and building.json again, after a change of views.json alone
    py ... <building> optimize   Meshopt + gzip of both GLBs, side by side
    py ... <building> ifc        reference model for download (IFC4), with the attributes of docs/information-requirements.xlsx
    py ... <building> pack       ../web_stage/: a complete copy of what public/ would hold (without the IFC if it is missing or out of date)
    py ... <building> check      contract and walking tests on the stage (check_stage.py, check_stage.mjs), then the information requirements
    py ... <building> needs      only the information requirements: bim.json, position, quantities and the IFC file; whole lists in web_build/needs_*.txt
    The name of the building can be left out inside its folder. Options: --no-ifc leaves the reference model out; --keep works on the copy that is there.   Look at the result: py preview.py <building>

Contract: docs/delivery-guide.md. Shared code: place.py (building, folders, version), glb_release.py, mesh_clean.py, bim_data.py (evidence, openings, rooms, unknown values).
What stays private: Basis, Source (only its kind and its number in the source list are named), what only the owner may release (ownerApproved), ids of the earlier program, native ids,
names of rooms that are not public (and what their furniture is called).
"""
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, OrderedDict, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date as day

import numpy as np
import shapely
import shapely.affinity
import shapely.ops
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from place import HERE, IN, KIT, OUT, PUBLIC, REPO, STAGE, TMP, WORK, WS, record, room_for  # first: finds the building

EXPORT = IN / 'export'
sys.path[1:1] = [str(HERE), str(REPO / 'tools/model-pipeline'), str(REPO / 'tools/materials')]; sys.path.append(str(WS))      # the shared code comes first, then the building, last its workspace
import bim_data as data  # noqa: E402
import element_ids  # noqa: E402
import elements  # noqa: E402
import hanging  # noqa: E402
import limits as walk_limits  # noqa: E402
import materials  # noqa: E402
import mesh_clean  # noqa: E402
import texts  # noqa: E402
import room_rules  # noqa: E402
import type_ids  # noqa: E402
from glb_release import (Shapes, Source, Writer, bounds, box_prim, compress, forbidden, lining, sha, slug, terrain_surface, write_json)  # noqa: E402
from glb_release import georeference as place_on_map  # noqa: E402

DEFAULTS = dict(firstVersion=None, smallBuildingFloors=False, rooms={}, closedRoomsReleased=None, retiredIds=[], methods={}, hanging={}, mixedSets=[], stairLimits=[], outdoor='(?!)', privateDoors='open', shutDoors=[], limits=[], voids=[], passable=[], shell=[], inner=[], glass={}, below=[], onGround=[], unreachable={}, provisional=False, kinds=[], roofForms=[], stairForms=[], idWords=[], twoLeaves='two leaves|double',
                areaTypes={}, coverings=[], noPanel=[], environment=[], acceptedDeviations=[], artworkRights=[], sources=[], sourceList={}, sourceDates={}, decisionList={}, heritageEntries=[], ownerApproved=[], releaseDate=None, licence='unknown', uses=['Base'], materialNames={}, publishedWords=[], roomNumberPrefix='', leaveOut='(?!)', picturesAtLeast={}, pictureMiB=235, picturesNear='(?!)', picturesFar='(?!)')      # what a building does not have to say
CFG = {**DEFAULTS, **json.loads((HERE / 'web_config.json').read_text(encoding='utf-8'))}
MID, PRE, PFX = CFG['modelId'], CFG['namespacePrefix'], CFG['prefix']; MODEL = IN / CFG['native']
STOREYS = OrderedDict(CFG['storeys']); SHOWN = OrderedDict((k, {**v, 'label': STOREYS[k]['name'] if k in STOREYS else v['label']}) for k, v in CFG['levels'].items()); LEVELS = list(SHOWN); SITE_LEVEL = CFG['siteLevel']; BUILDINGS = CFG['buildings']; REGION = CFG['regions']; OUTB = {k for k, v in BUILDINGS.items() if v.get('outbuilding')}
LINING = .35                                                                # m: what lies this close to an outer wall goes with it in Dollhouse
METHOD = {'lidar': 'Survey data', 'measured-vector': 'Drawn dimensions', 'scaled-drawing': 'Scaled from drawings', 'photo-scaled': 'Scaled from photographs', 'photo-presence': 'Seen on photographs, size estimated', 'transferred': 'Transferred from a similar part', 'owner-instruction': 'Described in a text or by the owner', 'inferred': 'Inferred', 'placeholder': 'Placeholder', **CFG['methods']}      # value list "Method"; what the native word means in this house: "methods"; "measured" is told apart by its source (bim_data.method)

SMALL = r'\bbaluster\b|^lyre|garland|rosette|modillion|scroll field'          # repeated small pieces: no obstacle of their own (the rail beside them is one)
MOVABLE = ('component', 'door', 'window', 'column')                         # placed families: one mesh for all equal ones, their pattern moves with them


LIB = materials.Library(); _map = WORK / 'build/material_map.csv'; NAMES = materials.read_map(_map) if _map.exists() else {}; TO_DO = OrderedDict(); TYPE_IDS = WORK / 'build/type_ids.csv'; ELEMENT_IDS = WORK / 'build/element_ids.csv'      # material library: name in this building -> id, own values with a reason


def finish_material(m, picture):
    """Values and id of the material library, after pictures and glass; what a person must do is collected in TO_DO."""
    for note in LIB.apply([m], NAMES, lambda _: materials.picture(picture)[0]): TO_DO[tuple(note)] = 1


def cap(t): return t[:1].upper() + t[1:]


def show(s): return STOREYS[s].get('level') if s in STOREYS else None                # floor of the viewer that shows a storey


def room_id(s, number, public):
    """<part>-<level>-<nnn>, nnn = the last three digits of the number of the room. A number with a letter (021a) gets a fixed number of its own, because A73 allows digits only; a room without a number keeps its letters. number '0', not public: the one record of a small building without a plan of its rooms."""
    q = STOREYS[s]; n = re.findall(r'(\d+)([A-Za-z]?)(?![A-Za-z])', number); n = (room_rules.free_number('', number.lower(), True, ()) if n[-1][1] else n[-1][0].zfill(3)[-3:]) if n else slug(number)
    return '%s-%s-%s' % (q['building'].lower(), q['levelNumber'].replace('-', 'u'), n if public else '000')


MARKERS = '01'                                                              # work set of the reference points: markers of the native model, never in the GLB; the IFC exporter draws its own


def place_file():
    """Position and reference points of the workspace in one form: its reference_points.json, else GEOREF and REFERENCE_POINTS of its house.py (starter kit)."""
    for f in (WS, HERE):
        if (f / 'reference_points.json').exists(): return json.loads((f / 'reference_points.json').read_text(encoding='utf-8'))
    if not (WS / 'house.py').exists(): sys.exit('no reference points: %s needs reference_points.json or house.py' % WS)
    from house import GEOREF as g, REFERENCE_POINTS as points
    A = CFG['georeference'].get('accuracy', {}); return dict(project=dict(crs=g['crs'], verticalDatum=g['vertical_datum'], originE=g['eastings'], originN=g['northings'], originH=g['height'], rotationDeg=g['rotation'], positionToleranceHorizontalM=A.get('horizontal_m_95', 'unknown'), positionToleranceVerticalM=A.get('vertical_m_95', 'unknown')),
        referencePoints=[dict(id='P0', role='origin', place='Origin of the model', model=[0, 0, 0], source=points[0][5]), *(dict(id=n, role=role, place=where, model=list(m), measured=list(e), source=src) for n, m, e, role, where, src in points)])


def reference_points():
    """Origin and measured points as copied by take(): (project values, points for bim.json, points with calculated position and difference for model_georeference.json)."""
    f = IN / 'reference_points.json'
    if not f.exists(): write_json(f, place_file())
    d = json.loads(f.read_text(encoding='utf-8')); P, G, S = d['project'], CFG['georeference'], CFG.get('referencePointSources')
    bad = ['%s: workspace %s, web_config.json %s' % (a, P[a], G[b]) for a, b, tol in (('originE', 'eastings', .001), ('originN', 'northings', .001), ('originH', 'height', .001), ('rotationDeg', 'rotationDeg', .0001)) if abs(P[a] - G[b]) > tol] + ['%s: workspace %s, web_config.json %s' % (k, P[k], G[k]) for k in ('crs', 'verticalDatum') if P[k] != G[k]]
    if bad: sys.exit('the position must be the same in the workspace and in web_config.json:\n  ' + '\n  '.join(bad))
    a = np.radians(P['rotationDeg']); pts, rec = [], []
    for p in d['referencePoints']:
        x, y, z = p['model']; e, n = P['originE'] + x * np.cos(a) - y * np.sin(a), P['originN'] + x * np.sin(a) + y * np.cos(a); first = p['role'] == 'origin'
        q = OrderedDict(id=p['id'], role=p['role'], place=p['place'], model=p['model'], **({} if first else {'measured': p['measured']}), **({} if first else {k: p[k] for k in ('shows', 'mapScale') if k in p}), source=S['origin' if first else 'measured'] if S else p['source']); pts.append(q)
        r = OrderedDict(q, calculated=[round(float(e), 3), round(float(n), 3), round(P['originH'] + z, 3)]); rec.append(r)
        if not first:
            r['differenceM'] = round(float(np.hypot(e - p['measured'][0], n - p['measured'][1])), 3)
            t = P.get('positionToleranceHorizontalM'); limit = max(.3, t) if p.get('mapScale', 0) >= 5000 and isinstance(t, (int, float)) else .3      # as in rule R35: a coarse map cannot be better than the stated accuracy
            if r['differenceM'] > limit: sys.exit('reference point %s: %.3f m between model and survey, limit %.2f m' % (p['id'], r['differenceM'], limit))
            if r['differenceM'] > .3: print('  NOTE: reference point %s: %.3f m, more than 0.30 m, read from a map of 1:%d' % (p['id'], r['differenceM'], p['mapScale']))
    return P, pts, rec


# ---------------------------------------------------------------- the native model
class Model:
    """Parameters, hosts, levels and rooms of the native file. Read from the copy in web_build/in/, so that a rebuild next door cannot change it on the way."""
    def __init__(self):
        self.sha = sha(MODEL); d = json.loads(MODEL.read_text(encoding='utf-8')); names = {v['guid']: v['name'] for v in d['library'].values() if v['kind'] in ('parameter', 'family-parameter')}; self.georef = d['georeference']
        self.by = {e['guid']: dict(e, p={names.get(k, k).removeprefix(PFX): v for k, v in e.get('params', {}).items()}) for e in d['elements'].values()}; self.by = {g: e for g, e in self.by.items() if not str(e['p'].get('WorkSet') or '').startswith(MARKERS)}; self.left = {g for g, e in self.by.items() if re.search(CFG['leaveOut'], '%s|%s' % (e['p'].get('Part'), e['p'].get('RegistryId')))}; self.by = {g: e for g, e in self.by.items() if g not in self.left}; self.families = {v['guid']: v['name'] for v in d['library'].values() if v['kind'] == 'family'}; self.types = {v['guid']: v['name'].split(': ', 1)[-1] for v in d['library'].values() if v['kind'] == 'family-type'}; self.plain = {v['guid']: v['name'] for v in d['library'].values()}
        size = lambda q, v, n: v.get(n, next((x.get('value') for x in q.get('parameters', []) if x['name'] == n), None)); self.sizes = {(f, k): (size(q, v, 'Width'), size(q, v, 'Height')) for f, q in d['families'].items() for k, v in q.get('types', {}).items()}
        for e in self.by.values(): f = d['families'].get(self.families.get(e.get('family')), {}); own = re.sub('^%s' % PFX, '', self.families.get(e.get('family')) or '-') + ': '; e['own'] = {k[len(own):]: v for k, v in e['p'].items() if k.startswith(own)}; e['native'], e['ifc'] = f.get('category'), str((f.get('ifc') or {}).get('class') or '').upper()      # lighting, furniture, casework: a property of the family
        self.colours, self.odd = {}, Counter(); self.levels = {e['guid']: e['name'].replace(PFX, '') for e in self.by.values() if e['category'] == 'level'}; self.height = {e['guid']: (e.get('elevation') or 0) / 1000 for e in self.by.values() if e['category'] == 'level'}
        self.layers = {(c, k): sum(l['thickness'] for l in t['layers']) / 1000 if t.get('layers') else t['thickness'] / 1000 if t.get('thickness') else None for c in ('wall', 'floor') for k, t in d['types'][c].items()}; self.values = {(f, k): {**{x['name']: x.get('value') for x in q.get('parameters', [])}, **v} for f, q in d['families'].items() for k, v in q.get('types', {}).items()}; self.operation = {f: q.get('operation') for f, q in d['families'].items()}
        self.drawn = {}      # outlines and heights of rooms, number -> as in rooms.json: for a building.py whose packages write them in another form
        if (HERE / 'building.py').exists(): own = importlib.util.spec_from_file_location('web_building', HERE / 'building.py'); m = importlib.util.module_from_spec(own); own.loader.exec_module(m); m.native(self)      # the building corrects what its native model says in another way
        self.lend()
        for e in self.by.values():                                          # small buildings in the garden are buildings of their own
            if e['p'].get('Building') in BUILDINGS: e['p']['Building'] = next((b for b in OUTB if re.search(BUILDINGS[b]['outbuilding'], self.text(e))), e['p']['Building'])
        for n, m in d['materials'].items():
            if n.startswith(PFX[:2] + ' ') and m.get('color'): self.colours.setdefault('#%02x%02x%02x' % tuple(m['color'][:3]), n[3:])
        self.rooms = self._rooms(); self.voids = {f: v for f, q in d['families'].items() if q.get('category') in ('door', 'window') and (v := self._void(q))}

    def lend(self):
        """Rooms that lost their parameters in the join get them from the package they come from, by their number. Without them no room is known to be public, so the build stops."""
        bare = [e for e in self.by.values() if e['category'] == 'room' and 'Public' not in e['p']]; k = len(bare)
        for f in CFG['roomLists'] if bare else ():
            p = IN / f / (f + '.bimc')
            if not p.exists(): continue
            d = json.loads(p.read_text(encoding='utf-8')); names = {v['guid']: v['name'] for v in d['library'].values() if v['kind'] == 'parameter'}; R = {e['number']: {names.get(a, a).removeprefix(PFX): v for a, v in (e.get('params') or {}).items()} for e in d['elements'].values() if e['category'] == 'room'}
            for e in bare: e['p'].update(R.get(e['number'], {}))
        bare = [e['number'] for e in bare if 'Public' not in e['p']]
        if bare: sys.exit('rooms without the parameter %sPublic: %s' % (PFX, bare))
        if k: print('  NOTE: %d rooms of the joined model have no parameters; taken from the package %s' % (k, CFG['roomLists']))

    @staticmethod
    def _void(q):
        """Outline of the hole that a door or window family cuts (metres; x from the axis, y from the foot), None if it has no figure of fixed size: then it is a rectangle."""
        K = [k for a in q.get('forms', []) if a.get('void') and not a.get('cuts') for k in a.get('sketch') or []]
        if not all(isinstance(v, (int, float)) for k in K for v in (*(k.get('start') or ['']), *(k.get('end') or ['']))): return None      # drawn with formulas
        L = [LineString([[v / 1000 for v in k['start']], [v / 1000 for v in k['end']]]) for k in K if k['start'] != k['end']]; g = unary_union(list(shapely.ops.polygonize(unary_union(L)))) if L else None
        return Polygon(g.exterior) if g is not None and g.geom_type == 'Polygon' else None

    def figure(self, e, w, h):
        """The same outline for one door or window, if it has its size; mirrored where the element is."""
        P = self.voids.get(self.kind(e)[0])
        if P is None: return None
        x0, y0, x1, y1 = P.bounds; s = -1 if e.get('flip_facing') else 1
        return shapely.affinity.scale(shapely.affinity.translate(P, -(x0 + x1) / 2, -y0), s, 1, origin=(0, 0)) if abs(x1 - x0 - w) < .006 and abs(y1 - y0 - h) < .006 and P.area < .995 * w * h else None

    def text(self, e): return (re.sub('^%s ?' % PFX, '', self.families.get(e.get('family')) or '') + ' | ' + (e['p'].get('Part') or '')).lower()

    def material(self, n): return name_of(re.sub('^%s ' % PFX[:2], '', self.colours.get(n[:7], n)), 'clear' in n)

    def value(self, e, name): return e['own'].get(name, e['p'].get(name, (self.values.get(self.kind(e)) or {}).get(name)))

    def layer(self, e): return self.layers.get((e['category'], self.plain.get(e.get('type'), e.get('type'))))

    def kind(self, e): return self.families.get(e.get('family')), self.types.get(e.get('type'))

    def tool_type(self, e):
        """Name of the type of an element drawn with a native tool; '' for a placed family."""
        return '' if e.get('family') else str(self.plain.get(e.get('type'), e.get('type')) or '')

    def size(self, e):
        """Clear width and height in metres: from the element itself (its own values are named "<family>: Width"), else from its type, else from its family; None where nothing is given."""
        t = self.sizes.get(self.kind(e)) or (None, None); v = [e['own'].get(n, e['p'].get(n, b)) for n, b in zip(('Width', 'Height'), t)]; return [round(q / 1000, 3) if isinstance(q, (int, float)) and q > 0 else None for q in v]

    def storey(self, e, lo=None):
        """Storey by the level of the element or of its host; the ground sets have none. A placed piece that stands a storey higher than its level says belongs to the storey it stands on."""
        ws, b = (e['p'].get('WorkSet') or '')[:2], e['p'].get('Building'); own = CFG['own'].get(b, [])
        if b in OUTB: return own[0]
        if REGION.get(ws) == 'site' or not own: return 'site'
        q = e
        for _ in range(4):
            if q.get('level'): break
            q = self.by.get(q.get('host'), {})
        n = self.levels.get(q.get('level')); s = CFG['nativeLevels'].get(n)
        if s is None: self.odd[b, n] += 1; s = min(own, key=lambda k: abs(STOREYS[k]['elevation'] - (lo or 0)))
        if s not in own: return min(own, key=lambda k: abs(STOREYS[k]['elevation'] - (STOREYS[s]['elevation'] if lo is None else lo)))
        if lo is not None and e['category'] in ('component', 'railing') and (REGION.get(ws) in ('inside', 'finish', 'furnish') or ws in CFG['mixedSets']): s = [s, *(k for k in own[own.index(s) + 1:] if STOREYS[k]['elevation'] < lo + .05)][-1]
        return s

    def _free(self, e, s, z0):
        """Outline of a room without one: the plan between the native walls that stand at its height, cut by the room limits, at the point of the room."""
        W = []; x, y = np.array(e['point']) / 1000
        for w in self.by.values():
            if w['category'] == 'roomseparator' and w.get('level') == e['level']: W.append(LineString(np.array([w['start'], w['end']]) / 1000).buffer(.002))
            if w['category'] != 'wall' or w['p'].get('Part', '').endswith('dado') or not w.get('start') or w.get('room_bounding') is False: continue
            a, b = np.array(w['start']) / 1000, np.array(w['end']) / 1000
            if np.hypot(*((a + b) / 2 - (x, y))) > 45: continue
            base = self.height.get(w['level'], 0); base += (w.get('base_offset') or 0) / 1000
            if base > z0 + 1.2 or w.get('height') and base + w['height'] / 1000 < z0 + 1.2: continue
            t = (self.layer(w) or .1); side = {'exterior-finish': 1, 'interior-finish': -1}.get(w.get('location'), 0) * t / 2; line = [p + np.array([u[1], -u[0]]) * side for p, u in data.wall_points(w)]; a, b = line[0], line[-1]      # drawn on a finished face: the body lies right of the outer face, left of the inner face
            W.append(LineString(line).buffer(t / 2 + .002, cap_style=2).union(shapely.MultiPoint([a, b]).buffer(t / 2 * .98, cap_style=1)))
        g = Point(x, y).buffer(40).difference(unary_union(W)); return next((Polygon(p.exterior) if p.area < 400 else None for p in getattr(g, 'geoms', [g]) if p.contains(Point(x, y))), None)

    def _rooms(self):
        """Rooms of the native file; outlines from the lists of the packages, else from the walls."""
        drawn = {}; out, none = [], []
        for f in CFG['roomLists']:
            p = IN / f / 'rooms.json'; R = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
            for k, q in R.items() if isinstance(R, dict) else [(q.get('number', q.get('id')), q) for q in R]: drawn[k] = q
        drawn.update(self.drawn)
        for e in self.by.values():
            if e['category'] != 'room': continue
            n = e['number']; q = drawn.get(n, {}); s = self.storey(e); z0 = q.get('floor_z', q.get('z')); z0 = STOREYS[s]['elevation'] if z0 is None else z0; z1 = q.get('ceiling_z') or (z0 + q['height'] if q.get('height') else z0 + 3.5); g = Polygon(q['polygon'], q.get('holes') or []).buffer(0) if q.get('polygon') else self._free(e, s, z0)
            if g is None or g.is_empty: none.append(n); g = Point(np.array(e['point']) / 1000).buffer(.5)
            public = bool(e['p'].get('Public')); plan = texts.number(n) != 'n/a'; rid = room_id(s, n, True)
            if not public and (plan or not re.search(r'\d', n)): rid = None      # its number on the plan and words about its use must not stand in an id
            near, wide = g.buffer(.02), g.buffer(.25); [shapely.prepare(k) for k in (g, near, wide)]
            out.append(dict(id=n, native=e['name'], key=e['p'].get('RegistryId') or e['guid'], plan=plan, rid=rid, source=e['p'].get('SheetArea'), storey=s, level=show(s), z0=z0, z1=z1, g=g, tol=near, near=wide, public=public, area=g.area if n not in none else None, open=bool(re.search(CFG['outdoor'], e['name'])), low=z0, top=z1, measured=bool(q.get('ceiling_z') or q.get('height')), parts=[], ceiling=q.get('ceiling'), lowest=q.get('lowest_z'), drawn=q.get('polygon'), said=q.get('sides')))
        twice = [k for k, c in Counter(r['rid'] for r in out if r['public']).items() if c > 1]; assert not twice, 'room ids used twice: %s' % twice
        given, listed, wrong, used = room_rules.read(WORK / 'build/rooms_en.csv', CFG['rooms']), room_rules.public_numbers(WORK / 'references/manifest.json'), [], {r['rid'] for r in out if r['public']}
        for r in out:
            if not r['public'] and (r['rid'] is None or r['rid'] in used): b = room_id(r['storey'], '0', False)[:-3]; r['rid'] = b + room_rules.free_number(r['id'], r['key'], r['plan'], {k[len(b):] for k in used if k.startswith(b)})
            used.add(r['rid']); r['contents'], r['source_public'], bad = room_rules.decide(r['public'], given.get(r['rid'], {}), listed); r['shown'] = r['public'] or bool(r['source_public']); r['full'] = r['contents'] == room_rules.FULL
            if bad: wrong.append('%s: %s' % (r['rid'], bad))
            r['name'], r['number'] = texts.room(r['id'], r['native'], r['shown'], r['storey']), texts.number(r['id']) if r['shown'] else 'n/a'
        lost = sorted(set(given) - used); wrong += ['%s: no such room in the model' % k for k in lost if given[k].get('contents') != room_rules.BLANK or 'publicSource' in given[k]]
        if wrong: sys.exit('values of rooms (work/build/rooms_en.csv or "rooms" in web_config.json):\n  ' + '\n  '.join(wrong))
        if none: print('  rooms without an outline (no list, open walls):', none)
        self.number = {r['id']: r for r in out}; lost = [n for n in CFG['voids'] if n not in self.number]
        if lost: sys.exit('"voids" in web_config.json names rooms that the model does not have: %s' % lost)
        for r in out: r['void'] = r['id'] in CFG['voids']
        return out

    @staticmethod
    def floor(r, x, y): return r['z0']

    def room_at(self, x, y, z=None, level=None):
        if z is None and level is None: return None
        L = [r for r in self.rooms if (r['low'] - .4 <= z <= r['top'] + .3 if level is None else r['level'] == level) and shapely.contains_xy(r['tol'], x, y)]
        return min(L, key=lambda r: r['g'].area) if L else None


def axis(q, M=None):
    """Middle, direction and half length of an upright flat body (window, door leaf, screen) in plan; the glass alone decides where there is some."""
    P = [p[1][np.unique(p[4])] for p in q.prims]; clear = [p[1][np.unique(p[4])] for p in q.prims if M is not None and M[p[0]].get('alphaMode') == 'BLEND']; P = np.concatenate(clear or P).astype('f8'); X = np.c_[P[:, 0], -P[:, 2]]; c = X.mean(0); w, v = np.linalg.eigh(np.cov((X - c).T)); u = v[:, 1]; t = (X - c) @ u; return c + u * (t.min() + t.max()) / 2, u, (t.max() - t.min()) / 2


def beside(M, q):
    """Rooms on the two sides of a door leaf or screen that has no host wall, by its place."""
    c, u, _ = axis(q, M.src); n = np.array([-u[1], u[0]]); o = []
    for side in (-1, 1): o.append(next((r for s in (.4, .8, 1.3, 1.8) if (r := M.room_at(*(c + n * side * s), level=q.show))), None))
    return o


class Element:
    """One element of the export: bounds in the frame of the model (x, y, z up)."""
    def __init__(self, M, e, prims):
        self.e, self.p, self.prims = e, e['p'], prims; self.rid = self.p['RegistryId']; self.key = self.rid.replace(PRE, ''); self.set = self.p['WorkSet'][:2]; self.region = REGION[self.set]; self.text = M.text(e); self.part = self.p['Part']; self.rooms, self.outer, self.cuts, self.through, self.shut = [], False, None, True, False      # through: a room on both sides (doors and windows)
        self.lo, self.hi = bounds(prims); self.a = (self.lo[0], -self.hi[2], self.lo[1]); self.b = (self.hi[0], -self.lo[2], self.hi[1]); self.storey = M.storey(e, self.a[2]); self.show = show(self.storey); self.thing, self.where, self.low = texts.split(self.part)
        self.shell = self.region == 'shell' and self.p['Building'] in CFG['own'] and self.storey != 'site'      # outer fabric of one of the buildings
        self.inside = self.region in ('inside', 'finish', 'furnish') and self.show is not None; self.kind = None; self.doubt = None
        self.above = self.region in ('inside', 'finish', 'furnish') and self.show is None and self.storey != 'site' and self.p['Building'] in CFG['own']      # inside of a tower, dome or roof: its storey has no floor of its own in the viewer


def door_sides(M, e):
    """The two rooms a door stands between, and its place: (sides, centre, direction of the wall, width, height, base)."""
    h = M.by[e['host']]; c, u = data.on_wall(h, e['offset']); n = np.array([-u[1], u[0]]); w = M.size(e); w = (w[0] or 1.0, w[1] or 2.1)
    k = M.storey(e); S = []; said = [M.number.get(e['p'].get('Room' + i)) for i in 'AB']
    for s in (1, -1): S.append(next((r for d in (.2, .35, .5, .7, .9, 1.2, 1.5) if (r := M.room_at(*(c + s * n * d), level=show(k)))), None))
    if any(said) and {id(r) for r in said} != {id(r) for r in S}: S = said if not (S[0] and S[0] is said[1] or S[1] and S[1] is said[0]) else said[::-1]      # the rooms written at the door decide, in the order of the sides where that can be seen
    q = e if e.get('level') else h; return S, c, u, w[0], w[1], M.height.get(q.get('level'), STOREYS[k]['elevation']) + ((h.get('base_offset') or 0) + (e.get('sill') or 0) + (M.value(e, 'Floor Offset') or 0)) / 1000      # sill and Floor Offset of a door family count from the foot of the wall


def find_rooms(M, L):
    """Rooms of every element: doors and windows by their two sides, walls by what they border, everything else by where most of its corners stand."""
    numbers = {r['id']: r for r in M.rooms}; walls = [(r, r['g'].buffer(.12)) for r in M.rooms if r['area']]; M.high = []; flat = [q for q in L if q.e['category'] in ('floor', 'roof')]; hosted = lambda q: q.e.get('host') in M.by and M.by[q.e['host']].get('start'); twin = {}
    for q in L:
        if q.e['category'] == 'door' and hosted(q): twin[q.p['RegistryId']] = door_sides(M, q.e)[0]
    for e in M.by.values():
        if e['category'] == 'door' and e.get('host') in M.by and M.by[e['host']].get('start'): twin.setdefault(e['p'].get('RegistryId'), door_sides(M, e)[0])      # plain openings have no body of their own
    for q in L:
        if q.show is None or q.region == 'roof': continue
        cat = q.e['category']; low = q.low
        if cat in ('door', 'window') and hosted(q) or q.p['RegistryId'] in twin or cat == 'component' and re.search(r'^(?:jib |period |glazed |white panelled |arched glazed )*(?:double )?door\b|^window from', low):
            S = twin.get(q.p['RegistryId']) or (door_sides(M, q.e)[0] if hosted(q) else beside(M, q)); q.through = all(S) and S[0] is not S[1] and not any(r['open'] for r in S); q.rooms = [r for r in S if r]; q.shut = CFG['privateDoors'] == 'shut' and any(not r['public'] for r in q.rooms); continue
        if not q.inside: continue
        if cat == 'wall' and q.region == 'inside':
            c, u, h = axis(q); g = LineString([c - u * h, c + u * h]).buffer(.3); q.rooms = [r for r, w in walls if min(q.b[2], r['top']) - max(q.a[2], r['low']) > .5 and w.intersects(g) and w.intersection(g).area > .02]; continue
        if cat in ('stair', 'beam', 'roof') or cat == 'floor' and q.region == 'inside' and 'finish' not in low or 'lift car' in low: continue
        P = np.concatenate([p[1][np.unique(p[4])] for p in q.prims]); P = P[::max(1, len(P) // 300)]; best = []; own = [r for r in (numbers.get(str(q.p.get(k) or '')) for k in ('RoomA', 'RoomB')) if r] if cat == 'component' else []
        for r in M.rooms:
            if r['level'] != q.show or q.b[2] < r['low'] - .5 or q.a[2] > r['top'] + 1.5: continue
            under = (q.region == 'furnish' or re.search(room_rules.RAILS, low)) and not room_rules.reaches(q.a[2], r['top'])      # it stands on a landing or gallery above this low room
            if under and not re.search(room_rules.HANGS, low): continue
            n = int(shapely.contains_xy(r['near'], P[:, 0], -P[:, 2]).sum())
            if n: best.append((not under, n, int(shapely.contains_xy(r['tol'], P[:, 0], -P[:, 2]).sum()), -(r['area'] or 0), r['id'], r))      # as many points near two rooms: the one whose outline holds more of them
        if best: q.rooms = [max(best, key=lambda k: k[:5])[5]]
        if cat == 'component' and (not best or q.rooms[0]['void'] or best and not max(best, key=lambda k: k[:5])[2]):      # a lamp high up in a room over two storeys: its height is that of the storey above, where no room holds it
            x, y = float(P[:, 0].mean()), float(-P[:, 2].mean()); fits = lambda r: r['measured'] and q.b[2] <= r['top'] + .05; tall = [r for r in M.rooms if r['area'] and not r['void'] and r['level'] != q.show and r['z0'] < q.a[2] and (fits(r) or re.search(room_rules.HANGS, low)) and shapely.contains_xy(r['tol'], P[:, 0], -P[:, 2]).all()]
            tall = [r for r in tall if fits(r) or not any(f.a[0] < x < f.b[0] and f.a[1] < y < f.b[1] and f.b[2] > r['z0'] + .5 and f.a[2] < q.a[2] and room_rules.over(x, -y, np.concatenate([k[1][k[4]] for k in f.prims]), r['z0'] + .5, q.a[2]) for f in flat)]      # higher than the room list says, or no height there: a lamp with no floor between it and that of the room (high part of a sloping ceiling)
            if tall: q.rooms = [max(tall, key=lambda r: r['z0'])]; M.high.append('%s: %s' % (q.key, q.rooms[0]['rid']))
        inner = [r for r in own if r['full'] and r['low'] - .1 <= q.a[2] and q.b[2] <= r['top'] + .3 and shapely.contains_xy(r['tol'], P[:, 0], -P[:, 2]).all()]      # cornices and beams end a little above a height measured to the beams
        if inner: q.rooms = inner                                               # the native model names an open room, and the part lies wholly inside its outline and height
        elif own and all(r['level'] == q.show and shapely.contains_xy(r['near'].buffer(1), P[:, 0], -P[:, 2]).any() for r in own):      # the native model names the room, and the part stands at it
            if any(r['full'] for r in own) and q.rooms and not q.rooms[0]['full']: q.doubt = '%s: the native model says %s, but it stands in %s, which is closed' % (q.key, own[0]['rid'], q.rooms[0]['rid'])      # never out of a closed room by a word alone
            else: q.rooms = own
    doors = {q.key: q for q in L if q.e['category'] == 'door' or re.search(r'\bdoor\b', q.low)}; none = [i for i in CFG['shutDoors'] if i not in doors]
    if none: sys.exit('shutDoors of web_config.json names doors that the model does not have: %s' % none)
    for i in CFG['shutDoors']: doors[i].shut = True                             # nothing is modelled behind them
    for q in L: q.rooms = list({r['id']: r for r in q.rooms}.values()); q.private = bool(q.rooms) and not any(r['full'] for r in q.rooms) and q.region in ('finish', 'furnish') or q.region == 'furnish' and not q.p['Public']


def kind_of(q, M):
    """Kind of an element (table KINDS of elements.py): element code, element word of the family, then the exceptions of the house, the native tool and the patterns."""
    if q.kind is None:
        out = q.p['Building'] in OUTB; region = 'site' if not q.shell and not q.inside and q.region != 'roof' else q.region; key = q.key + ' ' + q.text
        q.kind = next((k for p, k in CFG['kinds'] if re.search(p, q.text) or re.search(p, key)), None) or elements.native(region, q.e['category'], q.text, q.through and len(q.rooms) > 1, out); q.guess = False
        if q.kind is None: rules = elements.RULES['inside' if region == 'finish' else region]; q.kind = elements.find(rules, q.text); q.guess = rules[-1][0] == '.' and elements.find(rules[:-1], q.text) is None      # no word of the table fits: only the last rule caught it
        named = M.kind(q.e)[0] or M.tool_type(q.e); code = q.p.get('ElementCode') or None
        if elements.candidates(named, code): q.kind = elements.decide(named, code, q.kind, region, q.text); q.guess = False      # the element code first, then the element word of the family
        if q.private and q.region == 'furnish': q.kind = 'closed room'
        if q.kind == 'floor finish' and q.storey in CFG['onGround']: q.kind = 'floor finish on the ground'
        if out and q.kind == 'free wall': q.kind = 'outer wall'
        if q.kind == 'inner door' and len({bool(r['open']) for r in q.rooms}) == 2: q.kind = 'outer door'      # between a room and an open porch or loggia
    return q.kind


def classify(q, M):
    """(category, name, role, cutaway, environment, IFC class, scope, place)."""
    kind = kind_of(q, M); nat, low, thing, where = q.e['category'], q.low, q.thing, q.where; small = re.search(SMALL, low); out = q.p['Building'] in OUTB
    if kind is None: return 'unclassified', thing, 'decoration', 'enclosure', 'unknown', 'IfcBuildingElementProxy', 'site', where
    cat, _, ifc = elements.KINDS[kind][:3]; decor = 'decoration' if small or cat == 'furniture' and re.search(elements.LOOSE, q.text) else elements.ROLE.get(cat, 'decoration'); base = q.rooms[0]['z0'] if len(q.rooms) == 1 else STOREYS[q.storey]['elevation']
    if cat in ('ornament', 'wall-ornament') and re.match(r'pedestals? (?!base|feet|cap)', low) and q.b[2] - q.a[2] > .5 and all(.2 < q.b[i] - q.a[i] < 2.5 for i in (0, 1)): decor = 'interior-wall'      # the foot of a column or statue is as solid as the column
    if CFG['smallBuildingFloors'] and out and elements.ground_floor(kind, low, q.a, q.b, base): return cat, thing, 'floor', 'interior', 'exterior', ifc, 'building' if q.shell else 'site', where
    if not q.shell and not q.inside and q.region != 'roof':                # garden, streets, gate, small buildings, neighbours
        role = 'context' if q.p['Building'] == 'Context' and cat == 'context-building' else 'door' if cat == 'door' else 'terrain' if nat == 'toposolid' and decor == 'context' else decor      # the gate stands open to walkers; a planted bed that is part of the ground carries them
        return cat, thing, role, 'enclosure', 'boundary' if out and cat in ('window', 'door', 'exterior-wall') else 'interior' if q.above else 'exterior', ifc, 'surroundings' if q.p['Building'] == 'Context' else 'building' if q.above else 'site', where
    if q.shell:
        if nat == 'wall' and q.inner: q.kind = 'inner wall'; return 'interior-wall', 'Inner wall', 'interior-wall', 'interior', 'interior', 'IfcWall', 'building', where
        role = ('door' if q.shut else 'decoration') if cat == 'door' else decor; big = (q.b[0] - q.a[0]) * (q.b[1] - q.a[1]) > 4
        cut = 'overhead' if cat in ('roof', 'skylight', 'canopy', 'chimney', 'gutter', 'light-fixture', 'ceiling', 'vault', 'ceiling-ornament') or cat == 'slab' and 'roof' in low else 'interior' if cat in ('slab', 'landing', 'stair') and big and 'balcony' not in low else 'enclosure'      # a balcony goes with its wall; terraces, loggia floor and outer stairs stay in Dollhouse as every floor does
        if cut == 'interior' and any(re.search(k, q.key + ' ' + low) for k in CFG['shell']): cut = 'enclosure'      # e.g. the floors of a lantern on a dome: they go with it
        if any(re.search(k, q.key + ' ' + low) for k in CFG['inner']): cut = 'interior'      # e.g. a glass shaft in a light court
        return cat, thing, role, cut, 'boundary' if cat in ('window', 'door', 'exterior-wall') else 'exterior', ifc, 'building', where
    if q.region == 'roof': return cat, thing, 'decoration' if cat == 'door' else decor, 'enclosure' if cat in ('window', 'door', 'exterior-wall') else 'overhead', 'exterior', ifc, 'building', where
    role = ('door' if q.shut and 'lift' not in low else 'decoration') if cat == 'door' else decor; role = 'door' if 'lift door' in low else 'decoration' if cat == 'floor-finish' and nat == 'component' else 'floor' if kind == 'base slab' else role      # the base slab carries, a footing does not
    cut = 'overhead' if cat in ('ceiling', 'vault', 'ceiling-ornament', 'beam', 'roof') or cat == 'light-fixture' and (q.a[2] > base + 1.2 or not q.rooms) else 'interior'
    if cut == 'interior' and q.a[2] > base + 2.35 and cat not in ('foundation', 'slab', 'landing', 'floor-finish', 'stair', 'balustrade', 'lift', *hanging.WALLS): cut = 'overhead'      # what hangs or sits above the heads goes with the ceiling; an inner wall stays, with its lintels, doors and linings
    if cut == 'interior' and cat in ('slab', 'floor-finish') and q.a[2] > STOREYS[q.storey]['elevation'] + 2.35: cut = 'overhead'      # the floor of a loft that has no storey of its own would cover the rooms below it
    if cut == 'interior' and (q.outer or cat == 'shading-device' or any(re.search(k, q.key + ' ' + low) for k in CFG['shell'])): cut = 'enclosure'
    if cat in ('window', 'door') and not q.through and 'lift' not in low: cut = 'enclosure'      # before the open air
    if any(re.search(k, q.key + ' ' + low) for k in CFG['inner']): cut = 'interior'
    if q.key in CFG['passable']: role = 'decoration'
    if q.private and q.region == 'furnish': thing = texts.NEUTRAL.get(cat, 'Furniture')
    return cat, thing or cap(kind), role, cut, 'interior', ifc, 'building', where


# ---------------------------------------------------------------- what the requirements ask for
def corners(q): return np.concatenate([p[1][np.unique(p[4])] for p in q.prims]).astype('f8')


def faces(q):
    """Triangles (x, y, z up), their unit normals and areas."""
    T = np.concatenate([p[1][p[4]] for p in q.prims]).astype('f8'); T = np.stack([T[..., 0], -T[..., 2], T[..., 1]], 2); N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); A = np.linalg.norm(N, axis=1); k = A > 1e-9; return T[k], N[k] / A[k, None], A[k] / 2


def plan_sides(q):
    """Long and short side of the smallest turned rectangle round the plan of an element."""
    P = corners(q); g = shapely.oriented_envelope(shapely.MultiPoint(np.c_[P[:, 0], -P[:, 2]]).convex_hull)
    if g.geom_type != 'Polygon': return (g.length, 0.)
    c = np.array(g.exterior.coords); d = sorted((np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[1]))); return d[1], d[0]


def stated(q):
    """Thickness in metres the join of the house gives a body (parameter Thickness, mm), or None."""
    v = q.p.get('Thickness'); return v / 1000 if isinstance(v, (int, float)) and v > 0 else None


def thickness(q):
    """Thickness of an upright body that was not drawn as a wall: from its parameter, else measured: twice its volume by the area of its two long sides, without ends and reveals; a bent body, that does not fill its box, by all its upright faces. At most the short side of its plan."""
    if stated(q): return stated(q)
    T, N, A = faces(q); long, short = plan_sides(q); V = abs(np.einsum('ij,ij->i', T[:, 0] - T[0, 0], np.cross(T[:, 1] - T[0, 0], T[:, 2] - T[0, 0])).sum() / 6); block = V > .7 * long * short * (q.b[2] - q.a[2]); up = abs(N[:, 2]) < .3
    if not up.any(): return short
    turn = np.arctan2(N[up, 1], N[up, 0]) * 2; w = A[up]; side = max((w * (np.cos(turn - k) > .97)).sum() for k in np.radians(np.arange(0, 360, 5)))      # both sides of a wall look the same way: doubled angle
    t = 2 * V / (side if block or side > .55 * w.sum() else w.sum()); return t if .005 < t < short else short


def treads(q):
    """Number of risers, riser, tread and width of a stair drawn as a body: from the heights and places of its level faces. One step alone has no riser and tread of a flight."""
    T, N, A = faces(q); up = N[:, 2] > .98; z = np.round(T[up].mean(1)[:, 2], 2); H = []
    for h in np.unique(z):
        k = z == h
        if A[up][k].sum() < .05: continue
        if H and h - H[-1][0] < .05: H[-1] = (h, np.concatenate([H[-1][1], T[up][k]]))
        else: H.append((h, T[up][k]))
    if not H: return None, None, None, None
    if len(H) == 1: return 1, None, None, plan_sides(q)[0]
    P = [k.reshape(-1, 3)[:, :2] for _, k in H]; c = np.array([(k.min(0) + k.max(0)) / 2 for k in P]); d = np.diff(c, axis=0); s = np.hypot(*d.T); w = [np.ptp(p @ np.array([-v[1], v[0]]) / n) for p, v, n in zip(P, d, s) if n > .05]
    return len(H), (H[-1][0] - H[0][0]) / (len(H) - 1), float(np.median(s)), float(np.median(w)) if w else None


def rises(q, n, r):
    """Do the risers fill the height of the body (rule R11)? A body that goes into the ground, or a part of a stair, has no riser height that says so."""
    h = q.b[2] - q.a[2]; return bool(n and r) and min(abs(n * r - h), abs(n * r - h - r)) < .019


def flight(e):
    """Risers, riser, tread, width and form of a native stair. One drawn riser by riser ("sketch") says all by its lines; its fields riser and tread are only the default of the tool then."""
    S = e.get('sketch'); S = json.loads(S) if isinstance(S, str) else S or []; L = [np.array(k['riser']) / 1000 for k in S if k.get('riser')]
    if len(L) > 1:
        c = np.array([k.mean(0) for k in L]); d = np.diff(c, axis=0); a = np.unwrap([math.atan2(k[1][1] - k[0][1], k[1][0] - k[0][0]) for k in L], period=math.pi); turn = abs(math.degrees(a[-1] - a[0])); return len(L), e['height'] / 1000 / len(L), float(np.median(np.hypot(*d.T))), float(np.median([np.hypot(*(k[1] - k[0])) for k in L])), 'HALF_TURN_STAIR' if turn > 135 else 'QUARTER_TURN_STAIR' if turn > 45 else 'STRAIGHT_RUN_STAIR'
    if not (e.get('riser') and e.get('tread') and e.get('height')): return None
    n = round(e['height'] / e['riser']); return n, e['height'] / 1000 / n, e['tread'] / 1000, e['width'] / 1000 if e.get('width') else None, 'STRAIGHT_RUN_STAIR'


def hinge(M, q):
    """(opening direction, side of the wall the leaf opens to, 0 if not known), as the leaf stands in the model: seen from the side the leaf opens away from. Only an open leaf shows it; a closed one says nothing, unless the house knows the hinge ("hinges" in web_config.json)."""
    e = q.e; two = M.value(e, 'Leaves') == 2 or M.value(e, 'Double') is True or M.operation.get(M.kind(e)[0]) == 'double-swing' or re.search(CFG['twoLeaves'], q.text + ' | ' + str(M.kind(e)[1]).lower())
    none = 'DOUBLE_DOOR_SINGLE_SWING' if two else 'NOTDEFINED'
    if e['category'] != 'door' or M.operation.get(M.kind(e)[0]) != 'swing' and not two or not (M.by.get(e.get('host')) or {}).get('start'): return none, 0
    _, c, u, w, _, _ = door_sides(M, e); P = corners(q); X = np.c_[P[:, 0], -P[:, 2]] - c; n = np.array([-u[1], u[0]]); d, a = X @ n, X @ u; k = abs(d) > (M.layer(M.by[e['host']]) or .2) / 2 + .3
    if k.sum() >= 4: s, h = np.sign(d[k].mean()), np.sign(a[k].mean())
    else:                                                                   # closed leaf: only where the plan or a photograph shows its hinge
        s, h = known_leaf(M, e, u, n)
        if not s or not h: return none, 0
    return none if two else 'SINGLE_SWING_RIGHT' if s == h else 'SINGLE_SWING_LEFT', int(s)


def door_axes(M, q):
    """Turn from the axes of the body to those of the door (glTF: x along the wall, -z the way the leaf opens), as IFC wants them."""
    _, _, u, *_ = door_sides(M, q.e); d = np.array([-u[1], u[0]]) * (q.way or 1); z = np.array([-d[0], 0, d[1]]); A = np.eye(4); A[:3, :3] = q.T[:3, :3].T @ np.stack([np.cross([0, 1, 0], z), [0, 1, 0], z], 1)
    if not q.way and (A[0, 0] < -.01 or abs(A[0, 0]) <= .01 and A[2, 0] < 0): A[:, [0, 2]] *= -1      # direction not known: equal bodies keep equal axes
    return A


LEAVES = {}
LISTED = data.aliases(WORK / 'references/manifest.json', WS)                       # record of a reference -> its numbers in the source list
DATES = {**LISTED[1], **CFG['sourceDates']}                                   # year for which a source shows the building
SECRET = re.compile(CFG.get('closedIds') or '(?!)', re.I)                      # words for the use of a closed room that must not stay in an id


def known_leaf(M, e, u, n):
    """(side the leaf opens to along n, end of the opening with the hinge along u) as +1 or -1, or 0. "hinges" of web_config.json names the list of the workspace: mark -> (room the leaf opens into, compass side of the hinge) or (direction of the leaf, direction of the hinge)."""
    if CFG.get('hinges') and not LEAVES: mod, name = CFG['hinges'].split(':'); q = getattr(importlib.import_module(mod), name); LEAVES.update(q() if callable(q) else q); LEAVES.setdefault('', None)
    v = LEAVES.get(e.get('mark')) or LEAVES.get(e['p'].get('RegistryId'))
    if not v or not v[0] or not v[1]: return 0, 0
    way = {'e': (1, 0), 'w': (-1, 0), 'n': (0, 1), 's': (0, -1)}; h = np.sign(np.dot(way.get(v[1], v[1]), u).round(3))
    if not isinstance(v[0], str): return np.sign(np.dot(v[0], n).round(3)), h
    S = [r and r['id'] for r in door_sides(M, e)[0]]; return (1 if S[0] == v[0] else -1 if S[1] == v[0] else 0), h


def dimensions(M, q):
    """Dimensions the sheet "Attributes" asks for, by category. Drawn values where the native element has them, else measured on the body; "unknown" where neither says it."""
    cat, nat, e = 'slab' if q.kind == 'base slab' else q.c[0], q.e['category'], q.e; h = q.b[2] - q.a[2]; o = OrderedDict(); n3 = lambda v: round(float(v), 3) if v is not None and np.isfinite(v) and v > 5e-4 else 'unknown'
    if cat in ('exterior-wall', 'interior-wall', 'retaining-wall'): o['thickness'], o['height'] = n3(M.layer(e) if nat in ('wall', 'floor') and M.layer(e) else thickness(q)), n3(h)
    if cat in ('column', 'balustrade', 'fence'): o['height'] = n3(h if cat == 'column' or h < (2.5 if cat == 'fence' else 1.6) else None)                      # the extent of a railing on a stair is not its height
    if cat == 'slab': o['thickness'] = n3(M.layer(e) if nat == 'floor' and M.layer(e) else stated(q) or h)      # the body may hang down at its edge
    if cat == 'skylight':                                                   # width along the slope lines, height up the slope; a flat pane: long and short side
        T, N, A = faces(q); d = (N[:, :2] * (A * (N[:, 2] > .05))[:, None]).sum(0); k = np.hypot(*d) / max((A * (N[:, 2] > .05)).sum(), 1e-9); a, b = plan_sides(q)
        if k > .1: d /= np.hypot(*d); P = corners(q)[:, [0, 2]] * (1, -1); a, b = np.ptp(P @ np.array([-d[1], d[0]])), np.hypot(np.ptp(P @ d), h)
        elif h > .5: b = h
        o['overallWidth'], o['overallHeight'] = n3(a), n3(b)
    if cat in ('door', 'window', 'gate'):
        w = M.size(e) if nat in ('door', 'window') else (None, None); o['overallWidth'], o['overallHeight'] = n3(w[0] or plan_sides(q)[0]), n3(w[1] or h)
        if cat == 'window': H = M.by.get(e.get('host')); z = STOREYS[q.storey]['elevation'] if q.storey != 'site' else None; s = q.a[2] if H is None or H.get('level') not in M.height else M.height[H['level']] + (e.get('sill') or 0) / 1000; o['sillHeight'] = round(max(0., float(s - z)), 3) if z is not None else round((e.get('sill') or 0) / 1000, 3)
        if cat in ('door', 'gate'): o['operationType'], q.way = hinge(M, q)
    if cat == 'roof':
        T, N, A = faces(q); up = N[:, 2] > .08
        if up.any(): p = np.degrees(np.arccos(np.clip(N[up][:, 2], -1, 1))).round(); v = np.unique(p); o['pitchAngle'] = float(v[np.argmax([A[up][p == k].sum() for k in v])])
    if cat == 'stair':
        n, r, w, wide, q.form = flight(e) or (*treads(q), None) if nat == 'stair' else (*treads(q), None)
        o['numberOfRisers'], o['riserHeight'], o['treadLength'], o['stairWidth'] = int(n) if n else 'unknown', n3(r if rises(q, n, r) else None), n3(w), n3(wide)
    if cat == 'plant': a, b = plan_sides(q); o['height'], o['crownDiameter'], o['species'] = round(float(h), 2), round(float((a + b) / 2), 2), texts.species(q.p['Part'])
    return o


def main_material(M, q):
    """The material that shows most; glass only where there is nothing else."""
    A = Counter()
    for m, P, _, _, F in q.prims:
        T = P[F].astype('f8'); s = M.src[m]; A[s.get('alphaMode') == 'BLEND', M.material(s.get('name') or '')] += float(np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1).sum())
    L = [k for k in A if not k[0]] or list(A); return max(L, key=lambda k: A[k])[1] or 'unknown'


def original(r):
    """Name of a room on the source plan, from the table ORIGINAL of texts.py (number in the model -> name); never for a room that is not public and has no public source."""
    return getattr(texts, 'ORIGINAL', {}).get(r['id'], 'n/a') if r['shown'] else 'n/a'


def outbuildings(L):
    """{storey: rooms} of the small buildings, from the floors, walls and doors that are drawn (room_rules.small_rooms); one without an outline if they enclose nothing."""
    out = {}
    for s in sorted({CFG['own'][b][0] for b in OUTB}):
        F = [q for q in L if q.storey == s]; plan = lambda q: walk_limits.footprint(walk_limits.triangles(q.prims)); used = set(); b = room_id(s, '0', False)[:-3]; out[s] = []
        if not F: continue
        floors = [(q.key, Polygon(np.array(q.e['boundary']) / 1000) if q.e.get('boundary') else plan(q), q.b[2], bool(q.e.get('boundary'))) for q in F if q.c[0] in ('slab', 'foundation', 'floor-finish')]; walls = [(q.key, plan(q), q.a[2], q.b[2]) for q in F if q.c[0] in ('exterior-wall', 'interior-wall', 'retaining-wall', 'window', 'door', 'gate')]
        R = room_rules.small_rooms(floors, walls) or [[None, None, None, None]]
        for key, g, z, h in R: n = '000' if len(R) == 1 else room_rules.free_number('', key, True, used); used.add(n); out[s].append(dict(rid=b + n, g=g, z0=z, h=h, floor=key in {f[0] for f in floors}))
        for q in F:                                                         # the gate of a garden is solid; the door of a small building is open to visitors if there is a floor behind it
            if q.c[0] != 'door': continue
            q.small = beside_small(q, out[s]); q.opens = CFG['privateDoors'] == 'open' and not q.shut and all(r['floor'] for r in q.small)
            if q.opens: q.c = (*q.c[:2], 'decoration', *q.c[3:])
    return out


def beside_small(q, R):
    """Rooms of a small building that a part belongs to: a door to those on its two sides, everything else to the nearest."""
    P = corners(q); c = Point(float(P[:, 0].mean()), float(-P[:, 2].mean())); far = lambda r: r['g'].distance(c) if r['g'] else 0
    return [r for r in sorted(R, key=far) if far(r) < .45][:2] if q.c[0] == 'door' and min(map(far, R)) < .45 else [min(R, key=far)]


def rooms_block(M, L):
    """rooms of bim.json: every room with its outline. One that is not open and has no public source is called "Not public" and says nothing else about itself."""
    out = []; top = defaultdict(lambda: (0., None))
    for q in L:                                                             # the covering that takes most of the floor
        if len(q.rooms) == 1 and q.c[0] == 'floor-finish' and q.e['category'] == 'floor': a = Polygon(np.array(q.e['boundary']) / 1000).area if q.e.get('boundary') else 0; top[q.rooms[0]['rid']] = max(top[q.rooms[0]['rid']], (a, main_material(M, q)), key=lambda k: k[0])
    ring = lambda r: np.round(np.array(r.coords)[:-1], 3).tolist(); ways = []
    for e in M.by.values():                                                 # passages without a leaf
        if e['category'] == 'door' and (M.by.get(e.get('host')) or {}).get('start') and re.search('[Oo]pening|[Pp]ortal', e['p']['Part'] + str(M.kind(e)[0])): _, c, u, w, _, z = door_sides(M, e); t = (M.layer(M.by[e['host']]) or .2) / 2 + .05; ways.append((LineString([c - u * w / 2, c + u * w / 2]).buffer(t, cap_style=2), z, (c, u, w)))
    for r in M.rooms:
        s = STOREYS[r['storey']]
        g = max(getattr(r['g'], 'geoms', [r['g']]), key=lambda p: p.area); g = shapely.geometry.polygon.orient(g); q = OrderedDict(id=r['rid'], storeyId=r['storey'], buildingId=s['building'], number=r['number'], name=r['name'], originalName=original(r), kind='outdoor' if r['open'] else 'room', public=r['public'], contents=r['contents'], netFloorArea=round(r['g'].area, 2), clearHeight=round(r['z1'] - r['z0'], 3), floorZ=round(r['z0'], 3), polygon=ring(g.exterior))
        if r['source_public']: q['publicSource'] = r['source_public']
        if r['source'] and r['shown']: q['sourceArea'] = float(r['source'])
        if g.interiors: q['holes'] = [ring(h) for h in g.interiors]
        if r['void']: q['kind'] = 'void'; out.append(OrderedDict((k, q[k]) for k in room_rules.VOID if k in q)); continue      # only the outline of a gap in the floor: no area, height or volume
        c = next((v for k, v in CFG['coverings'] if re.search(k, top[r['rid']][1] or '')), None); r['asks'] = {k: v for k, v, a in (('areaType', CFG['areaTypes'].get(r['id']), 'A82'), ('floorCovering', c, 'A83')) if v and r['shown'] and r['full'] and not (a in CFG['ownerApproved'] and q.setdefault(k, v))}      # published only after a written approval of the owner: in web_build/private_report.json
        near = [w for w in ways if abs(w[1] - r['z0']) < .6]; q['polygon'] = data.cut(q['polygon'], [w for *_, w in near]); walls, others = ([data.hull(np.c_[P[:, 0], -P[:, 2]]) for k in L if k.c[0] in C and k.b[2] > r['z0'] + .3 and k.a[2] < r['z0'] + 1.5 and k.b[0] > g.bounds[0] - .3 and k.a[0] < g.bounds[2] + .3 and k.b[1] > g.bounds[1] - .3 and k.a[1] < g.bounds[3] + .3 for P in (np.concatenate([p[1] for p in k.prims]),)] for C in (('exterior-wall', 'interior-wall', 'window', 'door', 'wall-finish'), ('chimney', 'column', 'cabinet', 'fireplace')))
        q['sides'] = ', '.join(data.said(q['polygon'], r['drawn'], r['said'], r['id']) if r['said'] else data.outline_sides(q['polygon'], walls, others, [w[0] for w in near]))
        over = [k for k in L if k.c[0] in ('ceiling', 'vault') and len(k.rooms) == 1 and k.rooms[0] is r]; q['ceilingShape'] = r['ceiling'] or data.ceiling_shape([faces(k)[1:] for k in over], r['g'].area)
        if q['ceilingShape'] not in ('flat', 'unknown') and r['lowest'] is not None: q['clearHeightHighest'] = q.pop('clearHeight'); q['clearHeightLowest'] = round(r['lowest'] - r['z0'], 3)      # as the package says
        elif q['ceilingShape'] not in ('flat', 'unknown') and over:
            T, N, _ = (np.concatenate(v) for v in zip(*map(faces, over))); z = T[N[:, 2] < -.25][..., 2]; q.pop('clearHeight'); q['clearHeightLowest'], q['clearHeightHighest'] = round(max(0., float(z.min()) - r['z0']), 3), round(float(z.max()) - r['z0'], 3)
            if q['ceilingShape'] == 'mixed' and q['clearHeightLowest'] < .05: q.pop('clearHeightLowest')      # the underside of a stair or a face that reaches the floor: not the lowest ceiling
        out.append(q)
    for s, R in M.small.items():                                            # small buildings: closed, every room blank
        for r in R: out.append(OrderedDict(id=r['rid'], storeyId=s, buildingId=STOREYS[s]['building'], number='n/a', name=texts.CLOSED, originalName='n/a', kind='room', public=False, contents=room_rules.BLANK, ceilingShape='unknown', **({'netFloorArea': round(r['g'].area, 2), 'floorZ': round(r['z0'], 3), 'polygon': np.round(np.array(shapely.geometry.polygon.orient(r['g']).exterior.coords)[:-1], 3).tolist()} if r['g'] else {}), **({'clearHeight': round(r['h'], 2)} if r['h'] else {})))
    return out


NEED_ROOM = {'door', 'interior-wall', 'ceiling', 'floor-finish', 'wall-finish', 'skirting', 'furniture', 'chair', 'table', 'bench', 'desk', 'cabinet', 'shelving'}


NEED_INSIDE = {'light-fixture', 'ornament', 'wall-ornament', 'ceiling-ornament', 'curtain', 'fireplace', 'fixed-furnishing', 'sanitary-fixture', 'sculpture', 'painting', 'sign-or-clock', 'hvac-equipment', 'equipment', 'lift', 'skylight'}      # the same, but these also stand outside


def floors_of(q):
    """Floors of the viewer that show an element, its own first. A storey without a floor of its own (towers, dome) goes with the highest floor below it."""
    refs = storeys(q); up = [k for k in STOREYS if show(k) and k in CFG['own'].get(q.p['Building'], []) and STOREYS[k]['elevation'] < STOREYS[q.storey]['elevation']] if q.show is None and q.storey != 'site' else []; return [show(up[-1]) if up else SITE_LEVEL] if q.show is None else [q.show] + [show(k) for k in refs if show(k) and show(k) != q.show and q.inside and (q.c[0] in ('stair', 'balustrade') or min(q.b[2] - STOREYS[k]['elevation'], q.b[2] - q.a[2]) > 1.5)]


def on_pedestals(L, st):
    """A sculpture belongs to the storey of the pedestal it stands on, also where its foot is higher than the next floor, as in a hall over two storeys."""
    feet = [p for p in L if p.inside and p.show and p.c[0] in ('sculpture', 'ornament')]
    for q in L:
        if q.c[0] != 'sculpture' or not q.inside or not q.show: continue
        mid = [(q.a[i] + q.b[i]) / 2 for i in (0, 1)]; under = [p for p in feet if p is not q and abs(p.b[2] - q.a[2]) < .08 and all(p.a[i] < mid[i] < p.b[i] for i in (0, 1)) and STOREYS[p.storey]['elevation'] < STOREYS[q.storey]['elevation'] and p.show != q.show]
        if under: foot = min(under, key=lambda p: STOREYS[p.storey]['elevation']); q.storey, q.show = foot.storey, foot.show; st['sculptures shown with their pedestal'] += 1


def rings(g):
    """Outlines of an area: outer ring, then holes, of every piece."""
    return [np.round(np.array(r.coords), 3).tolist() for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' for r in (p.exterior, *p.interiors) if len(r.coords)]


def fixed_parts(M, L, st, notes):
    """Dollhouse: what is fixed to an outer wall or hangs on something hidden goes with it (hanging.py). A lining along several walls is judged piece by piece."""
    B = []
    for q in L:
        if q.c[6] != 'building': continue
        own = dict(id=q.key, category=q.c[0], floors=floors_of(q), text=q.key + ' ' + q.text, inside=q.inside and q.c[4] == 'interior', said=any(re.search(k, q.key + ' ' + q.low) for k in CFG['shell'] + CFG['inner']), q=q)
        if not q.cuts and (q.c[3] == 'interior' or q.c[3] == 'enclosure' and own['inside'] and not own['said']) and q.c[0] in hanging.LINES | {'interior-wall'} and hanging.pieces(np.concatenate([p[1][p[4]] for p in q.prims])).max() > 0: q.cuts = [q.c[3]] * len(q.prims)      # masonry of several corners of a room, or a lining along several walls, in one body
        for i, p in enumerate(q.prims if q.cuts else ()):
            T = p[1][p[4]].astype('f8')
            if (q.cuts[i] == 'interior' or q.cuts[i] == 'enclosure' and own['inside'] and not own['said']) and q.c[0] in hanging.LINES | {'interior-wall'}: k = hanging.pieces(T); B += [dict(own, role=q.cuts[i], tri=T[k == j], at=(i, k == j)) for j in range(k.max() + 1)]
            else: B.append(dict(own, role=q.cuts[i], tri=T, at=(i, None)))
        if not q.cuts: B.append(dict(own, role=q.c[3], tri=np.concatenate([p[1][p[4]] for p in q.prims]).astype('f8'), at=None))
    zones = [dict(level=r['level'], floor=r['z0'], inside=not r['open'], rings=[list(p.exterior.coords)]) for r in M.rooms if r['area'] and r['level'] and not r['void'] for p in getattr(r['g'], 'geoms', [r['g']])]
    moved, left = hanging.settle(B, zones, (R := [dict(level=r['level'], floor=r['z0'], top=r['z1'], gap=r['void'], rings=rings(p)) for r in M.rooms if r['level'] and not r['open'] for p in getattr(r['g'], 'geoms', [r['g']])])); go = defaultdict(dict)
    lids = defaultdict(list); [lids[id(b['q'])].append(b) for b in B if b['role'] == 'overhead' and b['category'] not in ('roof', 'skylight', 'chimney', 'gutter', 'canopy')]
    for k in lids.values(): k[0]['q'].covered = all(hanging.envelope.covered(b, R) for b in k); st['ceilings with a floor above'] += k[0]['q'].covered
    for b, role, why in moved:
        q = b['q']; st[{'enclosure': 'parts hidden with outer walls', 'overhead': 'parts hidden with ceilings', 'interior': 'inner parts shown again'}[role]] += 1; notes[{'enclosure': 'goes with the outer wall in Dollhouse', 'overhead': 'goes with the ceiling in Dollhouse', 'interior': 'an inner part, shown in Dollhouse'}[role]].append('%s: %s' % (q.key, why))
        if b['at'] is None: q.c = (*q.c[:3], role, *q.c[4:])
        else: i, k = b['at']; g = go[id(q)]; g['q'] = q; F = g.setdefault((i, role), np.zeros(len(q.prims[i][4]), bool)); F |= True if k is None else k
    for g in go.values():
        q = g.pop('q'); prims, cuts = [], []
        for i, p in enumerate(q.prims):
            rest = np.ones(len(p[4]), bool)
            for (j, role), k in g.items():
                if j == i: prims.append((*p[:4], p[4][k])); cuts.append(role); rest &= ~k
            if rest.any(): prims.append((*p[:4], p[4][rest])); cuts.append(q.cuts[i])
        q.prims, q.cuts = prims, cuts
    last_pieces(L, zones, st)
    notes['still hangs in the air in Dollhouse'] = ['%s (%s)' % (b['q'].key, b['floors'][0]) for b in left]; print('  Dollhouse: %d changes of role by the place of the part; still in the air: %d' % (len(moved), len(left)), [b['q'].key for b in left[:8]])


def last_pieces(L, zones, st):
    """Looks at the parts once more as they stand in the finished file, where all faces of an element with one role are joined: a piece of a lining that hangs in the air beside something hidden goes with it."""
    for _ in range(3):
        B = []
        for q in L:
            if q.c[6] != 'building': continue
            roles = q.cuts or [q.c[3]] * len(q.prims); own = dict(id=q.key, category=q.c[0], floors=floors_of(q), text=q.key + ' ' + q.text, inside=q.inside and q.c[4] == 'interior', q=q)
            for role in dict.fromkeys(roles):
                at = [i for i, k in enumerate(roles) if k == role]; T = np.concatenate([q.prims[i][1][q.prims[i][4]] for i in at]).astype('f8'); n = np.repeat(at, [len(q.prims[i][4]) for i in at])
                k = hanging.pieces(T) if role == 'interior' and q.c[0] in hanging.LINES else np.zeros(len(T), int); B += [dict(own, role=role, tri=T[k == j], at=[(i, (k == j)[n == i]) for i in at if (k == j)[n == i].any()]) for j in range(k.max() + 1)]
        hanging.ready(B); lo, hi = np.array([b['lo'] for b in B]), np.array([b['hi'] for b in B]); found = defaultdict(list)
        for b in hanging.hanging(B, zones):
            if b['category'] not in hanging.LINES or any(re.search(k, b['id']) for k in CFG['hanging']): continue
            near = min(((hanging.distance(b, B[k], hanging.NEAR, 0), B[k]['role'] == 'overhead', k) for k in hanging.neighbours(b, lo, hi, hanging.NEAR) if B[k]['role'] != 'interior'), default=(np.inf, 0, 0))
            if near[0] <= hanging.NEAR: found[id(b['q'])].append((b, B[near[2]]['role']))
        if not found: return
        for F in found.values():
            q = F[0][0]['q']; roles = q.cuts or [q.c[3]] * len(q.prims); prims, cuts = [], []; st['last pieces hidden in Dollhouse'] += len(F)
            for i, p in enumerate(q.prims):
                rest = np.ones(len(p[4]), bool)
                for b, role in F:
                    for j, m in b['at']:
                        if j == i: prims.append((*p[:4], p[4][m])); cuts.append(role); rest &= ~m
                if rest.any(): prims.append((*p[:4], p[4][rest])); cuts.append(roles[i])
            q.prims, q.cuts = prims, cuts


def walking_limits(L, limits, st):
    """Solid but invisible: panels along railings and fences, bodies over basins, the edge of the ground, walls of the neighbourhood. The railings themselves are no obstacles, their thin bars would catch the visitor."""
    rails, ground, floors = defaultdict(list), [], []
    for q in L:
        if q.k != 'building':                                                # walls of the neighbourhood: the ground has a slot under them, and of surroundings.glb only the ground is solid
            if q.c[2] == 'exterior-wall': limits['site'] += q.prims; st['limits: walls of the neighbourhood'] += 1
            continue
        if any(re.search(k, q.key) for k in CFG['noPanel']): continue            # a winding stair hardly wider than the visitor: panels along its railing would close it, `limits` has its own
        if q.c[0] in ('balustrade', 'fence'): rails[q.storey] += q.prims
        elif q.c[0] == 'water-feature': limits[q.storey].append(walk_limits.basin(q.prims)); st['limits: basins'] += 1
        elif q.c[2] == 'terrain': ground += q.prims
        elif q.c[2] in ('floor', 'stair', 'exterior-wall'): floors += q.prims
    for i in CFG['limits']:                                                   # open edges that are right in the model: an attic floor that ends under the slope of the roof
        for a, b in zip(i['line'][:-1], i['line'][1:]): limits[i['storey']].append(walk_limits.pane(a, b, i['z'] - .2, i['z'] + i.get('height', 1.2))); st['limits: lines of web_config.json'] += 1
    for k, prims in rails.items(): P = walk_limits.railings(prims); limits[k] += P; st['limits: railings'] += len(P)
    if ground and (P := walk_limits.edge(ground, floors)): limits['site'].append(P); st['limits: edge of the ground'] += 1


def hidden_plate(L, w, st):
    """Stands in for a neighbourhood that is not modelled: the catalog of the viewer names a second file."""
    q = max((q for q in L if q.inside and q.c[0] in ('slab', 'foundation') and q.b[2] - q.a[2] > .15), key=lambda q: (q.b[0] - q.a[0]) * (q.b[1] - q.a[1])); T = np.concatenate([p[1][p[4]] for p in q.prims]).astype('f8'); T = T[np.argmax(np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) * (np.ptp(T[..., 1], axis=1) < .01))].mean(0); z = (q.a[2] + q.b[2]) / 2
    k = 32; g = np.arange((k + 1) ** 2).reshape(k + 1, k + 1); P = np.array([(T[0] + (i / k - .5) * .02, z, T[2] + (j / k - .5) * .02) for i in range(k + 1) for j in range(k + 1)], 'f4'); a, b, c, d = g[:-1, :-1].ravel(), g[:-1, 1:].ravel(), g[1:, 1:].ravel(), g[1:, :-1].ravel()      # fine enough that the compression of the release takes it
    p = (None, P, np.tile(np.array([0, 1, 0], 'f4'), (len(P), 1)), None, np.concatenate([np.c_[a, b, c], np.c_[a, c, d]])); m = w.mesh('anchor', (dict(name='Ground', pbrMetallicRoughness=dict(baseColorFactor=[.4, .4, .38, 1.0], metallicFactor=0, roughnessFactor=1)), *p[1:])); vid = PRE + 'site-anchor'; st['nodes surroundings'] += 1; st['triangles surroundings'] += m[1]
    w.node(vid, m[0], dict(viewer_id=vid, viewer_category='terrain', viewer_role='terrain', viewer_cutaway_role='enclosure', viewer_dollhouse_hidden=False, viewer_floor_ids=[SITE_LEVEL], viewer_room_ids=[], viewer_model_scope='surroundings', viewer_environment='exterior', viewer_source_name='Ground'))


def sills(M, L, limits, st, notes):
    """A walker passes through open doors, so the sill of a door carries nobody. Where the floor stops at the wall, an invisible plate lies under the doorway."""
    small = {q.rid: q.small for q in L if getattr(q, 'opens', False)}; F = [np.concatenate([p[1][p[4]].reshape(-1, 3, 3) for p in q.prims]) for q in L if (q.c[2] in ('floor', 'terrain', 'stair') or q.c[0] == 'foundation' and q.p['Building'] in OUTB) and q.e['category'] not in MOVABLE]; F = np.concatenate(F).astype('f8'); lo, hi = F.min(1), F.max(1)
    steps = [(q.b[2], T) for q in L if q.c[2] == 'stair' for T in [np.concatenate([p[1][p[4]].reshape(-1, 3, 3) for p in q.prims]).astype('f8')]]
    for e in M.by.values():
        if e['category'] != 'door' or not (M.by.get(e.get('host')) or {}).get('start') or not e['p']['RegistryId'] in small and (e['p'].get('Building') in OUTB or REGION[e['p']['WorkSet'][:2]] == 'site'): continue
        s, c, u, wd, _, z = door_sides(M, e); r = small.get(e['p']['RegistryId']); z = max(k['z0'] for k in r) if r else z
        if not any(s) and not r: continue
        k = (lo[:, 0] <= c[0]) & (hi[:, 0] >= c[0]) & (lo[:, 2] <= -c[1]) & (hi[:, 2] >= -c[1]) & (hi[:, 1] > z - .3) & (lo[:, 1] < z + .1); T = F[k][..., [0, 2]]
        if len(T) and shapely.intersects_xy(shapely.polygons(T), c[0], -c[1]).any(): continue
        if any(walk_limits.steps_under((c[0], -c[1]), z, top, T) for top, T in steps): st['steps in a doorway'] += 1; continue
        t = (M.layer(M.by[e['host']]) or .2) / 2 + .06; a, b = c - u * wd / 2, c + u * wd / 2; limits[M.storey(e)].append(box_prim(z - .2, z - .004, ((a[0], -a[1]), (b[0], -b[1])), t)); st['plates under doorways'] += 1; notes['no floor under the doorway'].append(e['p']['RegistryId'].replace(PRE, ''))


def blank_rooms(M, L, S, blank, held, notes):
    """Rooms shown blank: the export stops if something stands in them. Their floors, linings and skirtings get one light neutral colour and a neutral name;
    ceilings are plaster white anyway, and one below a closed loft may belong to an open hall. A room without a door is noted."""
    solid = []
    for r in M.rooms:
        if r['full'] or not r['area']: continue
        x0, y0, x1, y1 = r['g'].bounds; at = [(x, -y) for i in range(1, 6) for j in range(1, 6) if r['g'].contains(Point(x := x0 + (x1 - x0) * i / 6, y := y0 + (y1 - y0) * j / 6))]; y = r['z0'] + 1.
        for q in L:
            P = [p[1][p[4]] for p in q.prims if len(p[4])]; lo, hi = np.min([p.min((0, 1)) for p in P], 0), np.max([p.max((0, 1)) for p in P], 0)
            near = [(x, z) for x, z in at if lo[0] < x < hi[0] and lo[2] < z < hi[2]] if lo[1] < y < hi[1] else []
            if at and len(near) > len(at) / 2: T = np.concatenate(P).astype('f8'); solid += [q] if sum(room_rules.solid(x, y, z, T) for x, z in near) > len(at) / 2 else []      # it fills more than half of the room
    if held or solid:
        sys.exit('rooms shown blank must be empty (modelling guide, Rooms that are not public or not known). Take these out of the native model, or give the room a public source (A165):\n  contents: %s\n  solid blocks: %s' % tuple(', '.join(sorted({q.key for q in K})) or 'none' for K in (held, solid)))
    n = len(S.materials); S.materials.append(dict(name='neutral.volume', pbrMetallicRoughness=dict(baseColorFactor=[.69, .65, .58, 1.], roughnessFactor=.85, metallicFactor=0.))); painted = 0
    for q in L:
        if q.c[0] not in ('floor-finish', 'wall-finish', 'skirting', 'wall-ornament') or not q.inside or not blank.issuperset([r['rid'] for r in q.rooms] or nearest_room(M, q)): continue
        old = q.look; q.prims = [p if S.materials[p[0]].get('alphaMode') == 'BLEND' else (n, *p[1:]) for p in q.prims]; q.look = main_material(M, q); painted += 1
        if LIB.id_of(old, NAMES) != 'neutral.volume': q.c = (q.c[0], texts.NEUTRAL.get(q.c[0], 'Finish'), *q.c[2:])      # "Sandstone skirting" would say what the colour no longer shows
    door = {r['rid'] for q in L if q.c[0] == 'door' for r in q.rooms}; ways = [LineString([c - u * w / 2, c + u * w / 2]).buffer(.5) for e in M.by.values() if e['category'] == 'door' and (M.by.get(e.get('host')) or {}).get('start') for _, c, u, w, _, _ in [door_sides(M, e)]]
    plans = [r['rid'] for r in M.rooms if not r['shown'] and r['contents'] != room_rules.ESTIMATED]
    if plans and not CFG['closedRoomsReleased']: notes['outlines of closed rooms without a release of the owner'] = plans; print('  NOTE before publishing: %d rooms that are not open have their outline from the plan. This needs the release of the owner (its decision number in "closedRoomsReleased"), or an estimated outline' % len(plans))
    none = [r['rid'] for r in M.rooms if r['rid'] not in door and not r['open'] and not r['void'] and not any(w.intersects(r['g']) for w in ways)]; notes['rooms without a door or opening'] = none; notes['in a room over two storeys, by its height'] = M.high
    print('  rooms: %d, blank %d, not open but shown from a public source %d; %d finishes made neutral; without a door or opening: %s' % (len(M.rooms), sum(not r['full'] for r in M.rooms), sum(r['shown'] and not r['public'] for r in M.rooms), painted, none or 'none'))


def nearest_room(M, q):
    """For parts that border no room outline (roof spaces, wall ends): the nearest room of the same building, on the same storey if it has one."""
    own = CFG['own'].get(q.p['Building'], [])
    P = corners(q); c = Point(float(P[:, 0].mean()), float(-P[:, 2].mean()))
    if q.p['Building'] in OUTB: return [r['rid'] for r in beside_small(q, M.small[own[0]])]
    L = [r for r in M.rooms if r['storey'] == q.storey] or [r for r in M.rooms if r['storey'] in own] or M.rooms; return [min(L, key=lambda r: r['g'].distance(c))['rid']]


def covered(L):
    """Top of a floor taken away where a thin finish lies on it (up to 35 mm above): seen from far the two surfaces flicker. A rim of 2 cm stays under the finish. The closed body is kept (q.whole) for quantities and IFC."""
    up = lambda p: (T := p[1][p[4]].astype('f8'), (n := np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]))[:, 1] > .999 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)); flat = lambda T: unary_union(shapely.polygons(T[..., [0, 2]])); top = []; n = 0
    for q in L:
        if q.keep and q.c[0] == 'floor-finish':
            T = np.concatenate([T[k & (np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) > 1e-8)] for T, k in map(up, q.prims)])
            for h in np.unique(np.round(T[:, 0, 1], 4)): top.append((h, flat(T[abs(T[:, 0, 1] - h) < 2e-4])))
    for q in L:
        if not (q.region == 'inside' and q.e['category'] == 'floor') or q.keep and q.c[0] == 'floor-finish': continue
        for j, (m, P, N, U, F) in enumerate(q.prims):
            T, k = up((m, P, N, U, F)); k &= np.ptp(T[..., 1], axis=1) < 2e-4
            for h in np.unique(np.round(T[k, 0, 1], 4)):
                s = k & (abs(T[:, 0, 1] - h) < 2e-4); g = flat(T[s]); over = unary_union([o for z, o in top if .001 < z - h < .035 and o.intersects(g)]).buffer(-.02)
                if over.is_empty or over.intersection(g).area < .2: continue
                D = [t for t in getattr(shapely.constrained_delaunay_triangles(shapely.set_precision(g.difference(over), 1e-5)), 'geoms', []) if t.area > 1e-8]; X = np.array([t.exterior.coords[:3] for t in D]).reshape(-1, 3, 2)
                a = (X[:, 1, 0] - X[:, 0, 0]) * (X[:, 2, 1] - X[:, 0, 1]) - (X[:, 1, 1] - X[:, 0, 1]) * (X[:, 2, 0] - X[:, 0, 0]); X[a > 0] = X[a > 0][:, ::-1]; X = X.reshape(-1, 2)      # faces up
                i = np.unique(F[s]); A = lambda Q: np.c_[Q, np.ones(len(Q))]; c = P[i][:, [0, 2]].mean(0); V = np.c_[X[:, 0], np.full(len(X), h), X[:, 1]].astype('f4')
                u = None if U is None else (A(X - c) @ np.linalg.lstsq(A(P[i][:, [0, 2]].astype('f8') - c), U[i].astype('f8'), rcond=None)[0]).astype(U.dtype); F = np.concatenate([F[~s], np.arange(len(X)).reshape(-1, 3) + len(P)]).astype('i8'); P, N = np.concatenate([P, V]), np.concatenate([N, np.tile(np.array([0, 1, 0], N.dtype), (len(X), 1))]); U = None if U is None else np.concatenate([U, u]); n += 1
                T, k = up((m, P, N, U, F)); k &= np.ptp(T[..., 1], axis=1) < 2e-4
            if q.prims[j][4] is not F: q.whole = getattr(q, 'whole', None) or list(q.prims); q.prims[j] = (m, P, N, U, F)
    return n


def straight(p, small=3.5):
    """Outline without the window niches (narrower than 2.2 m): what stands in a niche belongs to the outer wall. Pieces over `small` m2 stay."""
    g = p.buffer(-1.1, join_style=2).buffer(1.1, join_style=2).intersection(p); return unary_union([g] + [k for k in getattr(p.difference(g), 'geoms', [p.difference(g)]) if k.geom_type == 'Polygon' and k.area > small]).buffer(.01, join_style=2).buffer(-.01, join_style=2)


def outer_walls(M, L):
    """Dollhouse: walls of the inner structure with rooms on one side only (cellar walls against the ground, walls towards the open) go with the outer walls, above and below ground alike, doors in them too; walls between two rooms stay (inner).
    Share of the upright faces that look away from all rooms of the storey; gaps up to 2 m between rooms count as inside."""
    F = {}; G = {}; n = Counter()
    for k in LEVELS: F[k] = unary_union([r['g'] for r in M.rooms if r['level'] == k and r['area'] and not r['open']]).buffer(1.0, join_style=2).buffer(-1.0, join_style=2); F[k] = unary_union([straight(p, 8) for p in getattr(F[k], 'geoms', [F[k]]) if not p.is_empty]); shapely.prepare(F[k])
    for q in L:
        q.inner = False; k = q.show; wall = q.e['category'] == 'wall'
        if k not in F or F[k].is_empty or not (q.region == 'inside' and (wall or q.e['category'] == 'component' and kind_of(q, M) == 'inner wall') or q.set in CFG['mixedSets'] and wall and q.shell): continue
        T = np.concatenate([p[1][p[4]] for p in q.prims]).astype('f8'); T = np.stack([T[..., 0], -T[..., 2], T[..., 1]], 2); N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); A = np.linalg.norm(N, axis=1) + 1e-12; N /= A[:, None]; up = np.abs(N[:, 2]) < .3
        if not up.any(): continue
        A, N, C = A[up], N[up], T[up].mean(1); P = C[:, :2] + N[:, :2] * .3; out = float(A[~shapely.contains(F[k], shapely.points(P))].sum() / A.sum()) > .3
        if q.region == 'inside': q.outer = out; G[q.e['guid']] = out
        else: q.inner = not out
        n[k, 'outer' if out else 'inner'] += 1
    for q in L:
        if q.region == 'inside' and q.e['category'] in ('door', 'window') and G.get(q.e.get('host')): q.outer = not q.through
    print('walls in Dollhouse', dict(sorted(n.items())))


def storeys(q):
    """The other storeys of the same building that the element passes."""
    own = CFG['own'].get(q.p['Building'], []); s = q.storey
    if s not in own: return []
    Z = [STOREYS[k]['elevation'] for k in own] + [99.]; return [k for i, k in enumerate(own) if k != s and min(q.b[2], Z[i + 1]) - max(q.a[2], Z[i]) > (.5 if q.c[0] == 'balustrade' else 1.0)]      # a part that only reaches into a storey does not belong to it; a rail is only about 0.9 m high


# ---------------------------------------------------------------- build
def take():
    """Copies the joined model, its GLBs and the room lists to web_build/in/ and makes sure that they belong together."""
    if '--keep' in sys.argv: return print('works on the copy in', IN)
    room_for(3); lists = [f for f in CFG['roomLists'] if (WS / 'out' / f / 'rooms.json').exists()]; src = [OUT / CFG['native']] + [f for n in CFG['workSets'] if (f := OUT / 'export' / (n + '.glb')).exists()]; k = len(src); dst = [IN / f.relative_to(OUT) for f in src] + [IN / f / 'rooms.json' for f in lists]; src += [WS / 'out' / f / 'rooms.json' for f in lists]; pack_ = [f for f in lists if (WS / 'out' / f / (f + '.bimc')).exists()]; dst += [IN / f / (f + '.bimc') for f in pack_]; src += [WS / 'out' / f / (f + '.bimc') for f in pack_]; t = lambda: [f.stat().st_mtime for f in src]
    if gone := [n for n in CFG['workSets'] if not (OUT / 'export' / (n + '.glb')).exists()]: print('NOTE: no export of the work sets', gone)
    for _ in range(20):                                                     # still being written: wait up to 5 minutes
        a = t()
        if time.time() - max(a[:k]) > 15 and not list((OUT / 'export').glob('g*.bimc')) and not list((OUT / 'export').glob('g*.glb')): break
        print('  the model is being written: waiting', flush=True); time.sleep(15)
    else: sys.exit('the export of the model does not come to an end')
    if min(a[1:k]) < a[0] - 1: sys.exit('the GLBs are older than the model: run  py join.py export  first')
    shutil.rmtree(IN, ignore_errors=True)                                   # written only here
    for f, d in zip(src, dst): d.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, d)
    write_json(IN / 'reference_points.json', place_file())
    if t()[:k] != a[:k]: sys.exit('the model changed while it was copied: start again')
    print('copied', len(src), 'files; model of', time.strftime('%Y-%m-%d %H:%M', time.localtime(a[0])))
    if a[k:] and max(a[k:]) > a[0]: print('NOTE: room lists are newer than the joined model; rooms changed since then come with the next join')


def name_of(n, clear=False): return CFG['materialNames'].get(n, n) + (' (clear)' if clear and 'clear' not in n else '')


def shrink(S):
    """Pictures brought to the largest size that keeps all of them within the memory of the viewer's contract. Colour and cut-out are scaled apart, so that leaf cards keep their edges."""
    from PIL import Image
    import io
    I = [Image.open(io.BytesIO(d)) for d, _ in S.pictures]; W = [1.0] * len(I); least = [0] * len(I)                # share: drawn patterns seen from near get more, even stone and what stands far away less
    for q in S.materials:
        p = q.get('pbrMetallicRoughness', {}).get('baseColorTexture'); n = q.get('name') or ''
        if p: least[p['index']] = max([least[p['index']]] + [v for k, v in CFG['picturesAtLeast'].items() if re.search(k, re.sub('^%s ' % PFX[:2], '', n), re.I)])       # a picture that covers many metres, such as a roof of tiles
        if p: W[p['index']] = max(W[p['index']] if W[p['index']] != 1 else 0, 1.6 if re.search(CFG['picturesNear'], n, re.I) else .55 if re.search(CFG['picturesFar'], n, re.I) else 1)
    size = lambda k, m: min(max(I[k].size), max(m * W[k], least[k])); mem = lambda m: sum(i.size[0] * i.size[1] * 16 / 3 * (size(k, m) / max(i.size)) ** 2 for k, i in enumerate(I)) / 2**20; m = next((m for m in range(2048, 384, -16) if mem(m) <= CFG['pictureMiB']), 384)
    for k, i in enumerate(I):
        f = size(k, m) / max(i.size)
        if f >= 1: continue
        z = tuple(max(1, round(v * f)) for v in i.size); o = io.BytesIO()
        if S.pictures[k][1] == 'image/png': i = i.convert('RGBA'); j = i.convert('RGB').resize(z, Image.LANCZOS); j.putalpha(i.getchannel('A').resize(z, Image.LANCZOS)); j.save(o, 'PNG', optimize=True)
        else: i.convert('RGB').resize(z, Image.LANCZOS).save(o, 'JPEG', quality=88)
        S.pictures[k] = (o.getvalue(), S.pictures[k][1])
    print('pictures: %d, longest side %d, %.0f MiB of memory (as drawn: %.0f)' % (len(I), m, mem(m), mem(9999)))


def build():
    previous(); room_for(4); t0 = time.time(); M = Model()                 # first: without the version before it nothing is exported
    if (bad := data.settle(M.by.values(), METHOD, PFX)): sys.exit('the native model is not complete; nothing was exported. Correct this in the model (or in the package scripts):\n' + '\n'.join(bad))
    files = [f for n in CFG['workSets'] if (f := EXPORT / (n + '.glb')).exists()]; S = Source(files); M.src = S.materials; shrink(S); lap = lambda k: print('  %4.0f s  %s' % (time.time() - t0, k), flush=True)
    L = []; st = Counter(); notes = defaultdict(list); empty = 0; bare = []
    for x, pr in S.nodes:
        if x['guid'] in M.left: continue
        e = M.by.get(x['guid'])
        if e is None: sys.exit('GLB and native file do not belong together: ' + x['guid'])
        if pr and 'RegistryId' in e['p']: L.append(Element(M, e, pr))
        else: empty += not pr; bare += [e] if pr else []
    if bare: sys.exit('%d elements with a body have no %sRegistryId and would be missing in the release: %s' % (len(bare), PFX, ', '.join('%s %s' % (e['category'], e.get('id') or e['guid']) for e in bare[:20])))
    if M.odd: print('  NOTE: native levels without a storey in web_config.json:', dict(M.odd)); notes['native levels without a storey'] = [str(k) for k in M.odd]
    twice = defaultdict(list)                                               # ids must be unique: a repeated one gets a number here and stands in web_build/model_notes.json
    for q in L: twice[q.rid].append(q)
    twice = {k: v for k, v in twice.items() if len(v) > 1}
    for k, v in twice.items():
        for n, q in enumerate(sorted(v, key=lambda q: (tuple(np.round(q.a, 2)), q.e['guid']))[1:]): q.rid = '%s-x%d' % (k, n + 2)
    notes['ids used twice'] = [k.replace(PRE, '') for k in twice]; print('  ids used twice in the export:', len(twice), [k.replace(PRE, '') for k in list(twice)[:5]]); c0 = CROP()
    far = [q for q in L if q.a[0] < c0[0] - 8 or q.a[1] < c0[1] - 8 or q.b[0] > c0[2] + 8 or q.b[1] > c0[3] + 8]; notes['reaches more than 8 m out of the cropped square'] = [q.key for q in far]; print('  beyond the cropped square:', len(far), [q.key for q in far[:6]])
    long = [q.key for q in L if (q.e['category'] in ('door', 'window') or re.search(r'\bdoor$', q.thing.lower())) and q.set not in CFG['mixedSets'] and max(q.b[0] - q.a[0], q.b[1] - q.a[1]) > 6]; notes['doors and windows longer than 6 m'] = long; print('  doors and windows longer than 6 m:', long); lap('read')
    ground = terrain_surface([q.prims for q in L if q.e['category'] == 'toposolid']); L = [q for q in L if any(len(p[4]) for p in q.prims)]; find_rooms(M, L); outer_walls(M, L); doubt = [q.doubt for q in L if q.doubt]
    if doubt: notes['room in the native model does not fit the place'] = doubt; print('  NOTE: %d parts name an open room and stand in a closed one: %s' % (len(doubt), doubt[:4]))
    outline = {}                                                            # inner face of the outer walls of each storey
    for k in LEVELS:
        g = unary_union([r['g'] for r in M.rooms if r['level'] == k and r['area'] and not r['open']]).buffer(.65, join_style=2).buffer(-.65, join_style=2); outline[k] = unary_union([straight(Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area > 60])) for p in getattr(g, 'geoms', [g]) if not p.is_empty])

    def behind(k):
        def d(P): q = shapely.points(np.c_[P[:, 0], -P[:, 2]].astype('f8')); return np.where(shapely.contains(outline[k], q), shapely.distance(q, outline[k].boundary), 0.)
        return d
    for q in L: q.keep = True; q.c = classify(q, M); q.facts = dimensions(M, q) if q.c[6] != 'surroundings' else {}; q.look = main_material(M, q); q.box = corners(q) if q.e['category'] == 'wall' else None; q.box = None if q.box is None else np.c_[q.box[:, 0], -q.box[:, 2], q.box[:, 1]]; q.c = (*q.c[:4], data.environment((elements.KINDS.get(q.kind) or (0, ''))[1], q.c[4], q.inside, q.thing, q.rooms, next((w for k, w in CFG['environment'] if re.search(k, q.key + ' ' + q.text)), None)), *q.c[5:])      # measured before the bodies are cleaned and shared
    M.small = outbuildings(L); blank = {r['rid'] for r in M.rooms if not r['full']} | {r['rid'] for R in M.small.values() for r in R}; held = [q for q in L if data.contents((elements.KINDS.get(q.kind) or (0, ''))[1]) and blank.issuperset([r['rid'] for r in q.rooms] or (nearest_room(M, q) if q.inside and q.c[0] in NEED_ROOM | NEED_INSIDE else ['']))]; blank_rooms(M, L, S, blank, held, notes)
    spaces = rooms_block(M, L); known = {r['id'] for r in spaces}
    for q in L:
        cat, _, _, cut = q.c[:4]; comp = q.e['category'] == 'component'
        if any(re.search(k, q.key + ' ' + q.low) for k in CFG['inner']): continue      # the settings of the building win
        if cut == 'interior' and q.inside and not outline[q.show].is_empty and (cat in ('wall-finish', 'ornament', 'wall-ornament', 'skirting', 'cabinet', 'shelving') and (comp or q.e['category'] == 'wall') or comp and cat in ('column', 'interior-wall')):
            deep = LINING if cat in ('wall-finish', 'ornament', 'wall-ornament', 'skirting') else .05
            if cat in ('column', 'interior-wall'):                          # half columns and piers at an outer wall go with it as a whole, free ones stay
                P = np.concatenate([p[1][np.unique(p[4])] for p in q.prims]); q.c = (*q.c[:3], 'enclosure' if float(np.median(behind(q.show)(P))) < .45 else cut, *q.c[4:]); continue
            if cat in ('cabinet', 'shelving'): continue                     # furniture stays
            T = lining(q.prims, behind(q.show), deep, (q.rooms[0]['z1'] if len(q.rooms) == 1 else STOREYS[q.storey]['elevation'] + 5) - .5); q.prims, q.cuts = [a for a, _ in T], ['enclosure' if b else 'interior' for _, b in T]
    on_pedestals(L, st); fixed_parts(M, L, st, notes)
    G = Counter(re.sub(r'[\d.,]+', '#', q.part) for q in L if q.guess); notes['class only from the last rule of elements.py'] = ['%d %s' % (n, k) for k, n in G.most_common()]; print('  class only from the last rule of elements.py: %d of %d elements' % (sum(G.values()), len(L)), [k for k, _ in G.most_common(6)])
    odd = ['%s: stated %.2f x %.2f m, body %.2f x %.2f m' % (q.key, w, h, x, y) for q in L if q.e['category'] in ('door', 'window') and None not in (s := M.size(q.e)) for (w, h), x, y in [(s, float(np.hypot(q.b[0] - q.a[0], q.b[1] - q.a[1])), q.b[2] - q.a[2])] if y > h + .5 or w > x + .1 or h > y + .1]; notes['size of a door or window that does not fit its body'] = odd; print('  doors and windows whose size does not fit the body:', len(odd), odd[:4])
    lap('classes'); print('floors opened under their finish', covered(L)); lap('floors')
    house = unary_union([r['g'] for r in M.rooms if r['area'] and not r['open'] and r['storey'] not in CFG['below']]).buffer(.3, join_style=2).buffer(-.3, join_style=2); T = [dict(id=q.key, category=q.c[0], prims=q.prims, q=q) for q in L]
    cleaned = mesh_clean.glass(T, S.materials, house, lambda i: i['q'].shell and i['category'] in ('window', 'door') or i['q'].region == 'roof' and i['category'] in ('window', 'skylight'))      # first: the two sides of a pane tell apart equal windows that look different ways
    for i in T: i['q'].prims = i['prims']
    shapes = {k: Shapes() for k in ('building', 'context')}; todo = []
    for q in L:                                                             # placed families: one body for all equal ones, found before the meshes are cleaned (a pattern moves with its body)
        q.k = 'context' if q.c[6] == 'surroundings' else 'building'; q.g = None
        if q.e['category'] in MOVABLE:
            q.g, q.ctr, q.T = shapes[q.k].find((M.kind(q.e)[0], tuple(q.cuts or [])), q.prims, loose=True)
            if not q.g.pop('new', False): continue
            q.g['first'], q.g['centre'] = q, q.ctr
        if q.c[0] != 'plant': todo.append(q)
    T = [dict(id=q.key, category=q.c[0], prims=q.prims, q=q) for q in todo]; cleaned.update(mesh_clean.clean(T)); print('meshes', cleaned, 'bodies', len(todo), 'of', len(L)); lap('meshes cleaned')
    for i in T: assert i['q'].cuts is None or len(i['q'].cuts) == len(i['prims']), i['id']; i['q'].prims = i['prims']
    glass = CFG['glass']; W = {k: Writer('%s, %s' % (CFG['title'], k), CFG['generator'], S, CFG['credit'], M.material, glass, finish_material) for k in ('building', 'surroundings')}; w = W['building']
    fam, typ, el, seen, nr, loose, limits, cover, lined = OrderedDict(), OrderedDict(), [], set(), Counter(), [], defaultdict(list), Counter(), Counter(); body = {}
    ways = [q for q in L if q.c[0] == 'door' and q.c[2] == 'decoration']; given = published_ids(L); gave_up = []; drawn = {q.rid for q in L}; bare = sorted(e['p']['RegistryId'] for e in M.by.values() if e['p'].get('RegistryId') and e['p']['RegistryId'] not in drawn and e['category'] not in ('room', 'door', 'window')); notes['elements without a body in the export'] = bare      # doors and windows: plain openings
    if bare: print('  NOTE: %d elements of the native model have no body in the export and are left out: %s' % (len(bare), bare[:8]))
    for q in L:
        nat = q.e['category']; cat, name, role, cut, env, ifc, scope, where = q.c; prim, refs = q.storey, storeys(q)
        if cat == 'unclassified': st['unclassified'] += 1; notes['unclassified: ' + q.part].append(q.key)
        told = SECRET.search(q.rid) and not any(r['shown'] for r in q.rooms); was = given.get(q.rid); keep = was and not (told and SECRET.search(was)) and not any(re.search(k, was) for k in CFG['retiredIds'])
        rid = was if keep else element_ids.neutral(PRE, q.storey, q.rid) if q.private or told or was else element_ids.plain(q.rid)      # published once: it stays (element_ids.py); the id of a part of a closed room says nothing about its use
        if rid in seen: rid += '-' + element_ids.short(q.rid, 6); notes['ids that differ only in capitals'].append(q.key)
        if told and not q.private: st['ids made neutral'] += 1
        if not keep: rid = element_ids.plain(rid, CFG['idWords'])      # a harmless word that reads like another (railing at a stair: guard)
        if was and not keep: gave_up.append((was, rid))
        assert rid not in seen, rid; seen.add(rid); q.pub = rid; lo, hi = bounds(q.g['first'].prims) if q.g and q.g['first'] is q else (q.lo, q.hi)
        if q.cuts: n = q.cuts.count('enclosure'); lined['whole' if n == len(q.cuts) else 'split' if n else 'none'] += 1
        if cat == 'window' and q.shell and q.b[2] - q.a[2] > .9:            # nobody walks out of a window
            c, u, h = axis(q, S.materials); way = LineString([c - u * h, c + u * h])
            for d in ways:
                if d.a[2] < q.b[2] - .5 and d.b[2] > q.a[2] + .5: way = way.difference(box(d.a[0], d.a[1], d.b[0], d.b[1]).buffer(.05))
            for k_ in getattr(way, 'geoms', [way]):
                if k_.length > .1: limits[q.storey].append(walk_limits.pane(k_.coords[0], k_.coords[-1], q.a[2], q.b[2])); st['limits: panes in windows'] += 1
        F, Y = M.kind(q.e); own = None if F or q.private else elements.words.native(M.tool_type(q.e)); F, Y = (own[0], cap(own[1].replace(' x ', ' × '))) if own else (texts.family(F), cap(re.sub(r'(?<=\d) ?x ?(?=\d)', ' × ', Y or '')) or name) if F and nat not in ('wall', 'floor', 'ceiling', 'roof') else (name, name); Y = F if Y == 'Standard' else Y
        if q.private: F = Y = name
        fid = 'family:%s:%s' % (cat, slug(F))
        if q.g is None: g, c, T = shapes[q.k].find((cat, name, cut, tuple(q.cuts or [])), q.prims); q.g, q.T = g, T; g['centre'] = c if g.pop('new', False) else g['centre']; g.setdefault('first', q)
        g, prims, cuts = q.g, q.g['first'].prims, q.cuts; file = 'surroundings' if q.k == 'context' else 'building'
        if 'meshes' not in g: g['nr'] = st['bodies']; g['size'] = ' x '.join('%.2f' % v for v in sorted(np.ptp(np.concatenate([p[1][np.unique(p[4])] for p in prims]), axis=0), reverse=True)) + ' m, %d' % sum(len(p[4]) for p in prims); st['bodies'] += 1; g['meshes'] = [(W[file].mesh('%s-%d' % (slug(name), g['nr']), p, g['centre']), j) for j, p in enumerate(prims)]; st['meshes ' + file] += len(prims); st['unique triangles ' + file] += sum(m[1] for m, _ in g['meshes'] if m)
        op = q.facts.get('operationType'); turn = door_axes(M, q) if nat == 'door' and cat in ('door', 'gate') and q.k == 'building' and (M.by.get(q.e.get('host')) or {}).get('start') else np.eye(4)      # a door has its own axes: x along the wall, y the way the leaf opens, so that "left" and "right" are right in IFC too
        Y += {'SINGLE_SWING_LEFT': ', hinges left', 'SINGLE_SWING_RIGHT': ', hinges right'}.get(op, '')
        t = (fid, Y, g['nr'], op, tuple(np.round(turn[:3, 0], 2) + 0.))
        if t not in nr and q.k == 'building': nr[fid] += 1; nr[t] = 'type:%s:%s:%d' % (cat, slug(F), nr[fid]); fam.setdefault(fid, dict(id=fid, name=F, category=cat)); typ[nr[t]] = dict(id=nr[t], familyId=fid, name=Y, revision=1, prototypeElementId=rid); body[nr[t]] = g['size']
        tid = nr.get(t); mat = [float(x) + 0. for x in q.T.T.reshape(-1)]; own_ = [float(x) + 0. for x in (q.T @ turn).T.reshape(-1)]; inner = [float(x) + 0. for x in turn.reshape(-1)]; conf, method = q.p.get('Confidence'), q.p.get('Method'); src = texts.sources(q.p.get('Source'), method); way = data.method(method, q.p.get('Source'), METHOD); basis = data.basis(way); rooms = list(OrderedDict.fromkeys(r['rid'] for r in q.rooms))[:8]; comps = []
        if (cat in NEED_ROOM or cat in NEED_INSIDE and q.inside and q.kind != 'garden lamp') and not rooms and q.k == 'building': rooms = nearest_room(M, q); st['room by nearness'] += 1; notes['room by nearness: ' + name].append(q.key)
        if cat == 'window' and q.rooms and q.b[2] < min(r['z0'] for r in q.rooms) + .1: rooms = []      # light of a cellar: the room above it is not its room
        rooms = [r for r in rooms if r in known]
        floors = floors_of(q)
        for (m, j) in g['meshes']:
            if m is None: continue
            vid = '%s--%d' % (rid, len(comps)); x = dict(viewer_id=vid, viewer_element_id=rid, viewer_parent_id=rid, viewer_category=cat, viewer_role=role, viewer_cutaway_role=cuts[j] if cuts else cut, viewer_dollhouse_hidden=False, **({'viewer_covered': True} if getattr(q, 'covered', False) and (cuts[j] if cuts else cut) == 'overhead' else {}), viewer_floor_ids=floors, viewer_room_ids=rooms, viewer_family_id=fid, viewer_family_name=F, viewer_type_id=tid, viewer_type_name=Y,
                 viewer_building_id=BUILDINGS[q.p['Building']]['viewerId'], viewer_model_scope=scope, viewer_environment=env, viewer_classification_basis=basis, viewer_classification_confidence=conf, viewer_classification_source=src, viewer_source_name=name)
            if q.k == 'context': [x.pop(i) for i in ('viewer_element_id', 'viewer_parent_id', 'viewer_type_id', 'viewer_family_id')]
            W[file].node(vid, m[0], x, mat); comps.append(dict(id=vid, localMatrix=inner, slot=len(comps))); st['triangles ' + file] += m[1]; st['nodes ' + file] += 1
        st['elements ' + q.k] += 1
        if q.k != 'building' or not comps: continue
        cover[cat] += 1; tol = q.p.get('Tol'); tol, high = (float(v) if isinstance(v, (int, float)) and v > 0 else 'unknown' for v in (tol, q.p.get('TolHeight', tol))); worst = 'unknown' if 'unknown' in (tol, high) else max(tol, high); row = elements.KINDS.get(q.kind) or (cat, None, ifc, None, None)
        number = data.numbers(q.p.get('Source'), CFG['sources'], LISTED[0]); fit = data.confidence(conf, way, worst); when = q.p.get('StateDate'); date = q.p.get('EvidenceDate') or data.evidence_date(when, number, DATES)
        if not number: st['without a source number'] += 1; notes['without a source number: ' + str(q.p.get('Source'))].append(q.key); number = 'none' if way in ('Inferred', 'Placeholder') else 'unknown'
        if fit != conf: st['confidence lowered to fit method or tolerance'] += 1; notes['confidence %s does not fit the method "%s" and the tolerance %s m' % (conf, way, worst)].append(q.key)
        form = next((v for k, v in CFG['roofForms' if cat == 'roof' else 'stairForms'] if re.search(k, q.key + ' ' + q.text)), None) if q.kind == 'roof' or cat == 'stair' else None; form = form or getattr(q, 'form', None)
        if cat == 'stair': refs = [k for k in refs if abs(q.b[2] - STOREYS[k]['elevation']) < .3 and abs(q.a[2] - STOREYS[prim]['elevation']) < .3]      # a flight names the upper storey only if it goes the whole way
        props = OrderedDict([('elementCode', row[1]), ('buildingPart', BUILDINGS[q.p['Building']]['code']), ('objectType', row[4]), ('location', where or None), ('status', 'EXISTING'), ('method', way), ('assumed', q.p.get('Assumed') or data.assumed(way, fit, when, date, CFG['stateShown'])), ('evidenceDate', date), ('artworkRights', next((w for p, w in CFG['artworkRights'] if re.search(p, q.key + ' ' + q.text)), 'placeholder') if (row[1] or '').startswith('E28') else None), ('toleranceHorizontalM', tol), ('toleranceVerticalM', high), ('levelOfDetail', data.level(q.p.get('LOD'), row[1])), ('decisionIds', ', '.join(re.findall(r'[A-Z]{2}-D\d+', q.p.get('Decisions') or '')) or None), ('material', q.look), ('materialId', LIB.id_of(q.look, NAMES)), *q.facts.items()])
        if len(q.rooms) == 1 and nat == 'floor' and (r := q.rooms[0])['area'] and r['public']:
            props['roomName'] = r['name']; props['floorLevelM'] = round(q.b[2], 2)
        if tid in typ and (s := elements.simplification(q.kind, data.level(q.p.get('LOD'), row[1]))): typ[tid].setdefault('simplification', s)
        el.append(OrderedDict(id=rid, name=name, category=cat, typeId=tid, rootMatrix=own_, components=comps, primaryStorey=prim, storeyRefs=refs, roomIds=rooms, environment=env, ifcClass=ifc, predefinedType=form or row[3] or 'NOTDEFINED', bounds=[[round(float(v), 4) for v in lo - 3e-4], [round(float(v), 4) for v in hi + 3e-4]], quantities={},
                              properties={a: b for a, b in props.items() if b not in (None, '')}, evidence=dict(basis=basis, confidence=fit, source=number, geometry='method: %s; estimated tolerance %s m' % (way, tol)), membership='reviewed'))
    sills(M, L, limits, st, notes)
    walking_limits(L, limits, st)
    shut = []                                                               # ways between public and private rooms: doors are obstacles, open passages get an invisible limit; tested by check_stage.mjs
    for e in M.by.values() if CFG['privateDoors'] == 'shut' else ():
        if e['category'] != 'door' or not M.by.get(e.get('host'), {}).get('start') or REGION.get((e['p'].get('WorkSet') or '')[:2]) not in ('shell', 'inside'): continue
        s, c, u, wd, hg, z = door_sides(M, e); n = np.array([-u[1], u[0]])
        if not (s[0] and s[1]) or s[0]['public'] == s[1]['public'] or 'lift' in e['p']['Part']: continue
        if re.search('[Oo]pening|[Pp]ortal', e['p']['Part'] + str(M.kind(e)[0])): a, b = c - u * (wd / 2 + .02), c + u * (wd / 2 + .02); limits[M.storey(e)].append(box_prim(z, z + hg, ((a[0], -a[1]), (b[0], -b[1])), .03)); st['limits at private rooms'] += 1
        d = 1 if s[0]['public'] else -1; f, t = c + n * d * 1.1, c - n * d * 1.1; shut.append(dict(level=show(M.storey(e)), id=e['p']['RegistryId'].replace(PRE, ''), start=[*np.round(f, 3).tolist(), round(z, 3)], to=np.round(t, 3).tolist()))
    for i in CFG['stairLimits'] if CFG['privateDoors'] == 'shut' else ():                # stairs that lead from a public room openly up or down to a closed storey
        (x0, y0), (x1, y1) = i['line']; limits[next((k for k in STOREYS if show(k) == i['level']), 'site')].append(box_prim(i['z'], i['z'] + 2.4, ((x0, -y0), (x1, -y1)), .03)); st['limits at private stairs'] += 1; shut.append(dict(level=i['level'], id=i['id'], start=i['start'], to=i['to']))
    write_json(TMP / 'shut.json', shut)
    why, lost = room_rules.reasons(CFG['unreachable'], [(r['id'], r['rid']) for r in M.rooms] + [(r['rid'], r['rid']) for R in M.small.values() for r in R]); write_json(TMP / 'unreachable.json', why)      # for walk_check.py; stays in work/
    if lost: print('  NOTE: "unreachable" in web_config.json names rooms that the model does not have:', lost); notes['unreachable: no such room'] = lost
    write_json(TMP / 'zones.json', [dict(level=r['level'], floor=r['z0'], public=r['public'], inside=not r['open'], landing=False, unreachable=why.get(r['rid']), number=r['name'], id=r['id'], rings=rings(r['g'].buffer(-.3))) for r in M.rooms if r['area'] and r['level'] and not r['void']] + [dict(level=show(s) or SITE_LEVEL, floor=r['z0'], public=False, inside=False, landing=False, unreachable=why.get(r['rid']), number=texts.CLOSED, id=r['rid'], rings=rings(r['g'].buffer(-.3))) for s, R in M.small.items() for r in R if r['g']])      # for the walk through the whole house (stays in web_build/)
    # The neighbourhood is in surroundings.glb. The garden stays in building.glb: only there does the viewer find elements of bim.json, pick them, and take anything but ground as solid. The file must exist: a house without a neighbourhood gets one 2 cm plate inside a slab, never seen
    if not st['nodes surroundings']: hidden_plate(L, W['surroundings'], st)
    for k in sorted({show(s) or SITE_LEVEL for s in limits}):                 # one mesh for each storey; the name of the site is the one of earlier releases
        o = 0; P, N, F = [], [], []
        for p in (p for s in limits if (show(s) or SITE_LEVEL) == k for p in limits[s]): P.append(p[1]); N.append(p[2]); F.append(p[4] + o); o += len(p[1])
        name = 'walking-limits' + ('' if k == SITE_LEVEL else '-' + k); m = w.mesh(name, (dict(name='Walking limits', pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, 1])), np.concatenate(P), np.concatenate(N), None, np.concatenate(F))); vid = PRE + name; loose.append(dict(id=vid, category='unclassified', reason='Invisible: keeps walkers from falling and from stepping out of windows')); st['triangles building'] += m[1]; st['nodes building'] += 1; st['meshes building'] += 1; st['limits: triangles'] += m[1]
        w.node(vid, m[0], dict(viewer_id=vid, viewer_category='unclassified', viewer_role='collision', viewer_cutaway_role='enclosure', viewer_dollhouse_hidden=False, viewer_floor_ids=[k], viewer_room_ids=[], viewer_building_id=CFG['projectId'], viewer_model_scope='building', viewer_environment='interior', viewer_classification_basis='authored', viewer_classification_confidence='low', viewer_classification_source='Simplified', viewer_source_name='Walking limits'))
    print('  invisible limits for Walk:', {k[8:]: v for k, v in st.items() if k.startswith('limits: ')})
    fam, typ = keep_ids(fam, typ, el, body, W['building'].d['nodes'], notes, dict(gave_up)); keep_elements({q.rid: q.pub for q in L}, given, gave_up)
    have = {k for k in SHOWN if any(q.show == k and q.c[2] == 'floor' for q in L)}; used = Counter(q.p['Building'] for q in L)
    info = dict(sourceSha256=M.sha, native=MODEL.name, levels=[k for k in LEVELS if k in have], buildings=dict(used), terrain=ground, meshes=cleaned, dollhouseLinings=dict(lined), stats=dict(st), instanceResidualM=max(s.worst for s in shapes.values()), types=len(typ), families=len(fam))
    from PIL import Image
    import io
    info['images'] = {k: [list(Image.open(io.BytesIO(S.pictures[i][0])).size) for i in w.tex] for k, w in W.items()}; info['imageMemoryMiB'] = {k: round(sum(a * b * 16 / 3 for a, b in v) / 2**20, 1) for k, v in info['images'].items()}; info['materials'] = {k: Counter(m.get('alphaMode', 'OPAQUE') for m in w.d['materials']) for k, w in W.items()}
    for k, w in W.items(): w.write(TMP / (k + '.glb'), dict(scope=CFG['notes']['common'][0], frame='metres, glTF Y up; height 0 = %.2f m (%s); see model_georeference.json' % (CFG['georeference']['height'], CFG['georeference']['verticalDatum'])))
    B = W['building']
    for q in L:                                                             # whole.glb: the same file with the floors as closed bodies
        for (m, j) in q.g['meshes'] if getattr(q, 'whole', None) and q.g and q.g['first'] is q else ():
            if m: B.d['meshes'][m[0]] = B.d['meshes'][B.mesh(slug(q.c[1]), q.whole[j], q.g['centre'])[0]]
    B.write(TMP / 'whole.glb', dict(scope='Quantities and IFC only: floors are closed under their finish'))
    names = {q.storey for q in L if q.k == 'building'} | {k for q in L for k in storeys(q)} | {r['storeyId'] for r in spaces}; P, points, _ = reference_points(); parts = {q.p['Building'] for q in L}
    holes = openings(M, L, el, st, notes)
    owners = [OrderedDict(id=b['code'], **{'legalProtection': 'unknown', **b['facts']}) for n, b in BUILDINGS.items() if b.get('facts') and n in parts]
    reg = OrderedDict(schemaVersion=1, modelId=MID, projectId=CFG['projectId'], projectNamespace=CFG['namespace'], sourceSha256=M.sha, units='m', coordinateSystem='glTF-Y-up', conversionTolerance=.001, project=dict(title=CFG['building']['pipeline']['ifcName'], stateShown=CFG['stateShown'], crs=P['crs'], verticalDatum=P['verticalDatum'], originE=P['originE'], originN=P['originN'], originH=P['originH'], rotationDeg=P['rotationDeg'], requirementsVersion=data.REQ.version, uses=data.REQ.uses(CFG['uses']), releaseDate=CFG['releaseDate'] or day.today().isoformat(), licence=CFG['licence'], positionToleranceHorizontalM=P['positionToleranceHorizontalM'], positionToleranceVerticalM=P['positionToleranceVerticalM'], positionSource=CFG.get('positionSource') or '; '.join(CFG['georeference']['sources']), **({'heritageEntries': CFG['heritageEntries']} if CFG['heritageEntries'] else {}), **({'acceptedDeviations': CFG['acceptedDeviations']} if CFG['acceptedDeviations'] else {})), buildings=owners,
                      storeys=[OrderedDict(id=k, name=v['name'], originalName=v.get('originalName') or 'n/a', elevation=v['elevation'], provisional=CFG['provisional'], levelNumber=v['levelNumber'], **({'buildingId': v['building']} if v.get('building') else {})) for k, v in STOREYS.items() if k in names], rooms=spaces, families=list(fam.values()), types=list(typ.values()), elements=el, openings=holes, unresolvedComponents=loose,
                      coverage=[dict(category=c, status='partial', scope='All modelled products of this category; not a census of the real building.') for c in sorted(cover)], caveats=CFG['caveats'])
    reg['referencePoints'] = points; finish(M, reg, notes)
    from bim_registry import validate_registry
    info['registry'] = validate_registry(reg, W['building'].d, MID, M.sha); write_json(TMP / 'bim.json', reg, True); info['rooms'] = [dict(name=r['name'], level=r['level'], area=r['area'] and round(r['area'], 1), floor=r['z0'], public=r['public'], id=r['rid'], elements=sum(r['rid'] in e['roomIds'] for e in el)) for r in M.rooms]
    write_json(TMP / 'model_notes.json', notes); print('  unclassified', [k[14:] for k in notes if k.startswith('unclassified')]); write_json(TMP / 'build.json', info); print(json.dumps({k: v for k, v in info.items() if k not in ('rooms', 'images')}, indent=1)); print('categories', dict(cover)); lap('written'); views(M, L)


def last_release():
    """bim.json of this version on the stage, else of the last version in public/, else {}."""
    f = STAGE / 'models/catalog.json'; C = {e['id']: e for e in json.loads(f.read_text(encoding='utf-8'))['models']} if f.exists() else {}; f = STAGE / 'models' / C[MID]['bim'] if C.get(MID, {}).get('bim') else None
    return json.loads(f.read_text(encoding='utf-8')) if f and f.exists() else previous() or {}


def published_ids(L):
    """{native id: published id} from the list of the building, or matched with its last release (element_ids.py)."""
    own = TMP / 'element_ids.csv'; own = own if 'WEB_BUILD' in os.environ and own.exists() else ELEMENT_IDS
    if own.exists(): return element_ids.read(own)
    old = last_release(); given, lost = element_ids.from_release([e['id'] for e in old.get('elements', [])], [q.rid for q in L], PRE, STOREYS, CFG['idWords'])
    print('  ids of elements: no list yet, %d taken from %s' % (len(given), old.get('modelId') or 'nothing (first release)'), '; NOTE: published, but no native element has them: %d %s' % (len(lost), lost[:8]) if lost else ''); return given


def keep_elements(now, given, gave_up):
    """Writes the list of element ids; replaced ones go only into the private list."""
    trial = 'WEB_BUILD' in os.environ; own = TMP / 'element_ids.csv'; said = {**element_ids.releases(ELEMENT_IDS), **(element_ids.releases(own) if trial else {}), **{n: MID for n in now}}; rows = {**given, **now}
    element_ids.write(own, rows, said); type_ids.write_replaced((TMP if trial else WORK / 'build') / 'private_ids.csv', gave_up, MID)
    if not trial: element_ids.write(ELEMENT_IDS, rows, said)
    print('  ids of elements: %d, new %d, published and gone %d, replaced %d (private_ids.csv)' % (len(now), len(set(now) - set(given)), len(set(given) - set(now)), len(gave_up)))


def keep_ids(fam, typ, el, body, nodes, notes, gave_up):
    """Families and types get the ids of the list work/build/type_ids.csv, whatever their names are today (type_ids.py). Without a list it is made from the last release: the stage, else public/."""
    own = TMP / 'type_ids.csv'; trial = 'WEB_BUILD' in os.environ; rows = type_ids.read(own if trial and own.exists() else TYPE_IDS); old = previous() or {}
    if not rows:
        last = last_release(); rows = type_ids.from_release(last); print('  ids of types: no list yet, made from', last.get('modelId') or 'nothing (first release)')
    for r in rows: r['elements'] = ' '.join(gave_up.get(i, i) for i in r['elements'].split())
    E = defaultdict(list); [E[e['typeId']].append(e['id']) for e in el]
    F, T, rows, changed = type_ids.settle(fam, typ, E, body, rows, MID, [i['id'] for k in ('families', 'types') for i in old.get(k, [])], CFG['retiredIds']); type_ids.write_replaced((TMP if trial else WORK / 'build') / 'private_ids.csv', changed.pop('replaced'), MID); notes['ids of types'] = dict(changed); type_ids.write(own, rows)
    if not trial: type_ids.write(TYPE_IDS, rows)      # a trial run (WEB_BUILD) has a list of its own and leaves this one alone
    print('  ids of types: %d,' % len(T), ', '.join('%s %d' % (k, len(v)) for k, v in changed.items()), changed['renamed'][:4])
    for e in el: e['typeId'] = T[e['typeId']]
    for n in nodes:
        x = n.get('extras') or {}
        if x.get('viewer_type_id') in T: x['viewer_type_id'], x['viewer_family_id'] = T[x['viewer_type_id']], F[x['viewer_family_id']]
    return OrderedDict((F[k], {**v, 'id': F[k]}) for k, v in fam.items()), OrderedDict((T[k], {**v, 'id': T[k], 'familyId': F[v['familyId']]}) for k, v in typ.items())


def openings(M, L, el, st, notes):
    """Block "openings": a rectangle in its wall for every door and window that the native model hosts in a drawn wall, and for passages without a leaf."""
    public = {q.e['guid']: q for q in L if hasattr(q, 'pub')}; E = {e['id']: e for e in el}; out = []
    for e in M.by.values():
        w = public.get(e.get('host'))
        if e['category'] not in ('door', 'window') or w is None or w.box is None or not M.by[e['host']].get('start') or w.pub not in E: continue
        if E[w.pub]['ifcClass'] != 'IfcWall': continue
        _, c, u, wd, hg, z = door_sides(M, e); q = public.get(e['guid']); leaf = E.get(q.pub) if q else None; leaf = leaf if leaf and leaf['ifcClass'] in ('IfcDoor', 'IfcWindow') else None; src = E[w.pub]['evidence']['source'] if leaf is None else leaf['evidence']['source']
        H = M.by[e['host']]; near = w.box
        if H.get('arc') and (t := M.layer(H)):                              # a piece of the arc as wide as the opening, not the box of the whole arc
            n = np.array([u[1], -u[0]]); k = {'exterior-finish': (0, t), 'interior-finish': (-t, 0)}.get(H.get('location'), (-t / 2, t / 2)); k = data.within(c, u, wd, n, k, E[w.pub]['bounds']); near = np.array([[*(c + u * i * wd / 2 + n * j), z_] for i in (-1, 1) for j in k for z_ in (w.box[:, 2].min(), w.box[:, 2].max())])
        o = data.opening((leaf['id'] if leaf else '%s-passage-%s' % (w.pub, data.short(e['guid']))) + '-opening', w.pub, (c, u, wd, hg, z), near, src, leaf and leaf['id'], M.figure(e, wd, hg))
        if isinstance(o, str): st['openings left out'] += 1; notes[o].append(e['p'].get('RegistryId', e['guid']).replace(PRE, '')); continue
        out.append(o)
        if leaf: leaf['openingId'] = o['id']
    st['openings'] = len(out); return out


def previous():
    """bim.json of the version before this one (public/, else the archive), or None for a first version. Stops if it should be there and is not."""
    f = data.earlier_release(PUBLIC / 'models', WORK / 'archive/models', MID, CFG['version'], CFG['firstVersion']); return json.loads(f.read_text(encoding='utf-8')) if f else None


def removed_ids(M, reg, private):
    """Block "removedIds": ids of the version before this one that are gone. That version, without the ids that are only counted, goes to web_build/previous.json."""
    old = previous(); reg['removedIds'] = []; (TMP / 'previous.json').unlink(missing_ok=True)
    if not old: return print('  first version: no removed ids')
    reg['removedIds'], held = data.removed(old, reg, SECRET, [r['name'] for r in M.by.values() if r['category'] == 'room' and not r['p'].get('Public')], [r['name'] for r in M.rooms if r['public']]); private['ids of the last release in rooms that are not public, only counted'] = len(held); private['last release'] = old.get('modelId'); print('  ids of', old.get('modelId'), 'that are gone:', len(reg['removedIds']), 'and', len(held), 'not named')
    old['elements'] = [e for e in old['elements'] if e['id'] not in held]; write_json(TMP / 'previous.json', old, True)      # for the test of the ids


def finish(M, reg, notes):
    """The last steps on bim.json: ids of the last release that are gone, values nobody knows, quantities. What must not be published goes to web_build/private_report.json."""
    private = dict(_note='Never publish this file.'); data.publish_words(reg, CFG['publishedWords'], CFG['roomNumberPrefix']); removed_ids(M, reg, private)
    kinds = defaultdict(set); [kinds[e['typeId']].add(LIB.get(i)['Category'] if (i := e['properties'].get('materialId')) else 'unknown') for e in reg['elements']]
    for y in reg['types']: y['materialCategory'] = kinds[y['id']].pop() if len(kinds[y['id']]) == 1 else 'unknown'      # one word only where all elements of the type agree
    notes['materials: to do'] = ['%s: %s' % k for k in TO_DO]; print('  materials: %d to do' % len(TO_DO), notes['materials: to do'][:12])
    from quantities import calculate
    t = time.time(); report, _ = calculate(reg, str(TMP / 'whole.glb')); write_json(TMP / 'quantities.json', report); print('  quantities', dict(report['calculated']), '%.0f s' % (time.time() - t))
    private['values not known'] = dict(data.not_known(reg, CFG['uses'])); private['area kind and floor covering, to be approved by the owner'] = {r['rid']: r['asks'] for r in M.rooms if r.get('asks')}; private['rooms that are not public'] = Counter(r['rid'] for r in M.rooms if not r['public']); write_json(TMP / 'private_report.json', private)


def CROP():
    """x0, y0, x1, y1 of the square of ground that is shown."""
    if CFG.get('crop'): return tuple(CFG['crop'])
    c = json.loads((WS / 'data/crop.json').read_text(encoding='utf-8')); return c['x0'], c['y0'], c['x1'], c['y1']


def on_map():
    """(record, latitude, longitude, ENU -> model degrees), calculated from the position in web_config.json."""
    G = CFG['georeference']; return place_on_map(MID, G['crs'], G['eastings'], G['northings'], G['height'], G['rotationDeg'], G['status'], G['verticalDatum'])


def georeference(M):
    """model_georeference.json: position and direction of web_config.json, compared with the native model."""
    G = CFG['georeference']; n = M.georef; bad = ['%s: native model %.3f, web_config.json %.3f' % (k, n[k] / 1000, G[k]) for k in ('eastings', 'northings', 'height') if abs(n[k] / 1000 - G[k]) > .002]
    if n['crs'] != G['crs']: bad.append('crs: native model %s, web_config.json %s' % (n['crs'], G['crs']))
    if bad: sys.exit('the position must be the same in the native model and in web_config.json:\n  ' + '\n  '.join(bad))
    if abs((n['rotation'] - G['rotationDeg'] + 180) % 360 - 180) > .002: print('  NOTE: rotation of the native model %.4f, of web_config.json %.4f: the release takes the second' % (n['rotation'], G['rotationDeg']))
    r = on_map()[0]; r.update(accuracy=G['accuracy'], sources=G['sources'], reference_points=reference_points()[2]); return r


def views(M=None, L=None):
    """viewer.json and the standing points from views.json (glTF axes, as in the releases before). A place with 'stand' gets its height from the floor below it."""
    M = M or Model(); V = json.loads((HERE / 'views.json').read_text(encoding='utf-8')); heights = {}; miss = False; have = json.loads((TMP / 'build.json').read_text(encoding='utf-8'))['levels']
    if L is not None:                                                       # everything that can be stood on, kept for later changes of views.json alone
        T = [np.stack([p[1][p[4][:, i]] for i in range(3)], 1).astype('f8') for q in L if elements.stands(q.e['category'], q.c[0], q.c[2]) for p in q.prims if len(p[4])]; T = np.concatenate(T); n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); T = T[n[:, 1] > .3 * np.linalg.norm(n, axis=1).clip(1e-12)]; np.save(TMP / 'ground.npy', T.astype('f4'))
    T = np.load(TMP / 'ground.npy').astype('f8')
    for v in V['places']:
        x, z = v['stand']; a, b, c = T[:, 0], T[:, 1], T[:, 2]; s = lambda p, q: (q[:, 0] - p[:, 0]) * (z - p[:, 2]) - (q[:, 2] - p[:, 2]) * (x - p[:, 0]); u = np.stack([s(a, b), s(b, c), s(c, a)]); i = np.nonzero((u >= 0).all(0) | (u <= 0).all(0))[0]; m = np.cross(b[i] - a[i], c[i] - a[i]); y = a[i, 1] - ((x - a[i, 0]) * m[:, 0] + (z - a[i, 2]) * m[:, 2]) / m[:, 1]; found = np.unique(y.round(2)); y = y[(y > v['near'] - .8) & (y < v['near'] + .8)]
        if not len(y): print('  nothing to stand on:', v['id'], 'surfaces at', found); miss = True; continue
        heights[v['id']] = round(float(y.max()), 3)
    if miss: sys.exit('correct stand or near in views.json')
    out, tour = dict(schemaVersion=1, modelId=MID, coordinates='gltf-y-up-meters', views=[], pointsOfInterest=[], objects=[]), OrderedDict(); gone = [v['id'] for v in V['views'] if v['camera'].get('level', 'all') not in ['all', *have]]; print('  views left out, their floor is not in the model yet:', gone) if gone else None
    out['views'] = [v for v in V['views'] if v['id'] not in gone]
    for v in V['places']:
        text = '%s Sources: %s.' % (v['description'], v['sources']); x, z = v['stand']; h = heights[v['id']]; out['pointsOfInterest'].append(dict(id=v['id'], title=v['title'], description=text, camera=dict(mode='orbit', level='all', position=[x, round(h + V['eyeHeight'], 3), z], target=v['look']))); tour[v['id']] = dict(label=v['title'], description=text, position=[x, h, z], target=v['look'])
    write_json(TMP / 'viewer.json', out); _, lat, lon, enu = on_map(); write_json(TMP / 'model_georeference.json', georeference(M))
    b = json.loads((PUBLIC / 'building.json').read_text(encoding='utf-8')); b.update(CFG['building']); b['walkStarts'] = tour; b['pipeline']['levels'] = [dict(id=k, **SHOWN[k]) for k in have]; write_json(TMP / 'building.json', b); write_json(TMP / 'location.json', dict(latitude=lat, longitude=lon, timeZone=CFG['building']['pipeline']['timeZone'], enuToModelDegrees=enu, source=MID + '/model_georeference.json; ENU rotated into the model frame, approximate'))


def optimize():
    I = json.loads((TMP / 'build.json').read_text(encoding='utf-8')); t = time.time()

    def one(k):
        return k, compress(TMP / (k + '.glb'), dict(schemaVersion=1, id='%s-%s' % (MID, k), title='%s - %s' % (CFG['title'], k), asset=k + '.glb', sourceSha256=I['sourceSha256'], source='Native BIMCraft model', exportedWith=record(), coordinates=dict(units='metres', sourceUp='Z', exportUp='Y', mapping='(x, y, z) -> (x, z, -y)', recentered=False),
                           statistics={a.replace(' ' + k, ''): b for a, b in I['stats'].items() if a.endswith(k)}, imageMemoryMiB=I['imageMemoryMiB'][k], images=[dict(size=s) for s in I['images'][k]], notes=CFG['notes']['common'] + CFG['notes'][k]))
    with ThreadPoolExecutor(2) as ex: R = dict(ex.map(one, ('building', 'surroundings')))
    write_json(TMP / 'delivery.json', {k: z.name for k, (z, _) in R.items()})
    for k, (z, r) in R.items(): write_json(TMP / (z.name[:-7] + '.report.json'), r); print(k, z.name, '%.1f MB' % (z.stat().st_size / 1e6))
    print('compressed in %.0f s' % (time.time() - t))


def ifc():
    """IFC4 reference model by the shared exporter; the site is part of it, plain bodies of closed rooms are not."""
    room_for(5); shutil.rmtree(TMP / 'ifc', ignore_errors=True); (TMP / 'ifc').mkdir(); o = TMP / 'ifc' / (MID + '.ifc'); t = time.time(); r = subprocess.run([sys.executable, str(REPO / 'tools/model-pipeline/export_ifc.py'), str(TMP / 'whole.glb'), str(TMP / 'bim.json'), str(o), '--scope', 'registered', '--name', CFG['building']['pipeline']['ifcName']], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    (TMP / 'ifc/log.txt').write_text(r.stdout + r.stderr, encoding='utf-8'); print('IFC', 'code', r.returncode, '%.0f s' % (time.time() - t), r.stderr[-600:] if r.returncode else ''); return r.returncode


def pack():
    D = json.loads((TMP / 'delivery.json').read_text()); I = json.loads((TMP / 'build.json').read_text(encoding='utf-8')); Z = STAGE / 'models' / MID
    if STAGE.exists():
        if not (STAGE / 'building.json').exists() and any(STAGE.iterdir()): sys.exit('%s holds something else: look first' % STAGE)
        shutil.rmtree(STAGE)                                                # written only by this script
    for f in [*TMP.glob('check_*.log'), *TMP.glob('needs_*.txt')]: f.unlink()      # they speak of the stage before
    Z.mkdir(parents=True); new = {}

    def put(src, name): shutil.copy2(src, Z / name); return './%s/%s' % (MID, name)
    for k in ('building', 'surroundings'): new[k] = put(TMP / D[k], D[k]); put(TMP / (D[k][:-7] + '.report.json'), D[k][:-7] + '.report.json')
    new['bim'] = put(TMP / 'bim.json', 'bim-%s.json' % sha(TMP / 'bim.json')[:16]); new['metadata'] = put(TMP / 'viewer.json', 'viewer.json'); put(TMP / 'model_georeference.json', 'model_georeference.json'); rep = TMP / 'ifc' / (MID + '.report.json')
    if '--no-ifc' not in sys.argv and rep.exists():
        r = json.loads(rep.read_text(encoding='utf-8'))
        if r['glbSha256'] == sha(TMP / 'whole.glb') and r['registrySha256'] == sha(TMP / 'bim.json') and not r['geometryErrors']: n = 'reference-' + r['ifczipSha256'][:16]; new['ifc'] = put(TMP / 'ifc' / (MID + '.ifczip'), n + '.ifczip'); write_json(Z / (n + '.report.json'), {k: v for k, v in r.items() if k not in ('sourceMapping', 'unexportedComponents')})
        else: print('IFC is out of date: left out (steps ifc, then pack)')
    e = OrderedDict(id=MID, label=CFG['label'], version=CFG['version'], building=new['building'], surroundings=new['surroundings'], metadata=new['metadata'], sourceSha256=I['sourceSha256'], levels=['all'] + I['levels'], meshCount=I['stats']['nodes building'], location=json.loads((TMP / 'location.json').read_text(encoding='utf-8')), bim=new['bim'], **({'ifc': new['ifc']} if 'ifc' in new else {}), levelDefinitions={k: SHOWN[k] for k in I['levels']})
    write_json(STAGE / 'models/catalog.json', OrderedDict(schemaVersion=1, models=[e], default=MID)); from optimize_models import recipe
    R = [json.loads((Z / (D[k][:-7] + '.report.json')).read_text(encoding='utf-8'))['optimization'] for k in ('building', 'surroundings')]; write_json(STAGE / 'models/compression.json', dict(recipe=recipe(), models=[dict(version=CFG['label'], originalBytes=sum(r['originalBytes'] for r in R), meshoptBytes=sum(r['bytes'] for r in R), transferBytes=sum(r['gzipBytes'] for r in R))]))
    shutil.copy2(TMP / 'building.json', STAGE / 'building.json'); shutil.copytree(PUBLIC / 'profiles', STAGE / 'profiles')
    shutil.copytree(HERE / 'web_public', STAGE, dirs_exist_ok=True)
    text, miss = data.source_page(json.loads((TMP / 'bim.json').read_text(encoding='utf-8')), CFG); f = STAGE / 'about.html'; f.write_text(f.read_text(encoding='utf-8').rstrip() + text, encoding='utf-8'); print('sources and decisions without an entry in the public list:', miss or 'none')      # rule R72
    bad = forbidden([f for f in STAGE.rglob('*') if f.is_file()], CFG['forbidden']); print('contents:', bad or 'PASS')
    for f in sorted(Z.iterdir()): print('  %9.1f kB  %s' % (f.stat().st_size / 1000, f.name))
    return 1 if bad else 0


def check():
    """Both checks side by side; their output also stands in web_build/check_py.log and check_mjs.log while they run."""
    def run(name, *c):
        with open(TMP / (name + '.log'), 'w', encoding='utf-8') as f: r = subprocess.run([*map(str, c), str(STAGE)], stdout=f, stderr=subprocess.STDOUT, env={**os.environ, 'WEB_DATA': str(HERE), 'WEB_BUILD': str(TMP)}).returncode
        return r, (TMP / (name + '.log')).read_text(encoding='utf-8', errors='replace')
    t = time.time()
    with ThreadPoolExecutor(2) as ex: R = [q.result() for q in (ex.submit(run, 'check_py', sys.executable, KIT / 'check_stage.py'), ex.submit(run, 'check_mjs', 'node', KIT / 'check_stage.mjs'))]
    for _, text in R: print(text[-8000:])
    print('checked in %.0f s:' % (time.time() - t), 'FAIL' if any(r for r, _ in R) else 'PASS'); needs(); return max(r for r, _ in R)


def needs():
    """Information requirements: what is still open (no failure of the release: some values only the owner has). Whole lists: web_build/needs_*.txt"""
    T = REPO / 'tools/model-checks'; ifcfile = TMP / 'ifc' / (MID + '.ifc'); have = ifcfile.exists() and '--no-ifc' not in sys.argv; bim = TMP / 'bim.json'; old = TMP / 'previous.json'
    J = [('bim', T / 'requirements_check.py', bim, '--lines', '400', *(('--previous', old) if old.exists() else ()), *(('--approved', *CFG['ownerApproved']) if CFG['ownerApproved'] else ()), *(('--sources', WORK / 'references/manifest.json') if (WORK / 'references/manifest.json').exists() else ())), ('position', T / 'georeference_check.py', bim, '--record', TMP / 'model_georeference.json', '--catalog', STAGE / 'models/catalog.json', *(('--ifc', ifcfile) if have else ())), ('quantities', REPO / 'tools/model-pipeline/quantities.py', bim, TMP / 'whole.glb', '--check'), ('materials', T / 'materials_check.py', TMP / 'building.glb', TMP / 'surroundings.glb', bim, *(('--map', _map) if _map.exists() else ()), '--lines', '400')] + ([('ifcfile', T / 'ifc_mapping_check.py', ifcfile)] if have else [])
    for name, *c in J:
        r = subprocess.run([sys.executable, *map(str, c)], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}); o = r.stdout + r.stderr; (TMP / ('needs_%s.txt' % name)).write_text(o, encoding='utf-8')
        L = o.strip().splitlines(); print('requirements', name + ':', L[-1] if L else 'no answer'); [print('   ', k[:200]) for k in L if re.match('NO|warn', k)]
    f = TMP / 'private_report.json'; n = json.loads(f.read_text(encoding='utf-8')).get('values not known', {}) if f.exists() else {}; print('listed as not known:', '; '.join('%s %d' % k for k in sorted(n.items())) or 'nothing')


def everything():
    take(); build()
    with ThreadPoolExecutor(2) as ex: a, b = ex.submit(optimize), None if '--no-ifc' in sys.argv else ex.submit(ifc); a.result(); lost = b and b.result()                                # a failed IFC export does not stop the web files, but the run ends as failed
    r = max(pack(), check())                                                # both always: a fault in the contents must not hide the walks
    if lost: print('FAIL: no IFC file, see web_build/ifc/log.txt')
    return r or lost or 0


if __name__ == '__main__':
    step = next((a for a in sys.argv[1:] if not a.startswith('-')), None); sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    sys.exit({None: everything, 'take': take, 'build': build, 'views': views, 'optimize': optimize, 'ifc': ifc, 'pack': pack, 'check': check, 'needs': needs}[step]() or 0)
