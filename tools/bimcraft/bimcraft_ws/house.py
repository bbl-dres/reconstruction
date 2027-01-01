"""Everything the shared scripts must know about ONE building. Metres. Fill in this file first; kit.py, join.py, uniform.py and the checks read it.
Frame: x along the main front, y into the building, z up. The origin P0 lies free beside the building: 10 m to the left and 10 m in front of the outer corner P1,
so that P1 is (10, 10, 0). z = 0 is the finished ground floor at the main entrance. The rules are in docs/modeling-guide.md, "Position on the map"."""
ID, NAME = 'example-house', "Example House"                                  # id of the building; its name in the project
PRE = ID + '-'                                                               # every element id begins with it
LEVELS = {'site': -.45, '00': 0.0, '01': 3.0, 'roof': 5.8}                   # storey codes of the modelling guide, Storeys and rooms: u2, u1, 00, 01, 02 ... from below; keep site (ground) and roof (eaves): these two are no storeys. A second building: 'gat-00', 'gat-01'
SETS = {1: '01 Reference points', 10: '10 Envelope', 11: '11 Roof', 20: '20 Interior structure', 21: '21 Interior finishes', 22: '22 Interior furnishing', 40: '40 Terrain and garden', 41: '41 Planting', 50: '50 Context'}      # work sets; keep the numbers
NOT_EXPORTED = ('01',)                                                       # sets that stay in the native model: never in a GLB, locked by the join
BUILDINGS = {'MAI': 'Main house', 'SITE': 'Site', 'CTX': 'Context'}         # first = main building; same names and codes as in web_config.json
MORE_METHODS = {}                                                            # words for XX_Method beside the common ones of kit.py: {word: best confidence}; explain them in web_config.json, "methods"
# The source list: number -> (id in references/manifest.json, date that the source shows: the photograph or survey, not the download). Every element names such a number
SOURCES = {'XX-S001': ('ref-REPLACE', '2026'),                               # sketch with plans and section
           'XX-S002': ('ref-REPLACE', '2026')}                               # coordinates of the building corners (survey)
# name -> (colour, transparency %). Name: material, colour or finish. Every colour only once. First material = outer walls. Name the photograph a colour was measured in.
MATERIALS = {'XX Render, white': ('#eceae1', 0), 'XX Clay tile, red-brown': ('#8f5f47', 0), 'XX Wood, painted white': ('#efeeea', 0), 'XX Glass, clear': ('#9fb0b4', 72), 'XX Oak, dark': ('#7a5230', 0),
             'XX Masonry': ('#c4bdb0', 0), 'XX Plaster, white': ('#f0eee8', 0), 'XX Plaster, off-white': ('#ebe8df', 0), 'XX Parquet, oak': ('#bd9058', 0), 'XX Tile, grey': ('#b9b6ae', 0), 'XX Oak, natural': ('#b98a52', 0), 'XX Iron, black': ('#2b2c2e', 0),
             'XX Neutral, light': ('#d6d2c8', 0),                            # floors, walls and ceilings of rooms that are blank or estimated (library: neutral.volume)
             'XX Sandstone, green-grey': ('#aeaa97', 0), 'XX Lawn': ('#6f8a35', 0), 'XX Earth, brown': ('#6b5a45', 0),
             'XX Marker, red': ('#d02020', 0), 'XX Marker, green': ('#20a040', 0), 'XX Marker, blue': ('#2050d0', 0), 'XX Marker, yellow': ('#f0c000', 0), 'XX Marker, black': ('#101010', 0)}      # the last five: points.py
MASONRY = {'XX Render, white'}                                                # outer walls of these: facing 0.03 | masonry | plaster 0.02
PLASTER = ('XX Plaster, white',)                                              # inner walls of these: plaster | masonry | plaster
PARTS = ['building', 'site', 'points']                                       # packages in the order of the join: <name>.py -> out/<name>/
ROOM_PACKAGE = 'building'                                                    # the package that writes out/<name>/rooms.json
GROUPS = (('10',), ('11', '20'), ('21', '22'), ('40',), ('41', '50'))        # sets exported together
GEOREF = dict(crs='EPSG:2056', eastings=2600000, northings=1200000, height=500.0, rotation=12.0, description='INVENTED position for the example', vertical_datum='LN02')      # place of P0. crs: a projected system in metres. rotation: model x from grid east, degrees counter-clockwise. Same values in web_config.json
# At least three building corners from the survey: (name, (x, y, z) in the model, (east, north) or (east, north, height) from the survey, role, place, source).
# Two or more with the role "frame" set the position, at least one "check" only tests it. Never calculate them from P0: that tests nothing
REFERENCE_POINTS = (('P1', (10, 10, 0), (2600007.70, 1200011.86), 'frame', 'south-west corner of the house, left end of the main front', 'XX-S002'),
                    ('P2', (20, 10, 0), (2600017.48, 1200013.94), 'frame', 'south-east corner of the house, right end of the main front', 'XX-S002'),
                    ('P3', (20, 18, 0), (2600015.83, 1200021.75), 'check', 'north-east corner of the house', 'XX-S002'))
VIEW_Z = (-1.5, 9.5)                                                         # height range of the drawings
ELEVATIONS = (('XX Elevation south', (8, 6), (22, 6), 14), ('XX Elevation north', (22, 22), (8, 22), 14), ('XX Elevation east', (24, 8), (24, 20), 16), ('XX Elevation west', (6, 20), (6, 8), 16))      # name, start, end, depth
SECTIONS = (('XX Section through the stair', (11.0, 8), (11.0, 20), 9),)
SHORT = {r'\b%s\b' % k: v[0] for k, v in SOURCES.items()}                    # short name in a source (pattern) -> id in references/manifest.json; add sheet numbers
