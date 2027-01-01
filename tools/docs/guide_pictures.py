"""Draw the pictures of the guides in docs/ as SVG: one function per picture, one style for all.

python tools/docs/guide_pictures.py                 all pictures -> docs/images/
python tools/docs/guide_pictures.py room-numbering  only this one

Change a text or a line here and run again; do not edit the SVG by hand. The texts of the storey and room pictures are in STOREYS and ROOMS.
Style: 960 units wide = 170 mm on A4, so 15 units are 7.5 pt, the smallest lettering. White ground, for dark screens too.
Weights: 2.4 cut, 1.2 seen edge, 1 dimension; dashed = hidden or estimated. Hatched = cut. Blue = measure, axis or visitor.
Green circle with tick and "Right", red square with cross and "Wrong": never colour alone. All 3D views are seen from front right above.
"""
import sys
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / 'docs/images'
W = 960
STYLE = '''text{font:15px "Segoe UI",Arial,Helvetica,sans-serif;fill:#1d2226}.h{font-size:18px;font-weight:600}.b{font-weight:600}.q{fill:#4a545b}.big{font-size:30px;font-weight:600}
.a{fill:#1c5a78;font-weight:600}.g{fill:#1b6e34;font-weight:600}.r{fill:#b3261e;font-weight:600}.m{text-anchor:middle}.e{text-anchor:end}.code{font-family:Consolas,Menlo,monospace}
path,circle,rect{stroke:#3c464d;stroke-width:1.2;stroke-linejoin:round;fill:none}.cut{fill:url(#cut);stroke:#1d2226;stroke-width:2.4}.top{fill:#fbf8f2}.front{fill:#f1ebdf}.side{fill:#dcd2bf}
.glass{fill:#c9dfea}.glass2{fill:#aecbd9}.wood{fill:#e3c08f}.wood1{fill:#d3a871}.wood2{fill:#b98a52}.roof{fill:#c98a70}.roof2{fill:#ad6b52}.grey{fill:#eceeef}.grey1{fill:#dcdfe1}.grey2{fill:#c4c9cc}
.ground{fill:#dde6d5}.floor{fill:#f4e6cb}.white{fill:#fff}.pale{fill:#dfeaf0}.band{fill:#dfeaf0;stroke:none}.hid{stroke-dasharray:6 4;stroke:#5b666d}.axis{stroke:#1c5a78;stroke-width:1;stroke-dasharray:12 3 2 3}
.dim{stroke:#1c5a78;stroke-width:1}.arrow{stroke:#1c5a78;stroke-width:2}.tip{fill:#1c5a78;stroke:none}.man{fill:#dfeaf0;stroke:#1c5a78;stroke-width:2}.lead{stroke:#4a545b;stroke-width:1}.dot{fill:#4a545b;stroke:none}
.ok{fill:#1b6e34;stroke:none}.no{fill:#b3261e;stroke:none}.sign{stroke:#fff;stroke-width:2.2;stroke-linecap:round}.ring{stroke:#b3261e;stroke-width:2.6}.rule{stroke:#cfd5d9;stroke-width:1}.rail{stroke-width:15}.rail2{stroke:#e3c08f;stroke-width:12.6}'''
HATCH = '<pattern id="cut" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" style="fill:#e6ddcd;stroke:none"/><path d="M0 0V7" style="stroke:#6d6353;stroke-width:1.6"/></pattern>'


# ---------------------------------------------------------------- drawing tools
def flat(ox, oy, s):
    """Metres -> paper: front, section or plan; y goes up"""
    return lambda x, y: (ox + x * s, oy - y * s)


def iso(ox, oy, s):
    """Metres -> paper: x along the front (right, down), y into the building (right, up), z up"""
    return lambda x, y, z=0: (ox + (x + y) * .866 * s, oy + (x - y) * .5 * s - z * s)


def xy(p): return f'{p[0]:.1f} {p[1]:.1f}'.replace('.0', '')
def line(style, *points): return f'<path class="{style}" d="M{"L".join(map(xy, points))}"/>'
def area(style, *points): return f'<path class="{style}" d="M{"L".join(map(xy, points))}Z"/>'
def curve(style, d): return f'<path class="{style}" d="{d}"/>'
def circle(style, p, r): return f'<circle class="{style}" cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="{r}"/>'
def rect(style, f, x0, y0, x1, y1): return area(style, f(x0, y0), f(x1, y0), f(x1, y1), f(x0, y1))


def text(p, words, style='', step=20):
    """One <text> per line of words"""
    kind = f' class="{style}"' if style else ''
    return ''.join(f'<text x="{p[0]:.4g}" y="{p[1] + i * step:.4g}"{kind}>{escape(w)}</text>' for i, w in enumerate(words.split('\n')))


def box(f, x0, y0, z0, x1, y1, z1, tones=('top', 'front', 'side')):
    """Block in a 3D view: top, front, right side"""
    return (area(tones[0], f(x0, y0, z1), f(x1, y0, z1), f(x1, y1, z1), f(x0, y1, z1)) + area(tones[1], f(x0, y0, z0), f(x1, y0, z0), f(x1, y0, z1), f(x0, y0, z1))
            + area(tones[2], f(x1, y0, z0), f(x1, y1, z0), f(x1, y1, z1), f(x1, y0, z1)))


WOOD, GREY, FLOOR = ('wood', 'wood1', 'wood2'), ('grey', 'grey1', 'grey2'), ('floor', 'front', 'side')


def dim(p, q, words='', dx=0, dy=0, style='a m'):
    """Dimension line with oblique ticks, words beside its middle"""
    return line('dim', p, q) + ''.join(line('arrow', (x - 4, y + 4), (x + 4, y - 4)) for x, y in (p, q)) + (text(((p[0] + q[0]) / 2 + dx, (p[1] + q[1]) / 2 + dy), words, style) if words else '')


def arrow(p, q, style='arrow', tip='tip'):
    n = ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** .5; u, v = (q[0] - p[0]) / n, (q[1] - p[1]) / n; b = (q[0] - 11 * u, q[1] - 11 * v)
    return line(style, p, b) + area(tip, q, (b[0] - 5 * v, b[1] + 5 * u), (b[0] + 5 * v, b[1] - 5 * u))


def label(words, x, y, to, style=''):
    """Word with a line to the part it names; style e = the word is left of the part"""
    return line('lead', (x + (5 if style == 'e' else -5), y - 5), to) + circle('dot', to, 2.6) + text((x, y), words, style)


