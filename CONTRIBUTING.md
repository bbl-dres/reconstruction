# Contributing

How people and agents work in this repository.

Everything committed here is published on GitHub Pages. Private material (plans, archive drawings, tour imagery, photographs of unclear rights, geodata, traces, native models) stays in each building's `work/` folder, which this repository ignores and which is tracked in its own private repository.

## Documentation

[docs/README.md](docs/README.md) says which document answers which question. Notes for existing Revit and Blender models are in [tools/revit](tools/revit/README.md) and [tools/model-checks](tools/model-checks/README.md).

Each building's `work/AGENTS.md` and `work/LOG.md` say where it stands; a new building starts with [Start a new building](docs/start-a-building.md).

## Rules for every change

- Run `git status` before committing; nothing from any `work/` folder may appear.
- Changes to `viewer/`, `tools/` or `docs/` affect every building: run the [tests](viewer/README.md#tests) and say which buildings you checked.
- A building's published model changes only through a new release of that building, imported into its `public/models/` with one version in the catalog.
- Agents: no commit, push or deployment unless the owner asks for it in the session.

To review a model in the viewer, follow the [review rounds](docs/project-guide.md#10-checks-and-review-rounds).
