"""Check the position of a model on the map: nine tests over all files that state it (rules R31 to R39).

python georeference_check.py bim.json [--record model_georeference.json] [--catalog catalog.json] [--ifc MODEL.ifc] [--json out.json]

Files that are not given are not tested, and the output says so. Uses pyproj when it is installed, otherwise the formula of
swisstopo for Swiss sites. Exit code: 0 passed, 1 a test failed, 2 no position in the file (older model or system "local").
"""
import argparse, json, math, pathlib, sys

ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'tools' / 'requirements' / 'requirements_data.py').exists())
sys.path.append(str(ROOT / 'tools' / 'requirements'))
import geodesy
from requirements_check import NotTested, read, run, show
from requirements_data import load, number, path, pool

SWISS = dict(E=(2480000, 2840000), N=(1070000, 1300000), H=(190, 4640))


def turn(a): return (a + 180) % 360 - 180


class Position:
    """The position as every file states it; rotation always as theta (project.rotationDeg)"""
    def __init__(self, bim, record=None, catalog=None, ifc=None):
        P = bim.get('project') or {}; self.bim, self.record, self.catalog, self.ifc = bim, record, catalog, ifc; self.crs = P.get('crs')
        self.v = dict(E=P.get('originE'), N=P.get('originN'), H=P.get('originH'), theta=P.get('rotationDeg')); self.known = all(map(number, self.v.values())) and self.crs not in (None, 'local'); self.others = {}
        if record:
            q, z = record.get('projected') or {}, record.get('vertical') or {}; self.others['model_georeference.json'] = dict(E=q.get('origin_E'), N=q.get('origin_N'), H=z.get('origin_height_m'), theta=q.get('model_x_from_grid_east_degrees', -q['model_y_grid_azimuth_degrees'] if number(q.get('model_y_grid_azimuth_degrees')) else None), crs=q.get('crs'))
        self.conversion = None
        if ifc:
            c = ifc.by_type('IfcMapConversion'); self.conversion = c[0] if c else None
            if c: c = c[0]; self.others['IFC'] = dict(E=c.Eastings, N=c.Northings, H=c.OrthogonalHeight, theta=math.degrees(math.atan2(c.XAxisOrdinate or 0, 1 if c.XAxisAbscissa is None else c.XAxisAbscissa)), crs=c.TargetCRS.Name)
        self.points = [p for p in pool(bim, 'referencePoints') if isinstance(p.get('model'), list) and len(p['model']) == 3]; self.measured = [p for p in self.points if p.get('role') != 'origin' and isinstance(p.get('measured'), list) and len(p['measured']) > 1]
        self.entry = None
        if catalog:
            rows = catalog if isinstance(catalog, list) else [x for k in ('models', 'versions') for x in catalog.get(k) or ()] or [catalog]; self.entry = next((x for x in rows if isinstance(x, dict) and x.get('id') == bim.get('modelId')), rows[0] if len(rows) == 1 else None)

    def need(self):
        if not self.known: raise NotTested('no position in bim.json')

    def calculated(self, p): return geodesy.to_map(self.v['theta'], [self.v['E'], self.v['N'], self.v['H']], p['model'])


def same_position(m):
    m.need(); out = []
    if not m.others: raise NotTested('needs --record or --ifc')
    for name, o in m.others.items():
        for k, tol in (('E', .001), ('N', .001), ('H', .001), ('theta', .0001)):
            if not number(o[k]): out.append(f'{name}: {k} is missing'); continue
            d = abs(turn(o[k] - m.v[k])) if k == 'theta' else abs(o[k] - m.v[k])
            if d > tol + 1e-9: out.append(f'{name}: {k} {o[k]:.4f}, bim.json {m.v[k]:.4f}')
        if o['crs'] != m.crs: out.append(f'{name}: system {o["crs"]!r}, bim.json {m.crs!r}')
    return out


