# Model checks

Checks against the information requirements for every model, and checks for older Blender models. What a model must deliver is in the [delivery guide](../../docs/delivery-guide.md). The release command of a BIMCraft model already runs the requirement checks; the walk test is run by hand ([step 6](../../docs/start-a-building.md#6-make-the-release-files-and-look-at-them)).

## Checks against the information requirements

These run in normal Python, for every modelling program, and read [information-requirements.xlsx](../../docs/information-requirements.xlsx).

| Check | Finds |
|---|---|
| `requirements_check.py bim.json` | the rules marked "script" in the sheet *Rules*: missing values, wrong words and formats, broken references, rooms, storeys, evidence. Findings with a written reason (A157, `project.acceptedDeviations`) are listed as accepted, never as passed. With `--sources manifest.json` it looks up the public sources of rooms. The word list for security says how often a word stands, not where; `--words` shows the texts on the screen |
| `ifc_mapping_check.py model.ifc` | how many of the must attributes an IFC file carries in the right place |
| `materials_check.py model.glb bim.json` | materials outside the [material library](../materials/README.md): opaque glass, metal without metalness, too light or too dark, coarse pictures |
| `walk_check.py` | missing floors and rooms that visitors cannot reach, see [walk test](#walk-test) |
| `georeference_check.py` | position, height, rotation and reference points that differ between the files |

### Walk test

```bash
python tools/model-checks/walk_check.py <building folder> --json out.json
python tools/model-checks/requirements_check.py bim.json --walk <building folder>
```

`walk_check.py` walks through the model like a visitor of the viewer. The folder holds `building.json` and `models/`: a published `public` folder or a stage of the export. What is solid, how wide and high the visitor is and how high a step may be comes from the code of the viewer (`walk_world.mjs`).

| Part | Finds |
|---|---|
| `floors` (R99) | rooms, doorways and ground without a solid floor, places where a visitor falls, open edges outside |
| `reach` (R100) | rooms the visitor cannot walk to from the entrance, and what stops them: solid door, furniture, invisible limit, narrow passage, step, no opening |
| `gaps` | areas above 1.5 m² between the rooms and walls that are no room |

- Room outlines come from `bim.json`. For models without them give the `zones.json` of the export with `--rooms`. Without both, the floors that name a room are used, and rooms without such a floor are not tested.
- `--start` gives the entrance: a name from `walkStarts` or `x,y,z`.
- The result names no closed rooms. `--private` names them; keep that file in `work/`.
- With `--walk`, a room that is closed on purpose can have a written reason (A157) for R100. R99 cannot be accepted: every hole gets a floor.
- Look at a finding in the viewer before you change the model.

Test: `py tests/walk_check_test.py`

## Blender build loop (legacy)

For existing Blender models only. New models are made in BIMCraft. Needs Blender 5.2.

```text
change specification or script  →  rebuild in background Blender  →  checks  →  look at every floor in Dollhouse  →  release
```

```bash
blender --background <model.blend> --python tools/model-checks/<check>.py -- --out <report.json> [options]
```

| Check | Finds | Options |
|---|---|---|
| `hygiene.py` | missing viewer and BIM properties, double `viewer_id`, scale other than 1, missing materials, degenerate faces, loose points, closed bodies turned inside out | `--collections` prefixes of the exported collections, `--require` more properties |
| `coplanar.py` | faces of different objects in one plane (flicker) | `--skip-collections` |
| `furniture_check.py` | furniture in walls or outside its room, chairs that do not face their table | `--facing-free-prop` property that exempts a chair |
| `dollhouse_audit.py` | pieces that float in Dollhouse, per floor | `--levels`, `--skip-collections` |

`coplanar.py` and `furniture_check.py` need shapely in Blender's Python. `dollhouse_audit.py` follows `viewer/js/policy-default.js`: change both together. Shared options are in `checkargs.py`. Import and compression: [delivery guide](../../docs/delivery-guide.md#11-tools-and-older-blender-models).

- Remove the old object and mesh before you create a new one; otherwise names end in `.001`.
- Review pictures in background mode: use Cycles with few samples, Workbench gives white or black pictures.
- Work in small steps that can be repeated, and save after each.
