"""What an element is: ONE table kind -> element code, IFC class, type and category (sheet "Codes" of docs/information-requirements.xlsx), and the patterns
that find the kind of a native element. The same file for every house; exceptions of one house stand in its web_config.json ("kinds").

The kind is found by the element code of the native element first (parameter ElementCode), then by the element word its family name begins with, and only then by the patterns.
A pattern is tried on "family | part" in small letters, family without the prefix of the project; the first one that fits decides."""
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
import words  # noqa: E402

# kind: (category, element code, IFC class, predefined type, object type with USERDEFINED)
KINDS = {
    'base slab': ('foundation', 'E01.1', 'IfcSlab', 'BASESLAB', None),
    'footing': ('foundation', 'E01.2', 'IfcFooting', 'PAD_FOOTING', None),
    'outer wall': ('exterior-wall', 'E02.1', 'IfcWall', 'SOLIDWALL', None),
    'outer timber wall': ('exterior-wall', 'E02.2', 'IfcWall', 'ELEMENTEDWALL', None),      # half-timbered; name it in "kinds" of web_config.json, as the next one
    'inner timber wall': ('interior-wall', 'E03.3', 'IfcWall', 'ELEMENTEDWALL', None),
    'inner wall': ('interior-wall', 'E03.1', 'IfcWall', 'SOLIDWALL', None),
    'light partition': ('interior-wall', 'E03.2', 'IfcWall', 'PARTITIONING', None),      # only where a source shows it
    'outer column': ('column', 'E04.1', 'IfcColumn', 'COLUMN', None),
    'inner column': ('column', 'E04.2', 'IfcColumn', 'COLUMN', None),
    'outer pilaster': ('column', 'E04.3', 'IfcColumn', 'PILASTER', None),
    'inner pilaster': ('column', 'E04.4', 'IfcColumn', 'PILASTER', None),
    'beam': ('beam', 'E05.1', 'IfcBeam', 'BEAM', None),
    'roof timber': ('beam', 'E05.2', 'IfcMember', 'MEMBER', None),
    'slab': ('slab', 'E06.1', 'IfcSlab', 'FLOOR', None),
    'balcony slab': ('slab', 'E06.2', 'IfcSlab', 'FLOOR', None),            # also loggia and terrace on the building
    'vault': ('vault', 'E06.3', 'IfcSlab', 'USERDEFINED', 'VAULT'),          # masonry or stone; of lath and plaster or unknown build: ceiling
    'flat roof': ('roof', 'E07.1', 'IfcRoof', 'FLAT_ROOF', None),
    'roof': ('roof', 'E07.2', 'IfcRoof', 'FREEFORM', None),                 # the form of the whole roof: "roofForms" in web_config.json
    'roof piece': ('roof', 'E07.2', 'IfcRoof', 'FREEFORM', None),           # ridge tiles, snow guards, valley sheets
    'canopy': ('canopy', 'E07.3', 'IfcRoof', 'FREEFORM', None),
    'chimney': ('chimney', 'E08.1', 'IfcChimney', 'NOTDEFINED', None),
    'flat roof skylight': ('skylight', 'E09.1', 'IfcWindow', 'SKYLIGHT', None),
    'skylight': ('skylight', 'E09.2', 'IfcWindow', 'SKYLIGHT', None),
    'outer window': ('window', 'E10.1', 'IfcWindow', 'WINDOW', None),
    'inner window': ('window', 'E10.2', 'IfcWindow', 'WINDOW', None),
    'outer door': ('door', 'E11.1', 'IfcDoor', 'DOOR', None),
    'building gate': ('door', 'E11.2', 'IfcDoor', 'GATE', None),
    'shutter': ('shading-device', 'E12.1', 'IfcShadingDevice', 'SHUTTER', None),
    'awning': ('shading-device', 'E12.2', 'IfcShadingDevice', 'AWNING', None),
    'gutter': ('gutter', 'E13.1', 'IfcPipeSegment', 'GUTTER', None),
    'downpipe': ('downpipe', 'E13.2', 'IfcPipeSegment', 'RIGIDSEGMENT', None),
    'moulding': ('ornament', 'E14.1', 'IfcCovering', 'MOLDING', None),
    'ornament': ('ornament', 'E14.2', 'IfcCovering', 'CLADDING', None),
    'inner door': ('door', 'E15.1', 'IfcDoor', 'DOOR', None),
    'floor finish': ('floor-finish', 'E17.1', 'IfcCovering', 'FLOORING', None),
    'floor finish on the ground': ('floor-finish', 'E17.2', 'IfcCovering', 'FLOORING', None),
    'ceiling': ('ceiling', 'E18.1', 'IfcCovering', 'CEILING', None),
    'ceiling ornament': ('ceiling-ornament', 'E18.2', 'IfcCovering', 'MOLDING', None),
    'wall finish': ('wall-finish', 'E19.1', 'IfcCovering', 'CLADDING', None),
    'skirting': ('skirting', 'E19.2', 'IfcCovering', 'SKIRTINGBOARD', None),
    'wall ornament': ('wall-ornament', 'E19.3', 'IfcCovering', 'MOLDING', None),
    'inner stair': ('stair', 'E20.1', 'IfcStair', 'STRAIGHT_RUN_STAIR', None),      # other forms: "stairForms" in web_config.json
    'outer stair': ('stair', 'E20.2', 'IfcStair', 'STRAIGHT_RUN_STAIR', None),
    'landing': ('landing', 'E20.3', 'IfcSlab', 'LANDING', None),
    'inner railing': ('balustrade', 'E21.1', 'IfcRailing', 'BALUSTRADE', None),
    'outer railing': ('balustrade', 'E21.2', 'IfcRailing', 'BALUSTRADE', None),
    'inner ramp': ('ramp', 'E22.1', 'IfcRamp', 'STRAIGHT_RUN_RAMP', None),
    'outer ramp': ('ramp', 'E22.2', 'IfcRamp', 'STRAIGHT_RUN_RAMP', None),
    'lift': ('lift', 'E23.1', 'IfcTransportElement', 'ELEVATOR', None),
    'fixed furniture': ('cabinet', 'E24.1', 'IfcFurniture', 'USERDEFINED', 'FIXEDFURNITURE'),
    'fireplace': ('fireplace', 'E24.2', 'IfcSpaceHeater', 'USERDEFINED', 'FIREPLACE'),
    'tiled stove': ('fireplace', 'E24.2', 'IfcSpaceHeater', 'USERDEFINED', 'TILEDSTOVE'),
    'stove': ('fireplace', 'E24.2', 'IfcSpaceHeater', 'USERDEFINED', 'STOVE'),
    'altar': ('fixed-furnishing', 'E24.3', 'IfcFurniture', 'USERDEFINED', 'ALTAR'),
    'pulpit': ('fixed-furnishing', 'E24.3', 'IfcFurniture', 'USERDEFINED', 'PULPIT'),
    'font': ('fixed-furnishing', 'E24.3', 'IfcFurniture', 'USERDEFINED', 'FONT'),
    'organ': ('fixed-furnishing', 'E24.3', 'IfcFurniture', 'USERDEFINED', 'ORGAN'),
    'pew': ('fixed-furnishing', 'E24.3', 'IfcFurniture', 'USERDEFINED', 'PEW'),
    'church furnishing': ('fixed-furnishing', 'E24.3', 'IfcFurniture', 'USERDEFINED', 'CHURCHFURNISHING'),
    'chair': ('chair', 'E25.1', 'IfcFurniture', 'CHAIR', None),
    'table': ('table', 'E25.1', 'IfcFurniture', 'TABLE', None),
    'bench': ('bench', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'BENCH'),
    'desk': ('desk', 'E25.1', 'IfcFurniture', 'DESK', None),
    'shelf': ('shelving', 'E25.1', 'IfcFurniture', 'SHELF', None),
    'sofa': ('furniture', 'E25.1', 'IfcFurniture', 'SOFA', None),
    'bed': ('furniture', 'E25.1', 'IfcFurniture', 'BED', None),
    'cupboard': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'CUPBOARD'),
    'furniture': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'FURNITURE'),
    'chest': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'CHEST'),
    'piano': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'PIANO'),
    'display case': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'DISPLAYCASE'),
    'mirror': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'MIRROR'),
    'tableware': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'TABLEWARE'),
    'decoration': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'DECORATION'),
    'fitting': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'FITTING'),
    'closed room': ('furniture', 'E25.1', 'IfcFurniture', 'USERDEFINED', 'FURNITURE'),      # everything that stands in a room that is not public
    'textile': ('curtain', 'E25.2', 'IfcFurniture', 'USERDEFINED', 'TEXTILE'),
    'fixed lamp': ('light-fixture', 'E26.1', 'IfcLightFixture', 'POINTSOURCE', None),
    'light track': ('light-fixture', 'E26.1', 'IfcLightFixture', 'DIRECTIONSOURCE', None),
    'loose lamp': ('light-fixture', 'E26.2', 'IfcLightFixture', 'POINTSOURCE', None),
    'toilet': ('sanitary-fixture', 'E27.1', 'IfcSanitaryTerminal', 'TOILETPAN', None),
    'washbasin': ('sanitary-fixture', 'E27.1', 'IfcSanitaryTerminal', 'WASHHANDBASIN', None),
    'urinal': ('sanitary-fixture', 'E27.1', 'IfcSanitaryTerminal', 'URINAL', None),
    'sink': ('sanitary-fixture', 'E27.1', 'IfcSanitaryTerminal', 'SINK', None),
    'bath': ('sanitary-fixture', 'E27.1', 'IfcSanitaryTerminal', 'BATH', None),
    'shower': ('sanitary-fixture', 'E27.1', 'IfcSanitaryTerminal', 'SHOWER', None),
    'fixed artwork': ('sculpture', 'E28.1', 'IfcBuildingElementProxy', 'USERDEFINED', 'SCULPTURE'),
    'mural': ('painting', 'E28.1', 'IfcBuildingElementProxy', 'USERDEFINED', 'MURAL'),
    'mosaic': ('painting', 'E28.1', 'IfcBuildingElementProxy', 'USERDEFINED', 'MOSAIC'),
    'stained glass': ('painting', 'E28.1', 'IfcBuildingElementProxy', 'USERDEFINED', 'STAINEDGLASS'),
    'memorial': ('sculpture', 'E28.1', 'IfcBuildingElementProxy', 'USERDEFINED', 'MEMORIAL'),
    'loose sculpture': ('sculpture', 'E28.2', 'IfcBuildingElementProxy', 'USERDEFINED', 'ARTWORK'),
    'picture': ('painting', 'E28.2', 'IfcBuildingElementProxy', 'USERDEFINED', 'ARTWORK'),
    'clock': ('sign-or-clock', 'E28.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'CLOCK'),
    'bell': ('sign-or-clock', 'E28.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'BELL'),
    'inscription': ('sign-or-clock', 'E28.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'INSCRIPTION'),
    'coat of arms': ('sign-or-clock', 'E28.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'COATOFARMS'),
    'weathervane': ('sign-or-clock', 'E28.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'WEATHERVANE'),
    'terrain': ('terrain', 'E29.1', 'IfcGeographicElement', 'TERRAIN', None),
    'path': ('paving', 'E30.1', 'IfcSlab', 'USERDEFINED', 'PATH'),
    'square': ('paving', 'E30.2', 'IfcSlab', 'USERDEFINED', 'SQUARE'),
    'road': ('road', 'E30.3', 'IfcSlab', 'USERDEFINED', 'ROAD'),
    'retaining wall': ('retaining-wall', 'E31.1', 'IfcWall', 'SOLIDWALL', None),
    'free wall': ('retaining-wall', 'E31.2', 'IfcWall', 'SOLIDWALL', None),
    'garden stair': ('stair', 'E32.1', 'IfcStair', 'STRAIGHT_RUN_STAIR', None),
    'garden ramp': ('ramp', 'E32.2', 'IfcRamp', 'STRAIGHT_RUN_RAMP', None),
    'fence': ('fence', 'E33.1', 'IfcRailing', 'USERDEFINED', 'FENCE'),
    'gate': ('gate', 'E33.2', 'IfcDoor', 'GATE', None),
    'fountain': ('water-feature', 'E34.1', 'IfcGeographicElement', 'USERDEFINED', 'FOUNTAIN'),
    'garden chair': ('site-equipment', 'E34.2', 'IfcFurniture', 'CHAIR', None),
    'garden table': ('site-equipment', 'E34.2', 'IfcFurniture', 'TABLE', None),
    'garden bench': ('site-equipment', 'E34.2', 'IfcFurniture', 'USERDEFINED', 'BENCH'),
    'parasol': ('site-equipment', 'E34.2', 'IfcFurniture', 'USERDEFINED', 'PARASOL'),
    'planter': ('site-equipment', 'E34.2', 'IfcFurniture', 'USERDEFINED', 'PLANTER'),
    'trellis': ('site-equipment', 'E34.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'TRELLIS'),
    'flagpole': ('site-equipment', 'E34.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'FLAGPOLE'),
    'bollard': ('site-equipment', 'E34.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'BOLLARD'),
    'bicycle stand': ('site-equipment', 'E34.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'BICYCLESTAND'),
    'garden fitting': ('site-equipment', 'E34.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'GARDENFITTING'),
    'letter box': ('site-equipment', 'E34.3', 'IfcBuildingElementProxy', 'USERDEFINED', 'LETTERBOX'),
    'garden lamp': ('light-fixture', 'E26.1', 'IfcLightFixture', 'POINTSOURCE', None),       # stands outside: names no room
    'pavilion': ('garden-structure', 'E34.4', 'IfcBuildingElementProxy', 'USERDEFINED', 'PAVILION'),
    'pergola': ('garden-structure', 'E34.4', 'IfcBuildingElementProxy', 'USERDEFINED', 'PERGOLA'),
    'rock': ('rockwork', 'E34.5', 'IfcGeographicElement', 'USERDEFINED', 'ROCKWORK'),
    'tree': ('plant', 'E35.1', 'IfcGeographicElement', 'USERDEFINED', 'TREE'),
    'planting': ('plant', 'E36.1', 'IfcGeographicElement', 'USERDEFINED', 'PLANTING'),
    'lawn': ('lawn', 'E36.2', 'IfcGeographicElement', 'USERDEFINED', 'LAWN'),
    'neighbour': ('context-building', 'E37.1', 'IfcBuildingElementProxy', 'USERDEFINED', 'CONTEXTBUILDING'),
    'radiator': ('hvac-equipment', 'E38.1', 'IfcSpaceHeater', 'RADIATOR', None),
    'grille': ('hvac-equipment', 'E38.2', 'IfcAirTerminal', 'GRILLE', None),
    'projector': ('equipment', 'E38.3', 'IfcAudioVisualAppliance', 'PROJECTOR', None),
    'screen': ('equipment', 'E38.3', 'IfcAudioVisualAppliance', 'DISPLAY', None),
}

# internal or external (attribute A42): inside is every space closed on all sides, heated or not; open loggias and the ground are outside; boundary = one side in, one side out
BOUNDARY = r'E01\.1|E02|E07\.[12]|E09|E10\.1|E11'
INTERIOR = r'E03|E04\.[24]|E10\.2|E15|E18\.2|E19\.3|E20\.1|E21\.1|E22\.1|E24|E38'
EXTERIOR = r'E01\.2|E04\.[13]|E06\.2|E07\.3|E08|E12|E13|E14|E20\.2|E21\.2|E22\.2|E29|E3[0-7]'


def environment(kind, open_air):
    """kind of KINDS; open_air (stands in the garden, at the front or in an open loggia) decides where the code leaves it open, for example for a slab or a lamp."""
    code = KINDS[kind][1]; return next((w for w, p in (('boundary', BOUNDARY), ('interior', INTERIOR), ('exterior', EXTERIOR)) if re.match(p, code)), 'exterior' if open_air else 'interior')


def stands(native, category, role):
    """Can a visitor stand on this part? native = its category in BIMCraft. A floor, slab or landing may also be a placed component."""
    return native in ('toposolid', 'floor', 'stair') or category in ('stair', 'landing') or role == 'floor'


def ground_floor(kind, text, low, high, ground):
    """Is this part of a small building its floor (base slab, slab, finish) and not a footing, a threshold or the slab of its roof? low, high = corners (x, y, z), ground = height of its storey. With "smallBuildingFloors" in web_config.json it stays in Dollhouse, as the floors of the house do."""
    return kind != 'footing' and KINDS[kind][0] in ('foundation', 'slab', 'floor-finish') and not re.search(r'\broof', text) and (high[0] - low[0]) * (high[1] - low[1]) > 1 and low[2] < ground + 1.2


# what the viewer does with a category: its role (floors carry, walls stop a walker, decoration is walked through); not listed: decoration
ROLE = {'slab': 'floor', 'landing': 'floor', 'floor-finish': 'floor', 'paving': 'terrain', 'road': 'terrain', 'terrain': 'terrain', 'lawn': 'terrain', 'foundation': 'exterior-wall', 'stair': 'stair', 'ramp': 'stair', 'roof': 'roof', 'gutter': 'roof', 'skylight': 'roof', 'canopy': 'roof', 'chimney': 'roof', 'ceiling': 'ceiling', 'vault': 'ceiling',
        'window': 'window', 'exterior-wall': 'exterior-wall', 'interior-wall': 'interior-wall', 'column': 'interior-wall', 'balustrade': 'decoration', 'lift': 'interior-wall', 'cabinet': 'furniture', 'chair': 'furniture', 'table': 'furniture', 'bench': 'furniture', 'desk': 'furniture', 'shelving': 'furniture', 'furniture': 'furniture',
        'fireplace': 'furniture', 'sanitary-fixture': 'furniture', 'fence': 'decoration', 'retaining-wall': 'exterior-wall', 'garden-structure': 'exterior-wall', 'fixed-furnishing': 'furniture', 'rockwork': 'context', 'plant': 'context', 'site-equipment': 'context', 'water-feature': 'context'}
LOOSE = r'candle|clock|mirror|vase|flower|place setting|bell pull|tray|bowl|lamp|picture|print|hooks|rail|track'      # small or hanging: no obstacle

GROUND = [(r'lawn|meadow|grass', 'lawn'), (r'asphalt|road|drive|parking', 'road'), (r'path|gravel walk', 'path'), (r'gravel|pav|setts|cobble|slab|court|yard|terrace|stone', 'square'), (r'.', 'terrain')]
RULES = {
    'site': [(r'^context building|^garage building|neighbouring building', 'neighbour'), (r'^tree (?!large shrub)', 'tree'), (r'^(tree|hedge|shrub|flower bed|box edging|climber|meadow|plant)\b', 'planting'), (r'^planter|^urn', 'planter'),
             (r'^bench', 'garden bench'), (r'^garden chair', 'garden chair'), (r'^garden table', 'garden table'), (r'^parasol', 'parasol'), (r'^mailbox', 'letter box'), (r'^lamp', 'garden lamp'), (r'neutral body', 'loose sculpture'), (r'^vase', 'fixed artwork'), (r'^flagpole', 'flagpole'), (r'^lift', 'lift'),
             (r'^basin|^fountain|^trough', 'fountain'), (r'^trellis', 'trellis'), (r'^pergola', 'pergola'), (r'^rock|^grotto', 'rock'), (r'^kerb wall', 'free wall'), (r'^gate (leaf|finial)|open leaf|, open$', 'gate'), (r'^gate dressings|^passage frame', 'moulding'), (r'^grille|^fence|^wire fence', 'fence'), (r'^baluster|^balustrade|^railing|^handrail', 'outer railing'),
             (r'downpipe', 'downpipe'), (r'gutter', 'gutter'), (r'^timber shed door', 'outer door'), (r'^timber shed roof', 'flat roof'), (r'^timber shed base', 'base slab'), (r'^gable roof', 'roof'), (r'^garden hut|^greenhouse|^pavilion', 'pavilion'), (r'^rafter', 'roof timber'), (r'^(stair core|foundation)', 'footing'),
             (r'^kerb|^drain|threshold|sill|^yard landing|^perron plate|^rail\b', 'path'), (r'^road', 'road'), (r'^ground', 'terrain'), (r'^perron body', 'retaining wall'), (r'wall|pier|pedestal|coping|block|cheek|plinth|wall top|cap\b', 'free wall')],
    'shell': [(r'shutter', 'shutter'), (r'awning', 'awning'), (r'downpipe', 'downpipe'), (r'gutter', 'gutter'), (r'^chimney', 'chimney'), (r'^dormer trim', 'moulding'), (r'^dormer', 'roof'), (r'door hood', 'canopy'), (r'^(roof|eyebrow) window|^skylight', 'skylight'), (r'^laylight', 'ceiling'), (r'flagpole', 'flagpole'),
              (r'ridge tiles|snow guard|valley sheet|upstand strip|hatch|gable sheet', 'roof piece'), (r'lantern screen', 'shutter'), (r'^steps cheeks', 'free wall'), (r'^steps?\b', 'outer stair'), (r'balcony slab|niche floor|walkway plate', 'balcony slab'), (r'railing|balustrade|baluster', 'outer railing'),
              (r'weathervane', 'weathervane'), (r'coat of arms', 'coat of arms'), (r'^inscription', 'inscription'), (r'^sundial|^clock', 'clock'), (r'finial|urn|relief|grille|grating', 'ornament'), (r'pediment wall|gable wall|gable cheek', 'outer wall'), (r'^pier (base|capital)', 'ornament'), (r'^column|loggia post', 'outer column'), (r'respond', 'outer pilaster'), (r'portico beam|gable beam|loggia beam', 'beam'),
              (r'quoin|corner|strip|panel|ashlar|render|skin|cladding|framework|boarding|boarded arch|front|piers|pedestal|side window', 'ornament'), (r'.', 'moulding')],
    'inside': [(r'^wall (filling|gable)|^stair wall|^passage cheeks|^chimney breast', 'inner wall'), (r'^stair (rods|riser)|^threshold', 'wall ornament'), (r'runner', 'textile'), (r'^stair first', 'inner stair'), (r'^stair well|^dormer lining', 'wall finish'), (r'baluster|handrail|newel|^stair parapet', 'inner railing'),
               (r'^(column|pier) base|^column capital|^trophy|^wall field raised', 'wall ornament'), (r'^cupboard|^unit|^radiator case', 'fixed furniture'), (r'^radiator', 'radiator'), (r'shutter', 'shutter'), (r'light strip', 'fixed lamp'), (r'grille', 'grille'), (r'^tiled stove', 'tiled stove'), (r'^stove', 'stove'), (r'^chimneypiece|^fireplace|^hearth', 'fireplace'),
               (r'skirting|^panelling base', 'skirting'), (r'^(masonry|stone) vault', 'vault'), (r'^ceiling (rose|rosette|ornament|stucco|cornice|moulding)|^cornice|^rosette', 'ceiling ornament'), (r'^ceiling|^coffered|^cove|vault|^corbel|^lantern|^laylight', 'ceiling'), (r'^pilaster|^pier facing', 'inner pilaster'),
               (r'^wall|^panel|^wainscot|^window breast|reveal|recess|casing|niche|lining|facing on|fabric', 'wall finish'), (r'.', 'wall ornament')],
    'furnish': [(r'^picture hooks', 'fitting'), (r'^(picture|print)', 'picture'), (r'neutral body', 'loose sculpture'), (r'^fireplace', 'fireplace'), (r'^altar', 'altar'), (r'^pulpit', 'pulpit'), (r'^font', 'font'), (r'^organ\b', 'organ'), (r'^pew', 'pew'), (r'^screen|^projector', 'screen'), (r'^wc', 'toilet'), (r'^washbasin', 'washbasin'), (r'^bed canopy|curtain (?!rail|track|pole$)|^carpet|^mat\b|^blind|^bell pull|^curtain', 'textile'),
                (r'^light track|^light linear', 'light track'), (r'table lamp|floor lamp|uplighter', 'loose lamp'), (r'^(chandelier|lantern|sconce|ceiling lamp|pendant|wall light)', 'fixed lamp'), (r'^(armchair|chair|stool|tub chair)', 'chair'), (r'^(canape|settee|chaise|sofa)', 'sofa'), (r'^bed', 'bed'), (r'^bench', 'bench'),
                (r'^(bureau|secretaire|secretary)', 'desk'), (r'^(unit|cupboard|cafe|counter|lockers|coat rail)', 'fixed furniture'), (r'^(table|gueridon|console|dressing table|trolley|cafe table)', 'table'), (r'^(bookcase|shelf)', 'shelf'), (r'^(commode|armoire)', 'cupboard'), (r'^mirror', 'mirror'), (r'^clock', 'clock'), (r'^place setting', 'tableware'), (r'.', 'decoration')],
}
RULES['furnish'].insert(0, (r'^cafe table', 'table')); RULES['furnish'].insert(0, (r'^curtain (rail|track)', 'fitting')); RULES['roof'] = RULES['shell']


# element word -> kind, where the kind has another name; words not listed here have a kind of the same name or stand for every kind of their code
SAME = {'armchair': 'chair', 'stool': 'chair', 'bookcase': 'shelf', 'dormer': 'roof', 'roof trim': 'roof piece', 'glass roof': 'skylight', 'curtain': 'textile', 'carpet': 'textile', 'spotlight': 'light track', 'street lamp': 'garden lamp', 'sculpture': 'fixed artwork', 'sundial': 'clock',
        'chandelier': 'fixed lamp', 'pendant lamp': 'fixed lamp', 'ceiling lamp': 'fixed lamp', 'wall lamp': 'fixed lamp', 'lantern': 'fixed lamp', 'floor slab': 'slab', 'terrace slab': 'balcony slab', 'court': 'square', 'terrace': 'square', 'drive': 'road', 'meadow': 'lawn', 'garden wall': 'free wall', 'garden gate': 'gate', 'gate': 'building gate'}

GENERAL = ('furniture', 'garden fitting', 'church furnishing')      # element words that stand for every kind of their code: the rest of the name says which


def candidates(name, code=None):
    """Kinds that fit the element code and the element word of a family or type name; the most general one first. Empty: neither says anything."""
    w = words.word(name); C = words.codes(name, code); K = [k for k, v in KINDS.items() if v[1] in C]; own = SAME.get(w, w)
    if own in KINDS and own not in GENERAL and (code is None or KINDS[own][1] == code): return [own]
    return sorted(K, key=lambda k: k not in (*GENERAL, 'fixed furniture', 'skylight', 'roof'))


def decide(name, code, old, region, text):
    """Kind by code and word; old (kind by native tool and patterns) decides only between kinds that both leave open, for example an inner and an outer door."""
    K = candidates(name, code)
    if not K or old in K: return old
    if K == ['vault'] and not code and not re.search(r'masonry|stone|brick', text): return 'ceiling'      # the word alone does not say how it is built: E18.1, vault of unknown build
    rest = words.bare(name).lower().partition(', ')[2] + ' | ' + text.partition('|')[2].strip()      # without the element word: "garden fitting, letter box" -> "letter box"
    more = find(RULES.get('inside' if region == 'finish' else region, []), rest); named = [k for k in K if re.search(r'\b%s\b' % re.escape(k), rest)]
    if more in K: return more
    if named: return named[0]
    side = 'inner ' if region in ('inside', 'finish', 'furnish') else 'outer '; return next((k for k in K if k.startswith(side)), K[0])


def find(rules, text): return next((k for p, k in rules if re.search(p, text)), None)


def native(region, cat, text, both, outbuilding):
    """Kind of an element drawn with a tool of its own (wall, floor, door ...); None for placed families. both: rooms on both sides."""
    site = region == 'site'; out = region in ('shell', 'roof') or outbuilding
    if cat == 'toposolid': return find(GROUND, text)
    if cat == 'wall': return ('outer wall' if outbuilding else 'retaining wall' if re.search(r'retaining|terrace|platform|slope|area way', text) else 'free wall') if site else 'wall finish' if region == 'finish' else 'inner wall' if region == 'inside' else 'outer wall'
    if cat == 'floor': return ('base slab' if outbuilding else 'garden stair' if re.search(r'\bsteps?\b', text) else 'garden ramp' if re.search(r'\bramp', text) else 'free wall' if re.search(r'coping|cap\b|cheek', text) else 'square') if site else 'landing' if 'landing' in text and region != 'finish' else 'floor finish' if region == 'finish' or 'finish' in text else 'base slab' if re.search(r'\b(base|foundation) slab', text) else 'balcony slab' if region == 'shell' and re.search(r'balcony|loggia|terrace', text) else 'slab'
    if cat == 'ceiling': return 'ceiling'
    if cat == 'roof': return 'ceiling' if region in ('inside', 'finish') else 'skylight' if re.search(r'glass|skylight (?!of)', text) and 'metal' not in text else 'roof'
    if cat == 'column': return 'outer column' if site or out else 'inner column'
    if cat == 'beam': return 'beam'
    if cat == 'railing': return 'outer railing' if site or out else 'inner railing'
    if cat == 'ramp': return 'garden ramp' if site else 'outer ramp' if out else 'inner ramp'
    if cat == 'stair': return 'garden stair' if site else 'outer stair' if out else 'inner stair'
    if cat == 'door': return 'outer door' if outbuilding else 'gate' if site else ('moulding' if out else 'wall ornament') if re.search(r'opening|portal', text) else 'inner door' if region in ('inside', 'finish') or both else 'outer door'
    if cat == 'window': return 'inner window' if both or region == 'inside' else 'outer window'


# what the drawing of a type leaves out (types[].simplification)
def simplification(kind, lod):
    if kind == 'picture': return 'Neutral canvas: the picture is left out'
    if kind in ('loose sculpture',): return 'Neutral body: the work of art is left out'
    if kind in ('tree', 'planting'): return 'Generic crown and foliage of the species or group, no portrait of the plant'
    if kind == 'closed room': return 'Neutral furniture of a room that is not public'
    return {'100': 'Plain body: position and overall size only', '200': 'Recognisable shape and main dimensions, details left out'}.get(str(lod))