def ifc_direction(m):
    if not m.conversion: raise NotTested('needs an IFC file with a map conversion')
    c = m.conversion; a, b = c.XAxisAbscissa, c.XAxisOrdinate
    if a is None or b is None: return ['a direction number is missing']
    out = []
    if abs(a * a + b * b - 1) > 1e-6: out.append(f'length {math.hypot(a, b):.6f}')
    if m.known and abs(turn(math.degrees(math.atan2(b, a)) - m.v['theta'])) > .0001: out.append(f'direction gives {math.degrees(math.atan2(b, a)):.4f}°, rotation is {m.v["theta"]:.4f}°')
    return out


def viewer_angle(m):
    m.need(); g = geodesy.convergence(m.crs, m.v['E'], m.v['N']); says = {}
    if m.record and number(m.record.get('architectural_rotation_degrees')): says['model_georeference.json'] = m.record['architectural_rotation_degrees']
    if m.entry:
        v = find(m.entry, 'enuToModelDegrees')
        if number(v): says['catalog'] = v
    if not says: raise NotTested('needs --record or --catalog')
    if g is None: raise NotTested(f'{m.crs} needs pyproj')
    want = geodesy.viewer_angle(m.v['theta'], g)
    return [f'{k}: {v:.4f}°, should be {want:.4f}°' for k, v in says.items() if abs(turn(v - want)) > .01]


def find(x, key):
    if isinstance(x, dict):
        if key in x: return x[key]
        x = list(x.values())
    return next((v for y in x if (v := find(y, key)) is not None), None) if isinstance(x, list) else None


def geographic(m):
    m.need(); w = geodesy.to_wgs84(m.crs, m.v['E'], m.v['N']); says = {}
    if m.record and m.record.get('origin_wgs84'): says['model_georeference.json'] = m.record['origin_wgs84'][:2]
    if m.ifc:
        s = m.ifc.by_type('IfcSite')[0]
        if s.RefLatitude and s.RefLongitude: says['IFC'] = [sum(x / f for x, f in zip(v, (1, 60, 3600, 3600e6))) for v in (s.RefLongitude, s.RefLatitude)]
    if not says: raise NotTested('needs --record or --ifc')
    if w is None: raise NotTested(f'{m.crs} needs pyproj')
    far = lambda a: math.hypot((a[0] - w[0]) * 111320 * math.cos(math.radians(w[1])), (a[1] - w[1]) * 111320)
    return [f'{k}: {far(v):.1f} m away' for k, v in says.items() if far(v) > 2]


def map_limit(m, p):
    """0.30 m. A point read from a map of 1:5000 or coarser: the stated accuracy of the position (A94), when that is larger"""
    t = path(m.bim, 'project.positionToleranceHorizontalM'); return max(.30, t) if number(p.get('mapScale')) and p['mapScale'] >= 5000 and number(t) else .30


def reference_points(m):
    m.need(); out = []; said = {p.get('id'): p.get('difference_m') for p in (m.record or {}).get('reference_points') or ()}
    if not m.measured: raise NotTested('no measured reference points')
    for p in m.measured:
        d = math.dist(m.calculated(p)[:2], p['measured'][:2])
        if d > (limit := map_limit(m, p)) + 1e-9: out.append(f'{p["id"]}: {d:.3f} m, limit {limit:.2f} m')
        if number(said.get(p['id'])) and abs(said[p['id']] - d) > .0011: out.append(f'{p["id"]}: difference stated {said[p["id"]]:.3f} m, calculated {d:.3f} m')
    return out


def measured_not_calculated(m):
    m.need()
    if not m.measured: raise NotTested('no measured reference points')
    return ['all points equal the calculated value to 1 mm: probably calculated, not measured'] if all(math.dist(m.calculated(p)[:2], p['measured'][:2]) < .001 for p in m.measured) else []


def plausible(m):
    m.need()
    if m.crs != 'EPSG:2056': raise NotTested('not a Swiss site')
    out = [f'{k} = {m.v[k]} is outside {a} to {b}' for k, (a, b) in SWISS.items() if not a <= m.v[k] <= b]
    if out and SWISS['E'][0] <= m.v['N'] <= SWISS['E'][1]: out.append('east and north seem to be swapped')
    if out and 480000 <= m.v['E'] <= 840000: out.append('looks like the old system LV03')
    return out


