# Villa Maraini – model files

[← Villa Maraini](../README.md)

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

**Data credits** (they apply to every file here, also when it is passed on alone)

- Terrain: adapted from Regione Lazio, CTRN 2002, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Roads and building outlines contain data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/).
- Heights of the neighbouring buildings: [GlobalBuildingAtlas](https://doi.org/10.5194/essd-17-6647-2025), Zhu et al. (2025), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): no commercial reuse.

Everything in this folder is published; evidence and source files are not part of it.