def verdict(x, y, good, words):
    """Sign, the word Right or Wrong, and below it what is right or wrong"""
    sign = circle('ok', (x + 9, y - 5), 9) + line('sign', (x + 5, y - 5), (x + 8, y - 2), (x + 13, y - 9)) if good else rect('no', lambda a, b: (x + a, y + b), 0, -14, 18, 4) + line('sign', (x + 5, y - 9), (x + 13, y - 1)) + line('sign', (x + 13, y - 9), (x + 5, y - 1))
    return sign + text((x + 25, y), 'Right' if good else 'Wrong', 'g' if good else 'r') + text((x, y + 21), words)


def window(f, x, y, w, h):
    """Simple window in a front view"""
    return rect('glass', f, x, y, x + w, y + h) + line('', f(x + w / 2, y), f(x + w / 2, y + h)) + line('', f(x, y + h * .6), f(x + w, y + h * .6))


def arched(f, x, y, w, h, rise, style):
    """Opening with a segmental head"""
    (a, b), (c, e), k = f(x, y), f(x + w, y + h - rise), f(1, 0)[0] - f(0, 0)[0]; r = (w * w / 4 + rise * rise) / (2 * rise) * k
    return curve(style, f'M{a:.1f} {b:.1f}V{e:.1f}A{r:.1f} {r:.1f} 0 0 1 {c:.1f} {e:.1f}V{b:.1f}Z')


def casement(f, x, y, w, h):
    """The window that several pictures show: casement, segmental head, with surround and sill"""
    m, k = x + w / 2, w * .13; panes = (x + w * .1, m - w * .05), (m + w * .05, x + w * .9)
    return (arched(f, x - k, y, w + 2 * k, h + k, w * .15, 'side') + arched(f, x, y, w, h, w * .15, 'white') + ''.join(rect('glass', f, a, y + h * .05, b, y + h * .88) + ''.join(line('', f(a, y + h * t), f(b, y + h * t)) for t in (.34, .62)) for a, b in panes)
            + line('', f(m, y), f(m, y + h)) + rect('side', f, x - k * 1.6, y - h * .05, x + w + k * 1.6, y))


def visitor(f, x, y):
    """0.56 m wide, 1.93 m high, eye at 1.65 m"""
    (l, b), (r, t) = f(x - .28, y), f(x + .28, y + 1.93)
    return f'<rect class="man" x="{l:.1f}" y="{t:.1f}" width="{r - l:.1f}" height="{b - t:.1f}" rx="{(r - l) / 2:.1f}"/>' + circle('tip', f(x, y + 1.65), 3.5)


def furniture(f):
    """Table with two chairs, for the 3D views"""
    return (box(f, .7, 1.05, 0, 1.15, 1.5, .45, WOOD) + box(f, .7, 1.45, .45, 1.15, 1.5, .95, WOOD) + ''.join(line('', f(x, y), f(x, y, .66)) for x, y in ((.2, 0), (1.7, 0), (1.7, .95)))
            + box(f, .2, 0, .66, 1.7, .95, .76, WOOD) + box(f, .7, -.55, 0, 1.15, -.1, .45, WOOD) + box(f, .7, -.55, .45, 1.15, -.5, .95, WOOD))


def wall_with_door(f, along, at, a, b, door, thick=.2, h=2.5):
    """Inner wall in a 3D view with one opening; along = x or y"""
    parts = [(a, door[0], 0, h), (door[0], door[1], 2.05, h), (door[1], b, 0, h)]
    return ''.join(box(f, *((u, at, z0, v, at + thick, z1) if along == 'x' else (at, u, z0, at + thick, v, z1))) for u, v, z0, z1 in (parts if along == 'x' else reversed(parts)))


# ---------------------------------------------------------------- pictures: each returns height, title, description (= alt text), drawing
def phases_of_a_building():
    phases = [('0 Set up', 'folder, scope', 'choose building\nand uses'), ('1 Evidence', 'plans, photos,\ngeodata', 'hand over files,\nanswer questions'), ('2 Position', 'origin, levels,\nwindow axes', 'look at the\ndifferences'),
              ('3 Model', 'package by\npackage', 'first look\nin the viewer'), ('4 Review', 'check and\ncorrect', 'walk through\nevery floor'), ('5 Release', 'web, IFC,\nrecords', 'approve,\nor not')]
    d = text((16, 30), 'The agent works', 'h') + text((16, 200), 'You decide', 'h'); at = lambda i: 16 + i * 155
    for i, (head, does, you) in enumerate(phases):
        x = at(i); d += area('pale', (x, 54), (x + 134, 54), (x + 153, 104), (x + 134, 154), (x, 154), (x + 19, 104)) + text((x + 27, 90 if '\n' in does else 100), head, 'h') + text((x + 27, 111 if '\n' in does else 121), does)
        d += f'<rect class="white" x="{x}" y="222" width="136" height="60" rx="4" style="stroke:#1d2226;stroke-width:2"/>' + text((x + 68, 247), you, 'm') + arrow((x + 112, 158), (x + 112, 221))
    d += line('arrow', (at(4) + 66, 52), (at(4) + 66, 36), (at(3) + 66, 36), (at(3) + 66, 42)) + arrow((at(3) + 66, 40), (at(3) + 66, 53)) + text((at(3) + 144, 25), 'repeat until nothing important is open', 'a m')
    return 298, 'The six phases of a building', 'Six phases from left to right: set up, evidence, position, model, review, release. The agent works in all of them; below each phase stands what you decide. Model and review repeat until nothing important is open.', d


