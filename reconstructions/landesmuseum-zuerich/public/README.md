# Landesmuseum Zürich – model files

[← Landesmuseum Zürich](../README.md)

> [!WARNING]
> **Experiment – for viewing only.** Built from published drawings, photographs and open survey data. Partly assumed, not survey-grade and not an official publication of the museum: do not use it for measurements, planning or any other purpose.

`models/catalog.json` lists the published version. Each version folder holds the building and its surroundings (GLB, Meshopt and gzip), the BIM data, the views and tour, the position on the map and, where supplied, an IFC4 reference model. `building.json`, `about.html` and `profiles/` configure the viewer and the export.

Rooms that are not open to visitors, or whose use could not be confirmed, are plain bodies in the viewer files, without name or data; the IFC model leaves them out.

**Data credits** (they apply to every file here, also when it is passed on alone)

- Terrain, heights and aerial images used for the model: © swisstopo.
- Outlines of the buildings and ground surfaces: cadastral survey, © Canton of Zurich.
- 3D city model, roof model and tree register: City of Zurich, open data (CC0).
- The music pavilion, a park fence and three monuments contain data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/).
- Sizes of the entrance, its ramp, some doors and lifts: Accessibility data from [Ginto](https://www.ginto.guide) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Everything in `public/` is published; evidence and source files stay in the private workspace.
