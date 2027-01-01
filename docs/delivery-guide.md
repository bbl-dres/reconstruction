# Delivery guide

[← All documents](README.md)

What a finished model must deliver so that the viewer can show it, its data can be read and its IFC can be used elsewhere. It applies to every modelling program.

**Most people need only [Files](#1-files) and the [Release checklist](#10-release-checklist).** Sections 2 to 9 are the reference for the export scripts.

- **How to model:** [modelling guide](modeling-guide.md)
- **Attributes, values, classes and IFC places:** [information-requirements.xlsx](information-requirements.xlsx)
- **How the viewer works:** [viewer guide](../viewer/README.md)

## Contents

1. [Files](#1-files)
2. [building.json and catalog.json](#2-buildingjson-and-catalogjson)
3. [Object properties](#3-object-properties)
4. [Storeys, Dollhouse and walking](#4-storeys-dollhouse-and-walking)
5. [Geometry, materials and size](#5-geometry-materials-and-size)
6. [viewer.json](#6-viewerjson)
7. [Position on the earth](#7-position-on-the-earth)
8. [bim.json](#8-bimjson)
9. [IFC](#9-ifc)
10. [Release checklist](#10-release-checklist)
11. [Tools and older Blender models](#11-tools-and-older-blender-models)

## 1. Files

```text
reconstructions/<id>/public/
  building.json                     name, place, links, viewer settings
  about.html                        text of the help panel, with sources and terms
  models/catalog.json               the one published version and its files
  models/compression.json           sizes and settings of the compression
  models/<id>-vNNN/
    building-….glb.gz               the building
    surroundings-….glb.gz           the surroundings
    bim-….json                      products, types, storeys, attributes
    viewer.json                     saved views, places, notes
    model_georeference.json         position and rotation
    reference-….ifczip              IFC for download
    *.report.json                   checksums, sizes and test results
```

| File | Needed | Checked by |
|---|---|---|
| `building.json` | yes | [building.schema.json](building.schema.json) |
| GLB of building and surroundings | yes | Khronos glTF Validator, viewer tests |
| `viewer.json` | yes | [viewer-metadata.schema.json](viewer-metadata.schema.json) |
| `bim.json` | yes for new models | [bim-registry.schema.json](bim-registry.schema.json), `requirements_check.py` |
| IFC | yes for new models | IFC schema validation, `ifc_mapping_check.py` |
| `model_georeference.json` | yes | Reference points, see [modelling guide](modeling-guide.md#8-position-on-the-map) |

Every file stays below **100 MiB**. A published version is never changed; a correction is a new `vNNN`. Files carry part of their checksum in the name, so browsers never mix versions.

## 2. building.json and catalog.json

`building.json` describes the building. Required: `schemaVersion`, `id`, `name`, `place`. Useful options:

| Option | Meaning |
|---|---|
| `about`, `links`, `downloads` | Text and links of the help panel |
| `planLevel` | Storey that Floor plan opens on |
| `studioSun` | Day and time whose real sun lights the first view. Choose a time that lights the main front, with the sun at about 35 to 45° |
| `walkStarts` | Standing points in rooms, used by the tests |
| `pipeline` | Title, time zone and IFC name; storeys and profiles for the older Blender importer |

`catalog.json` lists the one published version: `id`, `label`, a whole number `version`, the paths `building`, `surroundings` and `metadata`, and `levels` containing `all`. Optional: `bim`, `ifc`, `levelDefinitions`, `location`. Paths start with `./` and end in `.glb`, `.glb.gz` or `.json` (the IFC entry points to the `.ifczip`); web addresses are refused.

`levelDefinitions` holds for each storey `label`, `elevation`, `min` and `max` in metres. They drive the storey list, the plan cut and the framing. They are for display only; the storey of an element is set in its data.

## 3. Object properties

Every visible object in the GLB carries these values (glTF node extras).

| Property | Content |
|---|---|
| `viewer_id` | Unique and stable id; kept over releases, never reused |
| `viewer_category` | What it is: a category from the sheet *Codes* in the [Excel](information-requirements.xlsx) |
| `viewer_family_id`, `viewer_family_name` | Family |
| `viewer_type_id`, `viewer_type_name` | Type |
| `viewer_building_id` | Building it belongs to |
| `viewer_floor_ids`, `viewer_room_ids` | All storeys it touches; rooms where known (lists) |
| `viewer_model_scope` | `building`, `site` or `surroundings`. Only `surroundings` (neighbours and the ground beyond the property) goes into the surroundings file. House and garden stay together in the building file: the viewer finds data, clicks and solid walls only there |
| `viewer_environment` | `interior`, `exterior`, `boundary` or `unknown` |
| `viewer_role` | How it is treated: `exterior-wall`, `interior-wall`, `floor`, `ceiling`, `roof`, `door`, `window`, `stair`, `furniture`, `decoration`, `terrain`, `context` or `collision` |
| `viewer_cutaway_role` | `enclosure`, `overhead` or `interior` ([Dollhouse](#dollhouse)) |
| `viewer_covered` | `true` for a ceiling with a floor above it ([Dollhouse](#dollhouse)); otherwise left out |
| `viewer_dollhouse_hidden` | Hides a single object in Dollhouse; normally `false`, use the role above instead |
| `viewer_element_id`, `viewer_parent_id` | Product the part belongs to |
| `viewer_host_id`, `viewer_wall_id` | Wall or element it sits in, where known |
| `viewer_classification_basis`, `_source`, `_confidence` | `authored` or `inferred`, from what, and how sure |

- **Category is meaning, role is display.** A statue has the role `decoration` whatever it looks like.
- **Product, not part.** A chair is one product, even if frame and cushion are separate meshes. No part belongs to two products.
- **Share repeated shapes.** Equal pieces use the same mesh, material and picture. Check it in the exported file, not only in the model.
- The viewer combines meshes itself for speed. Do not merge rooms, storeys or different products, and do not use `EXT_mesh_gpu_instancing`.

## 4. Storeys, Dollhouse and walking

**Coordinates.** Metres. The model is z up, the GLB y up: `(x, y, z) → (x, z, −y)`. No national coordinates in the geometry. Do not apply north twice. Model, GLB and IFC agree within 0.001 m on at least three points.

**Storeys** come from the catalog and from `viewer_floor_ids`. Stairs, shafts, landings and tall façade pieces list every storey they touch; walls are split per storey. Without storey ids the viewer falls back to heights, which goes wrong for annexes with other floor levels.

### Dollhouse

Dollhouse takes away only what stands between the viewer and the rooms. Four rules:

1. **The outer shell goes:** outer walls, their windows and doors, and all cladding, lining, mouldings, curtains and pictures on them, outside and inside.
2. **What blocks the view goes:** furniture higher than 1.6 m that stands along an outer wall, for example a cupboard, of which one would see only the back.
3. **The lid goes:** the roof, and the ceiling, vault and hanging lamps over the level that one looks into. With all levels shown, that is the uppermost ceiling only; a ceiling with a floor above it stays.
4. **Everything else stays:** inner walls at any height, with their doors, windows, panelling and ornaments; floors, stairs, columns, sculptures and furniture. A sculpture shows with the storey of its pedestal, also when it reaches into the next one.

| `viewer_cutaway_role` | Use it for | In Dollhouse | In the other views when one storey is chosen |
|---|---|---|---|
| `enclosure` | Rules 1 and 2 | hidden | shown |
| `overhead` | Rule 3: roofs, ceilings, vaults, glass covers | hidden; with `viewer_covered: true` shown while all levels are shown | hidden |
| `interior` | Rule 4 | shown | shown |

What is an outer wall follows from its place, not from its name: it has a room on one side and the open air on the other. A wall with rooms on both sides is an inner wall, also when its family is called an exterior wall. The export script measures this (`envelope.py`).

Terrain, garden and surroundings also get `enclosure`, so that Dollhouse shows only the building.

Correct a wrong value in the model or in `web_config.json`, never with a special rule in the viewer. Check every storey and all storeys together.

### Walking

The viewer builds the walking surface from floors, walls, doors, stairs and terrain. Terrain in the surroundings file needs the role `terrain`; neighbouring buildings are not solid. Furniture is solid too. **A door that visitors may pass has the role `decoration`; role `door` is solid.** Upper faces of floors point up. The viewer lets visitors pass through railings and windows, because thin bars would catch them. Meshes with the role `collision` are solid and never drawn. The export writes them along railings, balustrades and fences, in the windows of the outer walls, over basins and round the edge of the ground, one mesh for each storey. They are no elements of `bim.json` or IFC. An open edge without a railing stays open: correct the model, or add a line under `limits` in `web_config.json` if the edge is real. Test each stair up and down and each doorway in both directions. Size of the visitor and highest step: [modelling guide](modeling-guide.md#15-what-the-web-viewer-needs).

### Floor plan

Cut 1 m above the floor of the storey. Walls, columns, doors and windows are cut. Furniture, stairs, railings, plants and lamps are drawn whole if they start below the cut; what starts above it disappears.

## 5. Geometry, materials and size

- Closed bodies, faces pointing outwards, no double faces, scale 1, no mirrored placements.
- glTF materials with embedded pictures. No light or shadow painted into textures. Colour pictures in sRGB.
- Glass: base colour, opacity and roughness from the material library. Do not rely on refraction.
- No lamps, cameras or helper objects in the export.
- Record where every texture comes from and its terms.

| Item | Target |
|---|---|
| Triangles, file size, unpacked pictures | [Targets in the modelling guide](modeling-guide.md#5-information-and-detail) |
| Picture of a small repeated object | 512 to 1024 px |
| Picture of a roof of tiles | about 8 m wide, at least 1280 px |
| Large surface or important mural | up to 2048 px, 4096 px only for named pieces |
| Unpacked pictures | never above 256 MiB, counted as width × height × 4 × 4/3 |

### Base colours

Use realistic brightness, so that the standard light looks like a sunny day. Values near 0.9 turn plain white.

The [material library](../tools/materials/README.md) gives the usual value and the range for each material. A colour outside the range needs a reason in the building's material map. Test: `materials_check.py`.

## 6. viewer.json

Saved views, places and notes for one version. `modelId` must be the id in the catalog.

```json
{
  "schemaVersion": 1,
  "modelId": "example-house-v003",
  "coordinates": "gltf-y-up-meters",
  "views": [
    {
      "id": "site-overview",
      "title": "The neighbourhood",
      "description": "The house and its garden.",
      "camera": { "mode": "orbit", "frame": "site" }
    }
  ],
  "pointsOfInterest": [],
  "objects": []
}
```

| Camera field | Rule |
|---|---|
| `mode` | `orbit`, `dollhouse` or `plan` |
| `level` | `all` or a storey id; `plan` needs one storey |
| `position`, `target` | Camera and look point in glTF metres; use both, or `frame` instead |
| `frame` | `building`, `level` or `site` |
| `height` | Visible height in metres, only for `plan` with its own camera |

- One view may have `"start": true`: the viewer opens on it. It is an orbit view with `position` and `target` that shows the main front freely, from the same side as the gallery picture, never Dollhouse.
- `objects` adds notes to one `viewer_id`. Each note has `label`, `value`, `basis` (`authored`, `measured`, `inferred`) and `source`; `inferred` also needs `confidence`.
- Ids: letters, digits, `_` and `-`. Titles up to 120 characters, texts up to 1500, plain text only.
- After the schema check, open every view and place in the viewer.

## 7. Position on the earth

`model_georeference.json` holds the origin as longitude, latitude and height, the rotation, the coordinate systems and the control points. The catalog gets a `location` block for the daylight:

```json
{ "latitude": 46.9465, "longitude": 7.4442, "timeZone": "Europe/Zurich", "enuToModelDegrees": -7, "source": "model_georeference.json" }
```

- `enuToModelDegrees` turns east and north into the model axes, counter-clockwise. It is not the direction of a front. Do not type it by hand: it is minus the rotation of the model plus the difference between map north and true north (in Switzerland about −1.1° to +2.2°).
- Set the time zone of the site.
- Test: the morning sun comes from the east, the evening sun from the west. Without `location` only *Sun & sky* is missing.

## 8. bim.json

Groups the parts of the GLB into whole products with their type, storey, attributes and evidence. The viewer uses it for the model tree, the selection and the properties, and the IFC is made from it.

| Block | Content |
|---|---|
| `project`, `buildings`, `rooms` | Project, buildings, rooms with number and area. Needed for every new release |
| `storeys` | Storeys with height and level number |
| `families`, `types` | Families and types with revision, IFC class and what was simplified |
| `elements` | Products: id, type, storey, position, attributes, evidence, parts in the GLB |
| `openings` | Which opening belongs to which wall and door or window |
| `unresolvedComponents`, `coverage`, `caveats` | Parts without a product, how complete the file is, known limits. Listed openly, never dropped |

- **Attributes** are those of the [Excel](information-requirements.xlsx). What is unknown is listed as unknown, not left out silently.
- **Private rooms** and what is in them have neutral names.
- **Ids stay.** A moved or refined product keeps its id. A type keeps its id when all its copies change; one that differs becomes a new type. Deleted ids are never used again.
- **Positions** are pure moves and turns. Scaling and mirroring are built into the shape. Position times part must give the GLB geometry within 0.001 m.
- If the file is missing or wrong, the viewer still opens and shows single parts.

```sh
python -m pip install -r tools/model-pipeline/requirements-bim.txt
python tools/model-checks/requirements_check.py PATH/TO/bim.json
```

## 9. IFC

An **IFC4 ADD2 TC1** reference file with fixed shapes and full attributes. It is made for viewing, checking and coordination, not for further design. It has not yet been tested in a receiving platform; before a real handover, ask the recipient for program, size limit, coordinate system and needed attributes.

- **Class, property set, property, format and unit** of every attribute are in the sheet *Attributes*; class per element is in *Codes*. The exporter reads both from the Excel when `bim.json` has a `project` block. Older files without it are exported as before. Names are English; the original names are in `OriginalName`.
- **Structure:** project → site → building → storey → room. One main storey per element.
- **GlobalIds** are calculated from the element ids, so they stay the same in every export.
- **Openings** link wall and door or window. The opening has no cutting body when the wall already has its hole.
- **Map position** is written only when origin, coordinate system, height system and rotation are known and tested on control points.
- Colours and transparency are included; textures are only in the GLB.
- Never invent structure, fire, heat or cost values.

```sh
python tools/model-pipeline/export_ifc.py PATH/TO/building.glb PATH/TO/bim.json OUT.ifc --scope registered --name "Example House"
python tools/model-checks/ifc_mapping_check.py OUT.ifc
```

`building.glb` is the uncompressed export. The command writes `.ifc`, `.ifczip`, a report and a validation record. A valid file is not yet a useful one: open it once in an IFC viewer.

## 10. Release checklist

- [ ] Model frozen; checksum, program and exporter versions noted
- [ ] All element ids compared with the last version: kept, new, removed, replaced
- [ ] GLB valid; scale, position, textures and shared shapes checked in the exported file
- [ ] `bim.json` valid; `requirements_check.py` read; the reason for a warning that stays is in A157, Accepted deviations
- [ ] IFC valid; `ifc_mapping_check.py` read; opened once in an IFC viewer
- [ ] `viewer.json` valid; every view and place opened
- [ ] Exterior, Dollhouse on every storey, Floor plan and Walk looked at; every stair walked, on a computer and a phone
- [ ] Surroundings grey when the page opens, neighbours without windows
- [ ] Sun from the east in the morning
- [ ] Sizes compared with the last version and with the targets
- [ ] Nothing private or security-related in names, attributes and texts
- [ ] [Tests](../viewer/README.md#tests) pass
- [ ] Model passport written: what is modelled, what is left out, how accurate it is, what is uncertain. Its short form is the About page
- [ ] About page and [THIRD_PARTY.md](../THIRD_PARTY.md) name the sources and their terms
- [ ] Gallery entry and picture updated in `gallery/data/reconstructions.json` and `gallery/assets/`. Picture: 960 × 600 pixels, JPEG, from the released version, surroundings grey, without panels and buttons, the whole building large in the picture; `public/models/` holds one version
- [ ] `git status` shows nothing from `work/`; the owner has approved

Then record and publish: [project guide](project-guide.md#11-release).

## 11. Tools and older Blender models

| Tool | Purpose |
|---|---|
| `tools/bimcraft/web_bimcraft/web_bimcraft.py <building>` | Makes all release files from a BIMCraft model ([steps](project-guide.md#building-with-bimcraft)). The building keeps only its settings, in `work/build/web_bimcraft/` |
| [tools/revit/export](../tools/revit/README.md#export-chain) | The same from a Revit model |
| `tools/model-pipeline/optimize_models.py` | Compression without loss (Meshopt and gzip). `--asset FILE` for one file, `--prune` removes unused ones |
| `tools/model-pipeline/export_ifc.py`, `ifc_mapping.py`, `ifc_validate.py` | IFC |
| `tools/model-pipeline/import_versions.py`, `export_model.py` | Blender only |

**Blender models.** The importer takes a release folder with one `.blend`, `viewer.json`, the export profiles and `model_georeference.json`, converts, compresses and publishes it. The `.blend` is read, never saved, and its embedded scripts stay off.

```sh
python tools/model-pipeline/import_versions.py PATH/TO/releases --building <id> --only v008
```

Afterwards move the previous version from `public/models/` to `work/archive/models/` (`--keep-latest` does this for folder and catalog entry).