def origin_and_reference_points():
    f = flat(92, 394, 13); d = text((16, 30), 'Seen from above', 'h')
    d += area('front', f(10, 10), f(33, 10), f(33, 22), f(26, 22), f(26, 26), f(10, 26)) + text(f(14, 17.2), 'main building') + rect('white', f, 20.5, 9.7, 22.5, 10.3) + text(f(21.5, 11.2), 'main entrance', 'm')
    d += arrow(f(0, 0), f(18, 0)) + text(f(18.6, -.4), 'x, along the main front', 'a') + arrow(f(0, 0), f(0, 18)) + text((16, f(0, 18.8)[1]), 'y, into the building', 'a') + arrow(f(0, 0), f(5.2, 14.2), 'lead', 'dot') + text(f(5.6, 14.7), 'map north', 'q m')
    d += line('hid', f(0, 10), f(10, 10)) + line('hid', f(10, 0), f(10, 10)) + dim(f(0, 2.6), f(10, 2.6), '10.000 m', 8, -8) + line('dim', f(10, 10), f(13.6, 10)) + dim(f(13, 0), f(13, 10), '10.000 m', 10, 5, 'a')
    d += ''.join(circle('tip', f(*p), 6) for p in ((10, 10), (33, 22), (10, 26))) + circle('white', f(0, 0), 8) + circle('tip', f(0, 0), 4)
    d += text(f(9.4, 10.7), 'P1', 'b e') + text(f(10.7, 11), '10, 10, 0', 'q') + text(f(33.7, 22), 'P2', 'b') + text(f(9.4, 26), 'P3', 'b e')
    d += text((16, 430), 'P0, the origin: 0, 0, 0', 'b')
    g = flat(612, 290, 42); d += line('rule', (590, 16), (590, 430)) + text((612, 30), 'Section at the main entrance', 'h')
    d += area('ground', g(0, -.6), g(3.9, -.6), g(3.9, -1.3), g(0, -1.3)) + area('cut', g(3.2, -.6), g(3.2, -.4), g(3.6, -.4), g(3.6, -.2), g(4, -.2), g(4, 0), g(7.6, 0), g(7.6, -.35), g(4.5, -.35), g(4.5, -1.3), g(3.9, -1.3), g(3.9, -.6))
    d += rect('cut', g, 4, 2.3, 4.5, 3.9) + rect('cut', g, 4, 3.9, 7.6, 4.2) + rect('wood1', g, 4.2, 0, 4.3, 2.3) + line('axis', g(-.2, 0), g(7.9, 0)) + arrow(g(.6, 0), g(.6, 2.4)) + text(g(.6, 2.6), 'z, up', 'a m')
    d += circle('white', g(.6, 0), 8) + circle('tip', g(.6, 0), 4) + text(g(.95, .2), 'P0', 'b') + text(g(4.8, .8), 'z = 0\nfinished floor', 'a') + text(g(.1, -1.05), 'ground')
    return 446, 'Origin and reference points', 'Left, the building from above: the origin P0 lies 10 m to the left and 10 m in front of the front left corner P1, so P1 is at 10, 10, 0. x runs along the main front, y into the building; map north points in another direction. The model is fitted to P1 and P2, at opposite corners, and tested with P3. Right, a section at the main entrance: z = 0 is the finished ground floor.', d


def walls_and_columns_per_storey():
    f = flat(166, 320, 42); storeys = (0, 3.2); T = .12; d = verdict(16, 30, True, '') + text((86, 30), 'one piece per storey') + verdict(640, 30, False, '') + text((722, 30), 'one piece through all storeys')
    def house(f, end, wall, column, good):
        d = area('ground', f(-3.4 if good else -.9, -.2), f(0, -.2), f(0, -.8), f(-3.4 if good else -.9, -.8))
        for z in (*storeys, 6.4): d += rect('cut', f, .5, z - T - .3, end, z - T) + (rect('wood1', f, .5, z - T, end, z) if z < 6 else '')
        for x, thick, low, high in ((0, .5, 0, 0), (wall, .25, -T, -T - .3), (column, .4, -T, -T - .3)):
            d += ''.join(rect('cut', f, x, z + (low if z or x else -.5), x + thick, z + 3.2 + high) for z in storeys) if good else rect('cut', f, x, -.5 if x == 0 else -T, x + thick, 6.4 + high)
        return d
    d += house(f, 8.9, 2.3, 6.8, True) + ''.join(line('axis', f(-3.4, z), f(9.2, z)) + text(f(9.3, z - .1), f'level 0{i}', 'a') for i, z in enumerate(storeys))
    d += dim(f(-.45, 0), f(-.45, 3.2), 'exterior wall:\nfrom floor\nto floor', -10, -12, 'a e') + dim(f(2.95, -T), f(2.95, 2.78), 'interior wall:\nfrom slab to\nunderside of slab', 10, -12, 'a') + dim(f(7.6, -T), f(7.6, 2.78), 'column:\nthe same', 8, -2, 'a')
    g = flat(690, 320, 42); d += line('rule', (622, 16), (622, 366)) + house(g, 5.9, 2, 4.4, False) + ''.join(circle('ring', g(x, 3), 24) for x in (.25, 2.12, 4.6))
    return 378, 'Walls and columns, one piece per storey', 'Section through two storeys, right and wrong. Right: every wall and column is one piece per storey. The exterior wall goes from the finished floor of its storey to the finished floor above; interior walls and columns go from the slab to the underside of the slab above. Wrong: one wall or column runs through all storeys and cuts the slab.', d


# Guide, "Storeys: name and number": name, level number, storey code, height of the finished floor in metres
STOREYS = [('Loft', '04', '04', 11.4), ('Attic', '03', '03', 8.7), ('First floor', '02', '02', 5.5), ('Mezzanine', '01', '01', 3.3), ('Ground floor', '00', '00', 0), ('Basement', '-1', 'u1', -2.7)]


def storey_names_and_level_numbers():
    top = 14; f = flat(96, 420, 25); right = 480; d = text((right + 16, 30), 'Name', 'h') + text((right + 200, 30), 'Level number', 'h') + text((right + 348, 30), 'Storey code', 'h')
    d += f'<rect class="band" x="16" y="{f(0, 3.3)[1]:.1f}" width="928" height="{3.3 * 25:.1f}"/>' + area('ground', f(-3.2, -.45), f(0, -.45), f(0, -3.4), f(-3.2, -3.4)) + area('ground', f(13, -.45), f(15.3, -.45), f(15.3, -3.4), f(13, -3.4))
    for i, (name, number, code, z) in enumerate(STOREYS):
        y = f(0, (z + ([top] + [s[3] for s in STOREYS])[i]) / 2 - .2)[1]; strong = 'b' if number == '00' else ''
        d += line('rule', f(13.6, z), (944, f(0, z)[1])) + text((right + 16, y), name, 'b') + text((right + 200, y), number, strong) + text((right + 348, y), code, 'code ' + strong)
    wall = lambda a, b, x: rect('cut', f, x, a, x + .5, b)
    for x in (0, 12.5): d += wall(-2.7, .9, x) + wall(2.6, 3.9, x) + wall(4.8, 6.4, x) + wall(8, 8.4, x) + ''.join(rect('glass', f, x + .18, a, x + .32, b) for a, b in ((.9, 2.6), (3.9, 4.8), (6.4, 8)))
    d = d.replace(wall(-2.7, .9, 0), wall(-2.7, -.3, 0) + rect('wood1', f, .18, 0, .32, 2.4)).replace(wall(2.6, 3.9, 0), wall(2.4, 3.9, 0)).replace(rect('glass', f, .18, .9, .32, 2.6), '')
    d += rect('cut', f, -.3, -3.05, 13.3, -2.7) + ''.join(rect('cut', f, 0 if z < 11 else 1.9, z - .3, 13 if z < 11 else 11.1, z) for *_, z in STOREYS[:-1])
    d += area('cut', f(-.5, 8.7), f(1.5, 11.4), f(6.5, 14), f(11.5, 11.4), f(13.5, 8.7), f(13, 8.7), f(11.2, 11.15), f(6.5, 13.55), f(1.8, 11.15), f(0, 8.7)) + area('cut', f(-1, -.45), f(-1, -.23), f(-.5, -.23), f(-.5, 0), f(0, 0), f(0, -.45))
    d += rect('front', f, 6.4, 0, 6.6, 3) + rect('front', f, 4.4, 3.3, 4.6, 5.2) + rect('front', f, 8.4, 3.3, 8.6, 5.2) + rect('front', f, 7.4, 5.5, 7.6, 8.4) + rect('front', f, 5.4, 8.7, 5.6, 11.1) + rect('front', f, 5.4, -2.7, 5.6, -.3)
    d += line('axis', f(-3.2, 0), f(15.3, 0)) + text((16, f(0, 1.55)[1]), 'main\nentrance', 'q') + text((22, f(0, -1.25)[1]), 'z = 0', 'a') + arrow((right - 12, f(0, 3.8)[1]), (right - 12, f(0, 7.6)[1])) + arrow((right - 12, f(0, -.5)[1]), (right - 12, f(0, -2.6)[1]))
    return 520, 'Storey names and level numbers', 'Section through a house. The storey of the main entrance is the ground floor, number 00, its floor is z = 0. Counted upwards: mezzanine 01, first floor 02, attic 03, loft 04. Counted downwards: basement -1 with the storey code u1. In all other storeys the code is the number.', d


