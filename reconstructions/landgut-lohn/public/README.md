# Landgut Lohn – model files

[← Landgut Lohn](../README.md)

> [!WARNING]
> **Experiment – for viewing only.** Built from drawings, photographs and open data; the sources are listed in the viewer. Not survey-grade and not accurate: do not use it for measurements, planning or any other purpose.

The current version is the one folder in `models/`:

| File | Content |
|---|---|
| `building-*.glb.gz`, `surroundings-*.glb.gz` | Building and surroundings as glTF, compressed with Meshopt and gzip |
| `bim-*.json` | BIM data: elements, types, storeys, rooms, buildings and the project with its map reference |
| `reference-*.ifczip` | IFC4 reference model, zipped (rename to `.zip` if your tool needs it) |
| `viewer.json` | Saved views and places |
| `model_georeference.json` | Position on the map: origin, height, rotation and reference points |
| `*.report.json` | Export records: checksums, sizes, versions |

`models/catalog.json` names the published version, `models/compression.json` records the file sizes. `building.json` and `about.html` configure the viewer. `profiles/` holds settings of the older Blender importer.

Rooms that are not open to visitors are blank rooms called "Not public", in the web model and in the IFC file.

**Data credits** (they apply to every file here, also when it is passed on alone): terrain and neighbouring buildings: swissALTI3D, swissSURFACE3D and swissBUILDINGS3D, © swisstopo (open government data); building outlines: official cadastral survey; garden and trees: also the green inventory of the BBL. Details: [THIRD_PARTY.md](../../../THIRD_PARTY.md).

Everything in this folder is published; evidence and source files are not part of it.
