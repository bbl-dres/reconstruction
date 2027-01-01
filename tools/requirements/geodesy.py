"""Position formulas shared by the exporter and the position check. Uses pyproj when it is installed.

theta  = project.rotationDeg: from map east (grid) to model x, counter-clockwise seen from above
gamma  = meridian convergence: true azimuth minus grid azimuth of the same direction
R      = -theta + gamma: angle the viewer uses (architectural_rotation_degrees, enuToModelDegrees)
"""
import math


def to_map(theta, origin, p):
    """Model point x, y(, z) -> E, N(, H)"""
    c, s = math.cos(math.radians(theta)), math.sin(math.radians(theta))
    return [origin[0] + p[0] * c - p[1] * s, origin[1] + p[0] * s + p[1] * c, *(origin[2] + z for z in p[2:3])]


def _transformer(crs):
    try: import pyproj
    except ImportError: return None
    return pyproj.Transformer.from_crs(crs, 'EPSG:4326', always_xy=True)


def _swiss(E, N):
    """Approximate formula of swisstopo for LV95; good to about 1 m"""
    y, x = (E - 2600000) / 1e6, (N - 1200000) / 1e6
    lon = 2.6779094 + 4.728982 * y + .791484 * y * x + .1306 * y * x * x - .0436 * y ** 3
    lat = 16.9023892 + 3.238272 * x - .270978 * y * y - .002528 * x * x - .0447 * y * y * x - .0140 * x ** 3
    return lon * 100 / 36, lat * 100 / 36


def to_wgs84(crs, E, N):
    """Longitude, latitude; None when the system cannot be calculated here"""
    t = _transformer(crs)
    if t: return t.transform(E, N)
    return _swiss(E, N) if crs == 'EPSG:2056' else None


def convergence(crs, E, N):
    """gamma in degrees; None when the system cannot be calculated here"""
    if crs == 'EPSG:2056': return (to_wgs84(crs, E, N)[0] - 7.439583333) * math.sin(math.radians(46.952405556))
    t = _transformer(crs)
    if not t: return None
    lon, lat = t.transform(E, N); e, n = t.transform(lon, lat + 1e-3, direction='INVERSE')
    return -math.degrees(math.atan2(e - E, n - N))


def viewer_angle(theta, gamma):
    r = -theta + gamma
    return r - 360 if r > 180 else r + 360 if r <= -180 else r


def true_north(theta, gamma): r = math.radians(viewer_angle(theta, gamma)); return -math.sin(r), math.cos(r)


def dms(v):
    """Decimal degrees -> degrees, minutes, seconds, millionths, all with the sign of v (IfcCompoundPlaneAngleMeasure)"""
    n = round(abs(v) * 3600e6); out = (n // 3600000000, n // 60000000 % 60, n // 1000000 % 60, n % 1000000)
    return tuple(-x for x in out) if v < 0 else out