# Guide, "Rooms: name and number", ground floor in the plan: number, name, place of the number in metres
ROOMS = [('001', 'Entrance hall', 7.5, 1.9), ('002', 'Study', 2.5, 2.2), ('003', 'Cupboard', 1.05, 4.7), ('004', 'Dining room', 2.5, 8.4), ('005', 'Salon', 7.5, 9.2), ('006', 'Library', 12.5, 8.4), ('007', 'Music room', 12.5, 2.6),
         ('008', 'Stair hall', 6.7, 5.5), ('009', 'Lift', 9.1, 4.55), ('010', 'Terrace', 7.5, 12.2)]
ROOM_ID = [('mai', 'building part', 'main building'), ('00', 'storey code', 'ground floor'), ('004', 'running number', 'fourth room')]


def room_numbering():
    f = flat(18, 464, 32); d = text((16, 30), 'Ground floor from above', 'h') + rect('top', f, 4.2, 11, 10.8, 12.9); t = .35
    walls = [(0, 0, 6.8, t), (8.2, 0, 15, t), (0, t, t, 11), (15 - t, t, 15, 11), (t, 11 - t, 6.8, 11), (8.2, 11 - t, 15 - t, 11), (4.9, t, 5.1, 1.4), (4.9, 2.4, 5.1, 5.7), (4.9, 6.7, 5.1, 11 - t), (9.9, t, 10.1, 1.4), (9.9, 2.4, 10.1, 8.4), (9.9, 9.4, 10.1, 11 - t),
             (t, 5.4, 4.9, 5.6), (10.1, 5.4, 15 - t, 5.6), (1.9, 4, 2.1, 4.2), (t, 3.8, 2.1, 4), (1.9, 4.95, 2.1, 5.4), (5.1, 3.6, 6.4, 3.8), (7.6, 3.6, 9.9, 3.8), (5.1, 7.4, 8.5, 7.6), (9.5, 7.4, 9.9, 7.6), (8.2, 5.3, 9.9, 5.45), (8.2, 3.8, 8.35, 4.05), (8.2, 5.05, 8.35, 5.45)]
    d += rect('white', f, 0, 0, 15, 11) + ''.join(line('rule', f(5.4 + .3 * i, 6.3), f(5.4 + .3 * i, 7.4)) for i in range(10)) + ''.join(rect('cut', f, *w) for w in walls)
    at = {n: f(x, y) for n, _, x, y in ROOMS}; way = [at['001'], at['002'], f(2.8, 4.7), at['003'], f(3, 4.7), f(3.2, 5.5)] + [at[n] for n in ('004', '005', '006', '007')]
    d += f'<path d="M{"L".join(map(xy, way))}" style="stroke:#8fb6c9;stroke-width:5"/>' + arrow(f(7.5, -1.35), f(7.5, .9)) + text(f(8, -.95), 'main entrance', 'a')
    for n, name, *_ in ROOMS: x, y = at[n]; d += f'<rect class="white" x="{x - 17:.1f}" y="{y - 11:.1f}" width="34" height="22" rx="4" style="stroke:#1c5a78"/>' + text((x, y + 5), n, 'b m') + (text((x, y + (-19 if n in ('004', '006') else 28)), name, 'm') if n not in ('003', '009') else '')
    # the id taken apart
    x0 = 546; d += line('rule', (528, 16), (528, 500)) + text((x0, 30), 'The room id', 'h')
    for x, w, (part, what, means) in zip((x0, x0 + 126, x0 + 262), (76, 60, 76), ROOM_ID): d += text((x + w / 2, 76), part, 'big code m') + line('arrow', (x, 90), (x, 97), (x + w, 97), (x + w, 90)) + line('dim', (x + w / 2, 97), (x + w / 2, 106)) + text((x + w / 2, 123), what, 'b m') + text((x + w / 2, 143), means, 'm')
    d += text((x0 + 101, 74), '-', 'big code m') + text((x0 + 224, 74), '-', 'big code m')
    # wall letters
    g = flat(600, 440, 40); T = .3; d += line('rule', (x0, 172), (944, 172)) + text((x0, 200), 'The walls of a room', 'h') + rect('white', g, 0, 0, 4.9, 5) + ''.join(rect('cut', g, *w) for w in ((-T, -T, 4.9 + T, 0), (-T, 5, 4.9 + T, 5 + T), (-T, 0, 0, 5), (4.9, 1.3, 4.9 + T, 5), (4.9, 0, 4.9 + T, .3)))
    d += arrow(g(6.1, .8), g(4.4, .8)) + text(g(5.45, 1.75), 'entrance\ndoor', 'a')
    for n, x, y in (('a', 4.45, 2.6), ('b', 2.45, .5), ('c', .95, 2.6), ('d', 2.45, 4.5)): d += circle('pale', g(x, y), 13) + text((g(x, y)[0], g(x, y)[1] + 5), n, 'b m')
    d += rect('side', g, 0, 2.1, .5, 3.1) + text(g(1.5, 2.7), 'stove on\nwall c', 'q') + curve('arrow', f'M{xy(g(4.1, 1.75))}Q{xy(g(3.9, .8))} {xy(g(3.2, .65))}') + arrow(g(3.25, .66), g(3, .6)) + text((x0, 478), 'clockwise from the wall with the entrance door', 'q')
    return 514, 'Room numbers, room id and wall letters', 'Plan of a ground floor with ten rooms. 001 is the entrance hall behind the main entrance, 002 the room on the left as you come in, 003 the cupboard that opens from it. 004 to 007 follow clockwise along the exterior walls, 008 is the stair hall inside, 009 the lift, 010 the terrace. The room id mai-00-004 means main building, ground floor, fourth room. The walls of a room are a, b, c, d, clockwise from the wall with the entrance door.', d


