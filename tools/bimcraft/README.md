# BIMCraft starter kit

The scripts for a new building model, with a tiny invented example house that passes every step. How to use them, in order: [Start a new building](../../docs/start-a-building.md).

`new_building.py` creates the folder of the building. The two halves of the kit work differently:

- **Model** (`bimcraft_ws/`): copied. Each building works with its own copy in `work/build/bimcraft_ws/`. Correct a mistake in a shared script here first, then in the copies.
- **Release files** (`web_bimcraft/`): not copied. The code stands only here and all buildings use it. A building keeps its data in `work/build/web_bimcraft/`.

**Change for each building:** `house.py`, `SPEC.md`, `building.py`, `site.py`, `views/check.json`, `web_config.json`, `texts.py`, `views.json`, `routes.json`, `material_map.csv`, `rooms_en.csv`. All other files are shared.

| File | What it is for |
|---|---|
| `new_building.py` | Creates the folder of a new building from the template and this kit; `--to FOLDER` for a trial in another place |
| `start_file.py` | For people who draw by hand ([how to](../../docs/modeling-guide.md#18-drawing-by-hand)): makes `start/start.bimt` and `start/project-workbook.xlsx`; with `--code` and `--name` for one building. `take` turns a drawn file into a package: gives ids, fills in what follows from the drawing, lists what a person must say |
| `requirements.txt` | Python packages that the kit needs |
| `words.py` | Element words of the sheet *Codes*; says why a name is refused |
| `names.py` | Gives families and types new names from one list, `names.csv` |
| **`bimcraft_ws/`** | **The model** |
| `house.py` | Data of the building: source list, levels, work sets, materials, position, reference points |
| `SPEC.md` | The specification for people: origin, levels, packages, joints |
| `kit.py` | Commands for walls, slabs, openings, components; alone: an empty model |
| `building.py`, `site.py` | The example packages; copy them for your own |
| `points.py` | Marker at the origin and reference points; tests the position |
| `moulding.py`, `texturen.py`, `roof_tiles.py` | Helpers for profiles, for textures of materials and for roofs of tiles |
| `join.py` | Joins the packages; `export` writes the GLB files; `shapes` looks for equal planes and other faults |
| `uniform.py`, `glbtool.py` | Used by `join.py`: attributes, types, reading GLB files |
| `door_check.py`, `plant_check.py`, `bim_audit.py` | Checks: doors, plants, building information |
| `render.sh`, `render_bl.py`, `views/check.json` | Pictures with Blender |
| **`web_bimcraft/`** | **The release files** |
| `web_bimcraft.py` | Makes and tests web files, building data (`bim.json`), position record and IFC; lists what is not known |
| `place.py` | Finds the building and its folders; version of the export |
| `bim_data.py` | Evidence, openings, room outlines, values that are not known |
| `room_rules.py` | What is shown of a room: its contents, its public source, its id |
| `type_ids.py` | Keeps the ids of families and types when names change |
| `element_ids.py` | Keeps the ids of elements when a room or a word changes |
| `hanging.py` | Dollhouse: finds what is fixed to a hidden wall |
| `envelope.py` | Dollhouse: finds the outer walls and what lines them, from the rooms and the open air |
| `limits.py` | Invisible limits for Walk |
| `elements.py` | One table: what a part is, its element code and IFC class. Found by code, then by element word, then by patterns |
| `glb_release.py`, `mesh_clean.py` | Writing GLB files, cleaning surfaces |
| `check_stage.py`, `check_stage.mjs` | Tests of the finished files |
| `preview.py` | Shows the result in the viewer on this computer |
| `example/` | The data of the example house; `new_building.py` copies them |

## Names

A family is called `<element word>, <kind>, <what is special>`, for example "Door, panelled, two leaves". The element word stands in the sheet *Codes* of the information requirements. The kit refuses other first words, "Standard", numbers and places. Write the name without the two letters of the building: the kit puts them in front. A type begins with its size: "1000 x 2100, oak". Without a difference it is "One size". Types of native tools hold both: "Exterior wall, 400 thick, sandstone".

**Element code:** `prov(..., code='E11.1')` writes `XX_ElementCode`. It is needed only where the word leaves the kind open.

**Renaming a model that exists:** write `work/build/names.csv`; the package scripts keep their old names. The kit applies the list when it writes a package.

| Column | Content |
|---|---|
| old family | Name in the package script. For a native type: `wall`, `floor`, `ceiling`, `roof`, `stair`, `railing`, `toposolid` ... |
| old type | Name in the script. Empty: all types of the family |
| new family, new type | New names. Empty new type: it stays, "Standard" becomes "One size" |
| element code | Is written to every element of the type |

`py tools/bimcraft/names.py <names.csv>` tests the list. If two old names become one, the build stops and lists them. A building with an older copy of `kit.py` needs three lines:

```python
sys.path.append(str(HERE.parents[4] / 'tools/bimcraft')); from names import Names      # at the top
('XX_ElementCode', 'text')                                                             # one more entry in PARAMS
text = '\n'.join(Names(HERE.parent / 'names.csv').apply(s.lines, 'XX')) + '\n'         # in make(); XX: letters of the building
```

**Ids stay:** `work/build/type_ids.csv` holds the id of every family and type. The export writes it. It finds a type again by its elements, name and body, and writes a new name beside the old id. Never edit or delete the list by hand. Without a list the first run makes one from the last release. An old id that says too much must not stay: name it in `retiredIds` of `web_config.json` (a pattern) after renaming the family. It gets a new id; old and new stand only in `work/build/private_ids.csv`.

`work/build/element_ids.csv` does the same for elements: native id, published id, last release. The rule for new ids depends on the room (parts of closed rooms get a neutral id); the list keeps an id when a room opens or closes. Never give an element another native id: a changed native id is a new element. `retiredIds` applies here too.

## Release files

```sh
py tools/bimcraft/web_bimcraft/web_bimcraft.py my-house    # after every join and export of the model
py tools/bimcraft/web_bimcraft/preview.py my-house
```

Nothing is written to `public/`. Single steps and options: top of `web_bimcraft.py`. Inside the folder of a building its name can be left out.

A building keeps these files in `work/build/web_bimcraft/`:

| File | Content |
|---|---|
| `web_config.json` | Names, storeys, position, sources, uses, licence, accepted deviations. What is left out has a default |
| `texts.py`, `web_public/` | Visible words; About text |
| `views.json`, `routes.json` | Saved views; test walks |
| `../type_ids.csv`, `../element_ids.csv` | Ids of families, types and elements, written by the export (see Names) |
| `building.py` | Only if needed: a function `native(model)` that corrects what the native model says in another way, for example other parameter names; `model.drawn` takes room outlines (number → as in `rooms.json`). No copy of shared code |

**Roof tiles:** draw them with `plain_tiles` of `bimcraft_ws/roof_tiles.py`: a picture about 8 m wide in which no tile comes twice. A picture of 1 to 3 m shows a pattern from far. `"picturesAtLeast": {"roof tile": 1280}` in `web_config.json` (pattern for the material name: pixels) keeps such a picture sharp when the export makes the others smaller.

**Materials:** `work/build/material_map.csv` gives every material of the building an id of the library [`tools/materials`](../materials/README.md). The export then takes gloss, metal, opacity and colour range from the library and writes `materialId` and the category into `bim.json`. Without a map only names that the library knows by themselves get an id; the run lists what is still to do.

**English names:** `storeys` in `web_config.json` has `name` from the list *Storey name* and `originalName` as written on the plan. The viewer takes its floor names from there. In `texts.py`, `room()` returns the English name and `ORIGINAL` holds the name on the plan by room number. A room that is not public never gets one.

**Rooms that are not open to visitors** are real rooms with floor and door, but blank and called "Not public". They stand in `work/build/rooms_en.csv`, one row per room: `room id;room name;contents;public source`. Contents: `blank`, `estimated`, or `as in the source` together with the number of a source that anyone can see (`--available public` in the source list). Without a row a closed room is blank. The same values can stand under `rooms` in `web_config.json`.

- In the package script its elements have `public=False` and the material *Neutral, light*; see `CLOSED` in the example.
- The build stops and lists the ids if furniture, lamps, equipment or a solid block stand in a blank room. Take them out of the native model.
- Closed rooms keep their real outline from the plan, unless the owner of the building objects. Write the number of the decision in `decisions.json` into `closedRoomsReleased`; without it the build prints a note.
- Doors to these rooms can be walked through (`"privateDoors": "open"`); `shut` makes them solid and needs a reason.

**Two GLB files.** `surroundings.glb` holds the neighbourhood: the parts with the native value `Building = Context`. They are no elements of `bim.json`, cannot be clicked, and only their ground is solid. The garden stays in `building.glb`, because the viewer looks for the elements of `bim.json`, for what a click hits and for solid walls and stairs in that file only. In Dollhouse the garden goes with the outer walls. A house without a neighbourhood gets one hidden 2 cm plate as `surroundings.glb`.

**Small buildings** (`outbuilding` in `web_config.json`): every drawn floor with a boundary becomes a blank room "Not public" with outline (without the walls), floor height and area; where no such floor is drawn, every space that walls and doors enclose. The number comes from the id of the floor. A door names the rooms on its two sides. Visitors can walk through it if a floor is drawn behind it.

**Invisible limits for Walk** (`limits.py`) are made from the model by themselves; the build prints their number. They have the role `collision`, one mesh for each storey, few triangles, and are not in `bim.json` or IFC as elements.

| Where | What |
|---|---|
| Railings, balustrades, fences | a smooth panel as thick as the railing, from its foot to 1.0 m or its real height, along the slope of a stair. Gaps under 0.5 m are closed, wider ones (gates, stair heads) stay open. A handrail on a wall gets none |
| Windows of the outer walls, 0.9 m or higher | a pane, except where an open door leaf stands |
| Edge of the ground | a limit all round, 0.25 m inside |
| Free and retaining walls of the neighbourhood | the wall itself, because the ground is open under it. Buildings of the neighbourhood are not solid |
| Basins, fountains, ponds | a closed body over the whole outline: a high rim stops the visitor, a low one can be crossed |

Set by hand in `web_config.json`: `"limits": [{"storey": "dg", "z": 10.31, "line": [[x, y], [x, y]], "height": 1.2}]` for open edges that are right in the model, such as an attic floor that ends under the slope of the roof; `"shutDoors": ["id"]` for doors with nothing modelled behind them; `"noPanel": ["pattern of the id"]` for the railing of a winding stair so narrow that the panel would close it: give it its own line in `limits`. Holes in the ground, lift doors without a floor behind them and edges where a railing is missing are mistakes of the model: `walk_check.py` finds them.

**Method and level of detail:** `<PREFIX>_Method` takes a word of the list *Method* ("Drawn dimensions") or of the kit (`measured-vector`). The export stops with a list at any other word, and at elements without id, work set, building, part or method. An empty level of detail is taken from the sheet *Elements*.

**Storey codes:** new models use `u1`, `00`, `01`, `gat-01`, with the helper levels `site` (ground) and `roof` (eaves). Older models keep `eg`, `og1`, `SITE`, `RF`; the scripts take both, because `nativeLevels` in `web_config.json` names them.

**Storeys without a floor of their own** (towers, domes, lofts; no `level` in `storeys` of `web_config.json`): the viewer lists their parts with the highest floor below. Their inner parts belong to the building, not to the site.

**Thickness:** a wall body that is not a native wall can carry the parameter `<PREFIX>_Thickness` in mm. Without it the export measures the body.

**Dollhouse:** the rules are in the [delivery guide](../../docs/delivery-guide.md#dollhouse). The script finds the outer walls by their place: a room on one side, open air on the other. Small buildings are left out. Where they stand close to the house, `"smallBuildingFloors": true` in `web_config.json` shows their floors; far from it, bare slabs would float beside a house that looks smaller. Parts fixed to an outer wall (pictures, mirrors, curtains, wall lamps, consoles) are hidden with it, and so is everything without a way to a floor. `model_notes.json` lists them. The check fails if something still hangs in the air. If that is right for one part, add it to `web_config.json`: `"hanging": {"pattern of the id": "reason"}`. Parts that should go with the outer walls although the script takes them for inner parts, such as the floors of a lantern on a dome, are listed in `"shell"` (a pattern on the element key or name). A sculpture gets the storey of its pedestal. Where the rules cannot know better, `"shell"` and `"inner"` in `web_config.json` name parts that go or stay; they win over every rule.

**Position:** from `reference_points.json` of the workspace or of `work/build/web_bimcraft/`, else from `GEOREF` and `REFERENCE_POINTS` in `house.py`. The export stops if it differs from `web_config.json`, or if a measured point is more than 0.30 m off. A point read from a map of 1:5000 or coarser (`mapScale`) may be off by the stated accuracy of the position, as in rule R35; the run then prints a note.

**Rooms nobody can enter:** `"unreachable": {"<number>": "reason"}` in `web_config.json`. The key is the number of the room in the native model; for a room of a small building it is its id, such as `bac-00-000`. The walk test reads the reason (R100), and it stays in `work/`. The export names keys without a room.

**Version before this one:** the export compares its ids with the newest older version, in `public/` or else in `work/archive/models/<id>-vNNN/` (`bim-*.json`; if there are several, a `catalog.json` in the archive names the right one). A building without any release needs nothing. If its first version stands in `public/` and is exported again, write `"firstVersion": "<id>-v001"` in `web_config.json`; the key counts for that version only.

**Room of a part:** found from its place. The native parameters `RoomA` and `RoomB` decide if the part stands at that room. Parts without a body are listed as a note.

**Gaps in a floor** of an upper storey, such as the space over a tall hall: list the native room numbers in `"voids"`. They keep id and outline, have no area and are no place to walk to.

**Words for visitors:** `"publishedWords": [["pattern", "text"]]` changes words in the published names of elements, families, types and materials. `roomNumberPrefix` takes the number of the property off the room numbers of the owner.

**Parts for the native model only:** `"leaveOut": "pattern"` compares with the parameters Part and RegistryId (as "part|id"). What matches is in no web file and not in the IFC.

All other settings are explained in the notes of `web_bimcraft/example/web_config.json`; the defaults are in `DEFAULTS` in `web_bimcraft.py`.

**Trial run in another place:** set `WEB_SOURCE` (folder with the `.bimc` and `export/`), `WEB_BUILD` and `WEB_STAGE`; `WEB_DATA` names another folder with `web_config.json` and `texts.py`. A trial leaves the id lists in `work/build` alone and keeps its own in `WEB_BUILD`.

### Versions

The version stands in `place.py`. The report of every GLB names it, with a fingerprint of the code (`exportedWith`), so an old release can be explained. Raise it with every change that can change a release. The first number changes when `web_config.json` must be adapted; the export stops if the `kit` value of a building does not fit.

| Version | Change |
|---|---|
| 1.4.15 | New key `leaveOut` |
| 1.4.14 | New keys `publishedWords` and `roomNumberPrefix`. The lists on the About page also hold the sources and decisions named in remarks, rooms and reference points. A building without a stated protection says `unknown`. A lowest ceiling height under 0.05 m is left out |
| 1.4.12, 1.4.13 | New key `picturesAtLeast`. `shell` also works for parts that the script takes for inner parts. About page: headings "List of sources" and "List of decisions" |
| 1.0.0 to 1.4.11 | Nothing was published with these versions |

Programs in other places: set `BIMCRAFT_CLI` (path of `bimcraft-cli.exe`) or `BLENDER` (path of `blender.exe`).
