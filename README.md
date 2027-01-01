# Reconstructions

<p align="center">
  <a href="https://bbl-dres.github.io/reconstruction/">
    <img src="gallery/assets/hero.jpg" width="100%" alt="Abstract architectural painting of the Bundeshaus emerging from architectural fragments, stone layers and copper-green washes">
  </a>
</p>

[![Gallery](https://img.shields.io/badge/gallery-open-2ea44f)](https://bbl-dres.github.io/reconstruction/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> [!WARNING]
> **This is an experiment.** The models are made by an AI from drawings, photographs and open data. They are not survey-grade and should not be relied on for measurements, planning or any official purpose.

Experimental 3D reconstructions of Swiss federal buildings.

The [gallery](https://bbl-dres.github.io/reconstruction/) shows each reconstruction as a card or on a map. All buildings share one viewer, and each lives in its own folder under `reconstructions/`.

## Preview

Live app: https://bbl-dres.github.io/reconstruction/

<p align="center">
  <a href="https://bbl-dres.github.io/reconstruction/reconstructions/bundeshaus/"><img src="gallery/assets/bundeshaus.jpg" width="32%" alt="The Bundeshaus in the 3D viewer, in colour among its grey surroundings"></a>
  <a href="https://bbl-dres.github.io/reconstruction/reconstructions/von-wattenwyl-haus/"><img src="gallery/assets/von-wattenwyl-haus.jpg" width="32%" alt="A hallway of the Beatrice von Wattenwyl-Haus in the splat viewer"></a>
  <a href="https://bbl-dres.github.io/reconstruction/reconstructions/landgut-lohn/"><img src="gallery/assets/landgut-lohn.jpg" width="32%" alt="Landgut Lohn in the 3D viewer, among the trees and terrain of its surroundings"></a>
</p>

## Repository layout

| Path | Content |
|---|---|
| `index.html`, `gallery/` | Gallery page and map |
| `viewer/` | Shared Three.js building viewer |
| `reconstructions/<id>/` | One folder per building; `tools/bimcraft/new_building.py` makes a new one |
| `tools/` | BIMCraft starter kit and export, model pipeline, material library, checks and local server |
| `docs/` | Guides for modelling, projects, delivery and the viewer, information requirements and evidence sources: [start here](docs/README.md) |
| `tests/` | Viewer, pipeline and configuration tests |

Each reconstruction has a committed **`public/`** folder (published) and a gitignored **`work/`** folder. To add a building, read [Start a new building](docs/start-a-building.md) and [Contributing](CONTRIBUTING.md).

## Run locally

```sh
python tools/serve.py    # on Windows: py tools/serve.py
```

Then open [localhost:8000](http://localhost:8000/).

## License

Project code: [MIT](LICENSE). Bundled dependencies and third-party material retain their respective licenses and terms; [THIRD_PARTY.md](THIRD_PARTY.md) lists the software and data sources. Map data © OpenStreetMap contributors, basemap © CARTO.