def family_type_instance():
    d = ''.join(text((x, 30), head, 'h') + text((x, 51), sub, 'q') for x, head, sub in ((16, 'Family', 'the design'), (268, 'Type', 'size and finish'), (610, 'Instance', 'the place')))
    f = flat(56, 232, 54); d += casement(f, .2, 0, 1.2, 2.5) + text((16, 276), 'Window, casement,\nsegmental head', 'b')
    g = flat(270, 232, 54); d += casement(g, .4, 0, 1, 2.1) + casement(g, 3.2, 0, .8, 1.4) + dim(g(.4, -.38), g(1.4, -.38)) + dim(g(3.2, -.38), g(4, -.38)) + text((268, 276), '1000 × 2100,\noak, painted white', 'b') + text((418, 276), '800 × 1400,\noak, painted white', 'b')
    h = flat(618, 232, 25); d += rect('front', h, 0, 0, 12.6, 6.2) + rect('roof', h, -.4, 6.2, 13, 6.55)
    for i in range(5): x = .9 + i * 2.45; d += casement(h, x + .1, 4.2, .8, 1.4) + (casement(h, x, .9, 1, 2.1) if i != 2 else rect('wood1', h, x - .1, 0, x + 1.1, 2.6) + line('', h(x + .5, 0), h(x + .5, 2.6)))
    d += text((610, 276), 'Nine windows, W01 to W09: each has\nits own id, storey and room', 'b') + arrow((180, 160), (240, 160)) + arrow((540, 160), (596, 160))
    d += line('rule', (16, 314), (944, 314)) + verdict(16, 342, True, '1 family, 2 types, 9 instances') + verdict(320, 342, False, '9 families: Window_1, Window_2, Window_3 and so on')
    return 380, 'Family, type and instance', 'One window design is the family: Window, casement, segmental head. It has two types, 1000 × 2100 and 800 × 1400, both oak, painted white. They are placed nine times on a front; each place is an instance. Wrong would be nine families for the same window.', d


def levels_of_detail():
    d = ''; levels = [('100', 'Plain body: right\nposition and size'), ('200', 'Recognisable shape,\nmain dimensions'), ('300', 'Exact outline, openings,\nvisible profiles'), ('350', '300 plus fine profiles')]
    for i, (n, words) in enumerate(levels):
        x = 16 + i * 238; f = flat(x + 42, 262, 62); p = flat(x + 42, 342, 62); d += text((x, 40), n, 'big') + text((x, 374), words) + rect('front', f, -.55, -.35, 1.75, 3.05)
        if i == 0: d += rect('glass', f, 0, 0, 1.2, 2.5)
        if i == 1: d += rect('side', f, -.15, -.12, 1.35, 2.65) + rect('white', f, 0, 0, 1.2, 2.5) + rect('glass', f, .12, .12, .55, 2.38) + rect('glass', f, .65, .12, 1.08, 2.38)
        if i == 1: d += rect('side', f, -.28, 2.76, 1.48, 2.92)
        if i >= 2: d += rect('side', f, -.22, 2.74, 1.42, 2.83) + rect('side', f, -.28, 2.83, 1.48, 2.92)
        if i == 3: d += line('', f(-.22, 2.785), f(1.42, 2.785)) + line('', f(-.28, 2.86), f(1.48, 2.86)) + line('', f(-.28, 2.89), f(1.48, 2.89))
        if i >= 2: d += casement(f, 0, 0, 1.2, 2.5)
        if i == 3: d += ''.join(arched(f, -e, 0, 1.2 + 2 * e, 2.5 + e, .18, '') for e in (.11, .05)) + ''.join(rect('', f, a, 2.5 * b + .04, a + .34, 2.5 * c - .04) for a in (.165, .695) for b, c in ((.05, .34), (.34, .62), (.62, .88))) + line('', f(-.25, -.06), f(1.45, -.06)) + circle('dot', f(.6, 1.1), 2.2)
        for m in (lambda a: a, lambda a: 1.2 - a):          # cut from above, left and right of the opening
            d += area('cut', *(p(m(a), b) for a, b in ((-.55, 0), (-.55, .6), (0, .6), (0, 0) if i < 2 else (0, .3), *([] if i < 2 else [(-.08, .3), (-.08, 0)]))))
            if i == 1: d += rect('side', p, m(-.15), -.07, m(0), 0)
            if i >= 2: d += rect('side', p, m(-.156), -.09, m(0), .2)
            if i == 3: d += rect('side', p, m(-.12), -.14, m(-.05), -.09) + line('', p(m(-.156), -.03), p(m(0), -.03))
        d += rect('glass', p, 0, .2, 1.2, .3) if i == 0 else rect('white', p, 0, .2, 1.2, .32) + rect('glass', p, .12, .24, .55, .28) + rect('glass', p, .65, .24, 1.08, .28)
    return 408, 'The same window at four levels of detail', 'The same window four times, from the front and cut from above. Level 100: a plain panel in the right place and size. Level 200: hood, surround, frame and two sashes as simple shapes. Level 300: exact outline with segmental head, sill and glazing bars. Level 350: in addition the fine profiles of surround, hood and sashes.', d


