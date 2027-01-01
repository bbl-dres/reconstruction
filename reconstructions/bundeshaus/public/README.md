# Bundeshaus – model files

[← Bundeshaus](../README.md)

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

`models/catalog.json` names the published version, `models/compression.json` records the file sizes. `building.json` and `about.html` configure the viewer. `profiles/` and `policy/` belong to older versions; the tests and the older Blender importer still use them.

Rooms that are not open to visitors are blank rooms called "Not public", in the web model and in the IFC file. Exception: rooms that a published plan and published photographs show, such as the third floor.

**Data credits** (they apply to every file here, also when it is passed on alone)

- Terrain, heights and neighbouring buildings: © swisstopo.
- Cadastral survey: © Canton of Bern.
- Streets contain data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/).
- Paintings and stained glass: photographs from Wikimedia Commons, several under CC BY-SA 4.0. Reuse needs the credits in [THIRD_PARTY.md](../../../THIRD_PARTY.md#artworks-in-the-bundeshaus).

Everything in this folder is published; evidence and source files are not part of it.
