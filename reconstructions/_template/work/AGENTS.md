# REPLACE-BUILDING-NAME: agent entry point

Read this file, then [LOG.md](LOG.md) and [project.json](project.json), then [Start a new building](../../../docs/start-a-building.md): it gives the steps and commands. Work along [CHECKLIST.md](CHECKLIST.md). A team also uses [ORCHESTRATOR.md](ORCHESTRATOR.md). This file holds what is specific to this building; the general rules are in [docs/](../../../docs/README.md) and are not repeated here.

## Identity

| Field | Value |
|---|---|
| Building, address | unknown |
| Scope and intended state | unknown; name the evidence that defines the state |
| Program | BIMCraft, built by scripts |
| Coordinate system, heights | unknown (Swiss sites: LV95 / LN02). Origin P0 and reference points: `build/bimcraft_ws/house.py`; rule in the [modelling guide](../../../docs/modeling-guide.md#8-position-on-the-map) |
| Units | metres in records and scripts; BIMCraft commands in millimetres (converted in `kit.py` only) |
| North | unknown; from the cadastral footprint, never from a plan arrow |
| Storey codes | unknown (e.g. `u1`, `00`, `01`; `roof` and `site` are no storeys) |
| Namespace | `REPLACE-BUILDING-ID` (element ids `REPLACE-BUILDING-ID-<part>-<storey>-<kind>-<nnn>`), prefix `XX_` for families, materials and attributes, decisions `XX-DNNN`, sources `XX-SNNN` |
| Working model | none (`build/model/`) |
| Published release | none |

## Where things are

| Path | Content |
|---|---|
| `LOG.md` | Current state and open questions on top, dated history below |
| `CHECKLIST.md` | What to decide, do and look at, in order |
| `project.json` | Machine-readable identity, frames, paths, published release |
| `ORCHESTRATOR.md` | The assignment: task, detail, packages, team, steps |
| `references/` | Evidence library: originals by content and location (`photos/<area>/`, `floor-plans/<set>/`, `sections/`, `elevations/`, `site/`, `documents/`), `derived/` previews, `incoming/` intake; `manifest.json` is the only index |
| `references/research/` | Interpretation: `register.md` (sources, coverage, wishlist), `decisions.json`, `requests.md`, `derived/` control data the build reads |
| `build/` | The living workspace: `bimcraft_ws/` (`SPEC.md`, one script per package, `kit.py`, `join.py`, `notes/`, `out/`), `web_bimcraft/` (web and IFC release), `rooms_en.csv` (what is shown of each closed room), `web_stage/` (generated copy of what `public/` would hold), `model/` (the native file), `tmp/` |
| `reviews/` | One folder per review round: brief, findings, plan, reports, pictures |
| `releases/` | `RELEASES.md` and the current release package only; older packages in `archive/releases/` |
| `archive/` | Retired material, moved not deleted, touched by people only |

## Rules

The rules are in the [project guide](../../../docs/project-guide.md) (evidence, records, names, reviews, release) and the [modelling guide](../../../docs/modeling-guide.md). For this workspace also:

- Use this building's namespace and prefix. Never copy ids, coordinates, geometry or rights of another building.
- Nobody writes to `../public/`, commits, pushes, deploys or messages anyone unless the owner asks.
- Keep `LOG.md` and `project.json` current after every step: a fresh agent continues from the files, not from a conversation.

## Building-specific rules

None yet.