def views_of_the_web_viewer():
    L, B, H, R = 10, 7, 2.8, 5.2; T = .4; d = ''.join(text((x, 30), head, 'h') for x, head in ((16, 'Exterior'), (340, 'Dollhouse'), (690, 'Floor plan')))
    f = iso(22, 184, 17.6)
    d += area('roof2', f(-.3, B / 2, R), f(L + .3, B / 2, R), f(L + .3, B + .2, H - .1), f(-.3, B + .2, H - .1)) + area('side', f(L, 0), f(L, B), f(L, B, H), f(L, B / 2, R - .15), f(L, 0, H)) + area('front', f(0, 0), f(L, 0), f(L, 0, H), f(0, 0, H))
    for x in (1, 3.2, 7.7): d += area('glass', f(x, 0, .8), f(x + 1.1, 0, .8), f(x + 1.1, 0, 2.1), f(x, 0, 2.1)) + line('', f(x + .55, 0, .8), f(x + .55, 0, 2.1))
    d += area('wood1', f(5.7, 0), f(6.7, 0), f(6.7, 0, 2.1), f(5.7, 0, 2.1)) + area('glass2', f(L, 1, .8), f(L, 2.1, .8), f(L, 2.1, 2.3), f(L, 1, 2.3)) + area('glass2', f(L, 4.2, 1.7), f(L, 5.3, 1.7), f(L, 5.3, 2.3), f(L, 4.2, 2.3))
    d += area('roof', f(-.3, -.2, H - .1), f(L + .3, -.2, H - .1), f(L + .3, B / 2, R), f(-.3, B / 2, R))
    f = iso(346, 184, 17.6)                                 # painted from back to front
    d += box(f, 0, 0, -.25, L, B, 0, FLOOR) + box(f, .4, 5.3, 0, 2.4, 6.8, .5, ('white', 'wood1', 'wood2')) + box(f, .4, 5.3, .5, .9, 6.8, .7, ('white', 'grey1', 'grey2'))
    d += wall_with_door(f, 'x', 3.2, 0, 5, (3.4, 4.4)) + furniture(lambda x, y, z=0: f(x + 1, y + 1.2, z)) + wall_with_door(f, 'y', 5, 0, B, (1.2, 2.2))
    d += ''.join(box(f, 5.6 + i * .32, 5.6, 0, 5.92 + i * .32, 6.8, 2.5 - i * .28, ('top', 'front', 'side')) for i in range(9)) + box(f, 7.4, 1.2, 0, 9.2, 2.1, .45, WOOD)
    d += line('hid', f(0, 0), f(0, 0, H), f(L, 0, H), f(L, B, H), f(L, B)) + line('hid', f(L, 0), f(L, 0, H), f(L, B / 2, R), f(0, B / 2, R), f(0, 0, H)) + line('hid', f(L, B, H), f(L, B / 2, R))
    p = flat(692, 262, 25); leaf = lambda a, b, c: curve('', f'M{xy(p(*a))}L{xy(p(*b))}A25 25 0 0 1 {xy(p(*c))}')
    walls = [(0, 0, 1, T), (2.1, 0, 3.2, T), (4.3, 0, 5.7, T), (6.7, 0, 7.7, T), (8.8, 0, L, T), (L - T, T, L, 1), (L - T, 2.1, L, B - T), (0, B - T, L, B), (0, T, T, B - T), (T, 3.2, 3.4, 3.4), (4.4, 3.2, 5, 3.4), (5, T, 5.2, 1.2), (5, 2.2, 5.2, B - T)]
    d += rect('floor', p, 0, 0, L, B) + ''.join(rect('cut', p, *w) for w in walls) + ''.join(rect('glass', p, x, .12, x + 1.1, .28) for x in (1, 3.2, 7.7)) + rect('glass', p, L - .28, 1, L - .12, 2.1)
    d += leaf((5.7, T), (5.7, 1 + T), (6.7, T)) + leaf((3.4, 3.4), (3.4, 4.4), (4.4, 3.4)) + leaf((5, 2.2), (4, 2.2), (5, 1.2)).replace('0 0 1', '0 0 0')
    d += rect('wood', p, 1.2, 1.2, 2.7, 2.15) + rect('white', p, .6, 5, 2.6, 6.4) + rect('wood', p, 7.4, 1.2, 9.2, 2.1) + ''.join(rect('top', p, 5.4 + i * .32, 5.3, 5.72 + i * .32, 6.6) for i in range(9)) + arrow(p(8.1, 5.95), p(5.6, 5.95), 'lead', 'dot')
    d += text((16, 312), 'Everything is shown.') + text((340, 312), 'Kept', 'b') + text((340, 332), 'floors, interior walls, doors, stairs, furniture') + text((340, 360), 'Hidden, drawn dashed here', 'b') + text((340, 380), 'roof, ceilings, exterior walls with windows,\nand everything fixed to them')
    d += text((690, 312), 'Cut 1 m above the floor. The small\nhigh window on the right does not\nshow: its sill is higher than 1 m.')
    return 416, 'The same house in three views', 'The same small house three times. Exterior: everything is shown. Dollhouse: roof, ceilings, exterior walls and everything fixed to them are hidden, here drawn dashed; floors, interior walls, doors, stairs and furniture stay. Floor plan: cut 1 m above the floor, so a window with a higher sill does not show.', d


def walking_through_the_model():
    f = flat(16, 214, 55); top = 2.9; d = rect('ground', f, 0, -1.15, 2.6, -.96)
    d += area('cut', f(2.05, -.96), f(2.05, -.64), f(2.6, -.64), f(2.6, -.32), f(3.15, -.32), f(3.15, 0), f(12.6, 0), f(12.6, -.3), f(3.6, -.3), f(3.6, -1.15), f(2.05, -1.15)) + ''.join(rect('cut', f, *r) for r in ((3.15, top, 16.85, top + .3), (16.5, -1.6, 16.85, top), (3.15, 2.15, 3.5, top), (7.7, 2.15, 7.9, top), (12.4, 2.15, 12.6, top)))
    d += rect('wood', f, 3.28, 0, 3.38, 2.15) + rect('wood2', f, 7.75, 0, 7.85, 2.15) + rect('glass', f, 9.4, .9, 10.6, 2.3) + line('', f(10, .9), f(10, 2.3)) + ''.join(rect('wood1', f, *r) for r in ((8.6, 0, 8.68, .95), (8.68, .4, 9.1, .47), (9.02, 0, 9.1, .4)))
    d += visitor(f, 5.6, 0) + dim(f(5.05, 0), f(5.05, 1.93), '1.93 m', -8, 5, 'a e') + dim(f(5.32, 2.15), f(5.88, 2.15), '0.56 m', 0, -9) + line('dim', f(5.6, 1.65), f(6.05, 1.65)) + text(f(6.12, 1.56), 'eye 1.65 m', 'a') + dim(f(1.8, -.96), f(1.8, -.64), '0.32 m', -10, 5, 'a e')
    d += arrow(f(2.6, .6), f(4.4, .6)) + arrow(f(6.3, .6), f(7.66, .6)) + visitor(f, 11.4, 0) + rect('hid', f, 12.6, -.3, 16.5, 0)
    d += f'<g transform="rotate(24 {f(14.4, -.3)[0]:.0f} {f(14.4, -.3)[1]:.0f})">' + visitor(f, 14.4, -1.25) + '</g>' + line('ring', f(15.6, .5), f(15.6, -1.1)) + area('no', f(15.6, -1.4), f(15.49, -1.1), f(15.71, -1.1))
    d += text((16, 324), 'Steps', 'b') + text((16, 345), 'up to 0.32 m each') + text((166, 324), 'Leaf with role decoration', 'b') + text((166, 345), 'visitors walk through') + text((376, 324), 'Leaf with role door', 'b') + text((376, 345), 'solid, visitors stop')
    d += verdict(540, 324, True, 'Floor under the whole room') + verdict(752, 324, False, 'No floor: the visitor falls')
    return 362, 'Walking through the model', 'Section through a house. The visitor is 0.56 m wide and 1.93 m high, sees from 1.65 m and climbs steps of up to 0.32 m. A door leaf with the role decoration lets visitors walk through, a leaf with the role door stops them. Right: a floor under the whole room. Wrong: a room without a floor, the visitor falls.', d