def points_on_outline(m):
    """Every measured point lies on the kind of part its record names (A162): wall = exterior wall, or a corner stone, plinth or quoin (E14)
    near the ground; plinth = the same, but only parts that begin near the ground; eaves = edge of a cornice (E14), gutter or roof at that height."""
    if not m.measured: raise NotTested('no measured reference points')
    of = lambda *c: [e['bounds'] for e in pool(m.bim, 'elements') if str(path(e, 'properties.elementCode') or '').startswith(c) and e.get('bounds')]; walls, trim, high = of('E02'), of('E14'), of('E07', 'E13.1', 'E14'); out = []
    if not walls: raise NotTested('no exterior walls (E02)')
    size = lambda b: sorted((b[1][0] - b[0][0], b[1][2] - b[0][2]))
    for p in m.measured:
        x, y, z = p['model']; kind = p.get('shows') or 'wall'; foot = [b for b in trim if b[0][1] <= z + 1 and (size(b)[0] <= 1 or size(b)[1] <= 2.1)]      # a band around the house has a box as large as the house; the plinth of a corner pier has 2 m
        if kind == 'eaves': d = min((to_box(b, x, y, edge=size(b)[0] > 1) for b in high if b[0][1] - .5 <= z <= b[1][1] + .5), default=None)
        else: d = min((to_box(b, x, y) for b in foot + [b for b in walls if kind == 'wall' or b[0][1] <= z + 1]), default=None)
        name = {'eaves': 'cornices, gutters and roof edges', 'plinth': 'parts near the ground'}.get(kind, 'exterior walls and their corner stones')
        if d is None: out.append(f'{p["id"]}: there are no {name} at this height')
        elif d > .02: out.append(f'{p["id"]}: {d:.3f} m beside the {name}')
    return out


def to_box(b, x, y, edge=False):
    """Distance in plan to a box; edge: to its outline, also from inside (a roof covers the whole house)"""
    (x0, _, z0), (x1, _, z1) = b; d = math.hypot(max(x0 - x, 0, x - x1), max(z0 + y, 0, -y - z1))
    return min(x - x0, x1 - x, -y - z0, z1 + y) if edge and not d else d


def ifc_markers(m):
    if not m.ifc: raise NotTested('needs --ifc')
    if not m.points: raise NotTested('no reference points in bim.json')
    import ifcopenshell.util.placement as UP
    there = {e.Name: UP.get_local_placement(e.ObjectPlacement)[:3, 3] for e in m.ifc.by_type('IfcBuildingElementProxy') if e.ObjectType in ('ORIGIN', 'REFERENCEPOINT')}; out = []
    for p in m.points:
        if p['id'] not in there: out.append(f'{p["id"]}: no marker'); continue
        d = math.dist(there[p['id']], p['model'])
        if d > .001: out.append(f'{p["id"]}: marker is {d:.3f} m away')
    return out


def check(bim, record=None, catalog=None, ifc=None, req=None): return run((req or load()).rules, 'georeference_check', globals(), Position(bim, record, catalog, ifc))


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); p.add_argument('bim')
    for x in ('--record', '--catalog', '--ifc', '--json'): p.add_argument(x)
    a = p.parse_args(); f = None
    if a.ifc: import ifcopenshell; f = ifcopenshell.open(a.ifc)
    bim = read(a.bim); rows = check(bim, a.record and read(a.record), a.catalog and read(a.catalog), f)
    if a.json: pathlib.Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    if not isinstance(bim.get('project'), dict): print(f'Older model: {bim.get("modelId")} states no position in bim.json. Not judged.'); return 2
    if bim['project'].get('crs') == 'local': print('System "local": no position on the map to test.'); return 2
    bad = show(rows); print(f'{bad} tests failed' if bad else 'No test failed'); return 1 if bad else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
