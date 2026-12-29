# Villa Maraini – model files

[← Villa Maraini](../README.md)

> [!WARNING]
> **Experiment – for viewing only.** Built from publicly available data. Not survey-grade and not accurate: do not use it for measurements, planning or any other purpose.

The current version is the one folder in `models/`:

| File | Content |
|---|---|
| `building-*.glb`, `surroundings-*.glb` | Building and surroundings as glTF, Meshopt-compressed (`.gz`: the same, gzipped) |
| `bim-*.json` | Product registry: products, types and storeys |
| `viewer.json` | Saved views and object notes |
| `model_georeference.json` | Geographic reference |
| `reference-*.ifczip` | IFC4 reference model |
| `*.report.json` | Export records |

`building.json`, `about.html` and `profiles/` configure the viewer and the export. Surroundings data: Regione Lazio and Roma Capitale (CC BY 4.0), OpenStreetMap (ODbL) and GlobalBuildingAtlas (CC BY-NC 4.0: no commercial reuse), see [THIRD_PARTY.md](../../../THIRD_PARTY.md).

Everything in `public/` is published; evidence and source files are not part of it.