def shown_blank_or_estimated_room():
    d = ''; A, B, H = 3.9, 3.3, 2.5
    panels = [('Public source', 'Dining room', True, 'Contents as in the source'), ('Not public', 'Not public', True, 'Floor and door, but blank'), ('No data', 'Not public', True, 'Size estimated, blank'), ('Left out', '', False, 'A hole or a solid block')]
    for i, (head, name, good, words) in enumerate(panels):
        x = 16 + i * 238; f = iso(x, 178, 33); d += text((x, 30), head, 'h') + verdict(x, 282, good, words)
        if i == 3: d += box(f, 0, 0, 0, A, B, H, GREY); continue
        edge = 'hid ' if i == 2 else ''; tones = [edge + t for t in (('floor', 'top', 'front', 'wood1') if i == 0 else ('white', 'white', 'white', 'grey'))]
        d += area(tones[0], f(0, 0), f(A, 0), f(A, B), f(0, B)) + (''.join(line('rule', f(0, y), f(A, y)) for y in (.55, 1.1, 1.65, 2.2, 2.75)) if i == 0 else '') + area(tones[1], f(0, 0), f(0, B), f(0, B, H), f(0, 0, H)) + area(tones[2], f(0, B), f(A, B), f(A, B, H), f(0, B, H)) + area(tones[3], f(2.5, B), f(3.4, B), f(3.4, B, 2.05), f(2.5, B, 2.05))
        if i == 0: d += area('glass', f(0, .9, .8), f(0, 2.2, .8), f(0, 2.2, 2.1), f(0, .9, 2.1)) + line('', f(0, 1.55, .8), f(0, 1.55, 2.1)) + area('wood', f(.5, B, 1.1), f(1.5, B, 1.1), f(1.5, B, 1.9), f(.5, B, 1.9)) + furniture(lambda a, b, z=0: f(a + 1.1, b + 1.1, z))
        d += text((x, 328), f'Name: {name}', 'b')
    return 346, 'Room shown, blank, estimated or left out', 'Four times the same room. With a public source: furniture, floor and wall as in the source, name Dining room. Not public: the room with floor and door, but blank, name Not public. No data: size estimated, drawn dashed here, blank, name Not public. Wrong: the room is left out or a solid block.', d


def parts_of_a_front():
    f = flat(150, 456, 34); d = text((16, 30), 'Front', 'h')
    d += area('roof', f(-.4, 7.9), f(1.9, 11), f(8.1, 11), f(8.1, 7.9)) + rect('front', f, 2.7, 9.9, 3.3, 11.7) + rect('side', f, 2.6, 11.7, 3.4, 11.85) + rect('front', f, 4.6, 8.4, 6, 9.9) + area('roof2', f(4.4, 9.9), f(6.2, 9.9), f(5.3, 10.6)) + window(f, 4.95, 8.6, .7, 1.1)
    d += rect('front', f, 0, .8, 8.1, 7.5) + rect('side', f, -.1, 0, 8.1, .8) + rect('side', f, -.15, 7.5, 8.1, 7.7) + rect('side', f, -.35, 7.7, 8.1, 7.9) + rect('side', f, -.08, 4, 8.1, 4.25)
    d += ''.join(rect('side', f, 0, a + i * h, .9 if i % 2 else .55, a + (i + 1) * h) for a, h in ((.8, 3.2 / 6), (4.25, 3.25 / 6)) for i in range(6)) + ''.join(window(f, x, y, 1, 1.8) for x in (1.7, 6.2) for y in (1.6, 5))
    d += rect('side', f, 3.65, 0, 5.15, 3.2) + rect('wood1', f, 3.9, .16, 4.9, 2.95) + line('', f(4.4, .16), f(4.4, 2.95)) + rect('side', f, 3.6, 0, 5.2, .16) + window(f, 3.9, 4.45, 1, 2.4) + rect('side', f, 3.1, 4.25, 5.7, 4.45) + ''.join(rect('white', f, 3.2 + i * .285, 4.45, 3.32 + i * .285, 5.35) for i in range(9)) + rect('side', f, 3.1, 5.35, 5.7, 5.47)
    for word, y, to in (('ridge', 86, (2.1, 10.98)), ('hip', 128, (.95, 9.72)), ('eaves', 176, (-.3, 7.85)), ('cornice', 208, (-.05, 7.6)), ('corner stones', 262, (.25, 6)), ('moulding', 322, (.05, 4.12)), ('plinth', 446, (.1, .4))): d += label(word, 118, y, f(*to), 'e')
    for word, y, to in (('chimney', 62, (3.2, 11.4)), ('dormer', 104, (5.85, 9.5)), ('baluster', 296, (5.54, 4.9)), ('surround', 362, (5.05, 2.4)), ('leaf', 398, (4.75, 1.6)), ('threshold', 460, (5.1, .08))): d += label(word, 440, y, f(*to))
    g = flat(700, 300, 92); p = flat(700, 446, 92); d += line('rule', (536, 16), (536, 484)) + text((556, 30), 'Window', 'h')
    d += rect('front', g, -.55, -.3, 1.55, 2.62) + rect('side', g, -.22, 2.28, 1.22, 2.36) + rect('side', g, -.28, 2.36, 1.28, 2.46) + casement(g, 0, 0, 1, 2.1)
    for word, to, y, side in (('hood', (-.24, 2.41), 78, 'e'), ('surround', (-.07, 1.6), 148, 'e'), ('pane', (.25, 1), 212, 'e'), ('sill', (-.14, -.05), 310, 'e'), ('head', (.7, 2.05), 98, ''), ('glazing bar', (.8, 1.302), 170, ''), ('sash', (.93, .8), 230, '')): d += label(word, 636 if side else 858, y, g(*to), side)
    for m in (lambda a: a, lambda a: 1 - a): d += area('cut', *(p(m(a), b) for a, b in ((-.55, 0), (-.55, .6), (0, .6), (0, .3), (-.08, .3), (-.08, 0)))) + rect('side', p, m(-.13), -.08, m(0), .19) + rect('wood', p, m(-.55), .63, m(0), .68)
    d += rect('white', p, 0, .19, 1, .29) + rect('glass', p, .1, .225, .45, .255) + rect('glass', p, .55, .225, .9, .255) + text((556, 352), 'cut from above', 'q') + text((746, 392), 'inside', 'q m') + text((746, 480), 'outside', 'q m')
    for word, to, y, side in (('lining', (-.45, .655), 382, 'e'), ('wall', (-.4, .3), 424, 'e'), ('frame', (.96, .24), 392, ''), ('reveal', (1, .08), 458, '')): d += label(word, 636 if side else 858, y, p(*to), side)
    return 496, 'Names of the parts of a front and a window', 'Left, a front with the names of its parts: ridge, hip, chimney, dormer, eaves, cornice, corner stones, moulding, baluster, surround, leaf, threshold, plinth. Right, a window from the front and cut from above: hood, head, surround, glazing bar, pane, sash, sill, frame, reveal, wall, lining.', d


