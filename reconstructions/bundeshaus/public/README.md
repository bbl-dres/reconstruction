# Bundeshaus – model files

[← Bundeshaus](../README.md)

> [!WARNING]
> **Experiment – for viewing only.** Built from publicly available data. Not survey-grade and not accurate: do not use it for measurements, planning or any other purpose.

The current version is the one folder in `models/`:

| File | Content |
|---|---|
| `reference-*.ifczip` | IFC4 reference model, zipped (rename to `.zip` if your tool needs it) |
| `building-*.glb.gz`, `surroundings-*.glb.gz` | Building and surroundings as glTF, Meshopt-compressed and gzipped |
| `bim-*.json` | Product registry: products, types and storeys |
| `viewer.json` | Saved views and places |
| `model_georeference.json` | Geographic reference |
| `*.report.json` | Export records |

`building.json` and `about.html` configure the viewer; `models/compression.json` records delivery sizes. `profiles/` and `policy/` belong to the versions up to v027 and are kept for the tests that read them. Surroundings data: © swisstopo. Photographs behind the paintings and stained glass: several are CC BY-SA 4.0, so reuse of these pictures needs the credits in [THIRD_PARTY.md](../../../THIRD_PARTY.md#artworks-in-the-bundeshaus).

Everything in `public/` is published; evidence and source files stay in `../work/`.