def common_mistakes():
    def axes(x, y, good):
        f = flat(x, y + 132, 20); d = rect('front', f, 0, 0, 10, 6.4)
        for c, s in ((2, .7), (5, -.6), (8, .65)): d += window(f, c - .7, .7, 1.4, 2.2) + window(f, c - .7 + (0 if good else s), 3.7, 1.4, 2.2) + line('axis', f(c, .1), f(c, 6.3))
        return d + ('' if good else ''.join(arrow(f(c, 6.8), f(c + s * 1.7, 6.8), 'ring', 'no') for c, s in ((2, .7), (5, -.6), (8, .65))))

    def corner(x, y, good):
        f = iso(x + 20, y + 85, 36); d = box(f, 0, 0, 0, 2.2, 2.2, 1.12)
        for e, z0, z1 in ((.2, .95, 1.12), (.42, 1.12, 1.4)): d += box(f, 0, -e, z0, 2.2 + e, 2.2, z1) if good else box(f, 2.2, 0, z0, 2.2 + e, 2.2, z1) + box(f, 0, 0, z0, 2.2, 2.2, z1) + box(f, 0, -e, z0, 2.2, 0, z1)
        return d + ('' if good else circle('ring', f(2.35, -.15, 1.15), 27))

    def door(x, y, good):
        f = flat(x, y + 132, 40); band = lambda a, b: rect('side', f, a, 1, b, 1.24) + line('', f(a, 1.12), f(b, 1.12)); leaves = rect('side', f, 1.75, 0, 3.25, 2.75) + rect('wood1', f, 1.95, 0, 3.05, 2.55) + line('', f(2.5, 0), f(2.5, 2.55))
        return rect('front', f, 0, 0, 5, 3.3) + leaves + (band(0, 1.75) + band(3.25, 5) if good else band(0, 5) + circle('ring', f(2.5, 1.12), 36))

    def railing(x, y, good):
        c, q = (x + 104, y + 100), .7071; far = (x + 178, y + 26); at = lambda *p: [(c[0] + a, c[1] + b) for a, b in p]
        d = text((x, y + 12), 'seen from above', 'q') + area('top', (x, y + 24), (x + 206, y + 24), *at((8, 18)), (x, c[1] + 18)) + line('rail', (x, c[1]), c, far) + line('rail2', (x, c[1]), c, far) + ''.join(circle('white', p, 4) for i in range(3) for p in at((-32 - 22 * i, 0), ((32 + 22 * i) * q, -(32 + 22 * i) * q)))
        return d + (area('side', *at((-18, -15), (-6.2, -15), (2.1, -23.3), (23.3, -2.1), (6.2, 15), (-18, 15))) if good else area('side', *at((-18, -15), (12, -15), (12, 15), (-18, 15))) + circle('ring', at((2, 0))[0], 29))

    def lining(x, y, good):
        f = flat(x, y + 132, 20); d = rect('cut', f, 0, 0, 4, 5.4)
        return d + (rect('wood1', f, 4.8, 0, 5.8, 5.4) + dim(f(4, 5.9), f(4.8, 5.9), '3 to 6 mm', 18, 5, 'a') + text(f(6.2, 2.5), 'lining') if good else rect('wood1', f, 3, 0, 4, 5.4) + line('ring', f(4, -.1), f(4, 5.5)) + text(f(4.5, 2.5), 'two surfaces\nin one place', 'q'))

    def stair(x, y, good):
        f = flat(x, y + 126, 20); r = .55 if good else .47; steps = [f(.8, 0)] + [f(.8 + a * .7, b * r) for i in range(8) for a, b in ((i, i + 1), (i + 1, i + 1))]
        return area('cut', *steps, f(6.4, 8 * r - .7), f(2.2, 0)) + rect('cut', f, 0, -.4, 10, 0) + rect('cut', f, 6.4 if good else 7, 3.75, 10, 4.4) + ('' if good else circle('ring', f(6.6, 4), 25))

    pairs = [('Window axes', axes, 'Same axis on every storey', 'Upper windows shifted'), ('Moulding at a corner', corner, 'Runs around the corner', 'Stops at the edge'), ('Moulding at a door', door, 'Ends at the surround', 'Runs across the door'),
             ('Railing at a corner', railing, 'Post follows both sides', 'Post follows one side only'), ('Lining on a wall', lining, 'Small gap, drawn larger here', 'Same plane: it flickers'), ('Stair at a landing', stair, 'Reaches the landing', 'Too low, with a gap')]
    d = ''
    for i, (head, draw, right, wrong) in enumerate(pairs):
        x, y = 16 + i % 2 * 484, i // 2 * 250; d += (line('rule', (16, y + 4), (944, y + 4)) if i in (2, 4) else '') + text((x, y + 32), head, 'h') + draw(x, y + 50, True) + draw(x + 236, y + 50, False) + verdict(x, y + 208, True, right) + verdict(x + 236, y + 208, False, wrong)
    return 742, 'Six common mistakes', 'Six pairs, right and wrong. Windows: the same axis on every storey, not shifted. Moulding: runs around the corner, does not stop at the edge. Moulding at a door: ends at the surround, does not run across the door. Railing: the corner post follows both sides, not only one. Lining: 3 to 6 mm in front of the wall, not in the same plane. Stair: reaches the landing, does not end too low with a gap.', d


PICTURES = [phases_of_a_building, origin_and_reference_points, walls_and_columns_per_storey, storey_names_and_level_numbers, room_numbering, family_type_instance, levels_of_detail,
            views_of_the_web_viewer, walking_through_the_model, shown_blank_or_estimated_room, parts_of_a_front, common_mistakes]


def main():
    wanted = sys.argv[1:]
    for make in PICTURES:
        file = make.__name__.replace('_', '-')
        if wanted and file not in wanted: continue
        height, title, description, drawing = make()
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" aria-labelledby="t d">\n<title id="t">{escape(title)}</title>\n<desc id="d">{escape(description)}</desc>\n'
               f'<defs><style>{STYLE}</style>{HATCH}</defs>\n<rect width="{W}" height="{height}" rx="8" style="fill:#fff;stroke:none"/>\n{drawing.replace("><", ">" + chr(10) + "<")}\n</svg>\n')
        (OUT / f'{file}.svg').write_text(svg, encoding='utf-8', newline='\n'); print(f'{file}.svg  {len(svg.encode()) / 1000:.1f} KB')


if __name__ == '__main__': main()
