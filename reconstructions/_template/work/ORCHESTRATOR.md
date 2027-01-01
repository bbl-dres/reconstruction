# Assignment: REPLACE-BUILDING-NAME

Template 2.1, 31 December 2026, for models built in BIMCraft. Only needed when several agents work together. Fill in every `REPLACE`, delete what does not apply, and give this file to the lead agent as its first message.

## 1. Task

Build a georeferenced 3D model of REPLACE-BUILDING-NAME (REPLACE-ADDRESS) in BIMCraft and prepare it for the shared web viewer and as an IFC reference file.

| | |
|---|---|
| **Parts** | REPLACE, for example main building, wings, garden, surroundings |
| **State to show** | REPLACE, one date or event |
| **Uses** | REPLACE, for example public 3D view, evidence record, IFC for the owner |
| **Special attention** | REPLACE |
| **Not part of the task** | Statements on structure, cost, fire safety; contact with third parties; artworks without rights; REPLACE |

Success: someone who knows the building recognises it, and every element says where its shape comes from.

## 2. Read first

1. [AGENTS.md](AGENTS.md), [LOG.md](LOG.md), [project.json](project.json)
2. [Start a new building](../../../docs/start-a-building.md): steps and commands
3. [Project guide](../../../docs/project-guide.md) and [modelling guide](../../../docs/modeling-guide.md): the rules
4. [information-requirements.xlsx](../../../docs/information-requirements.xlsx): attributes, classes, rooms, acceptance
5. Later: [evidence sources](../../../docs/lookup/evidence-sources.md) for research, [delivery guide](../../../docs/delivery-guide.md) for the release

These documents are binding. Only differences for this building are written here or in `AGENTS.md`.

## 3. What is known

Leads, not facts. Check each one and give it a source.

| Topic | Known | Source | Checked |
|---|---|---|---|
| Identity, official ids | REPLACE | | |
| Building history | REPLACE | | |
| Drawings | REPLACE | | |
| Photographs | REPLACE | | |
| Geodata | REPLACE | | |
| Protection status | REPLACE | | |

## 4. Detail and accuracy

Start from the levels in the sheet *Elements*. Write down only what differs.

| Element group | Level | Accuracy | Reason |
|---|---|---|---|
| REPLACE | | | |

Triangle budget: REPLACE (guide: 1.2 million for a villa, 1.7 million for a large museum).

## 5. Work packages

One script, one owner, one line per shared joint. Adapt the list and copy it into `build/bimcraft_ws/SPEC.md`.

| Package | Work set | Content | Joints it owns | Triangles |
|---|---|---|---|---|
| `envelope` | Envelope | Outer walls, windows, outer doors, cornices, ornament | Window reveals, outer doors | |
| `roof` | Roof | Roofs, dormers, chimneys, glass roofs | Eaves | |
| `inner` | Interior structure | Inner walls, floors, ceilings, stairs, inner doors, rooms | Inner doors, floor edges | |
| `int_…` | Finishes, furniture | Floors, linings, lamps, furniture, by group of rooms | Skirtings at openings | |
| `site` | Site | Terrain cut square, paths, garden walls and stairs | Building and ground | |
| `green` | Plants, surroundings | Trees, hedges, neighbours as plain bodies | none | |
| `points` | Reference points | Origin and building corners; from the kit, not exported | none | |

Order: envelope and roof, inner structure, finishes and furniture, site, plants.

## 6. Team

| Role | Task | Writes to |
|---|---|---|
| Lead (you) | Plan, joints, joining, decisions, records | everything shared |
| Research | Sources, download, register, rights | `references/` |
| Survey | Position, terrain, plan scale, levels, window axes | `references/research/derived/` |
| Builders, one per package | Model from the specification, compare with photographs | their package only |
| Reviewers, new for every round | Architecture and history, survey, building information, interiors, garden, relations | `reviews/<date-topic>/` |
| Web | Release files, tests, preview | `build/web_bimcraft/` |

Give each agent: the goal, its folder, its limits, the files to read, and what to hand back. Hand-back is a file: result, numbers, what still differs from reality, open points. After an interruption continue the same agent instead of starting a second one.

## 7. Steps

The steps, their commands and "done when" are in [Start a new building](../../../docs/start-a-building.md#steps-for-the-agent). For a team also:

- A second agent checks position, levels, axis table and type lists before the first package is built.
- Show the owner the first build in the viewer, before the inside is finished.
- Freeze the model during a review round.

## 8. Limits

- Nothing about alarm, guards, cameras, access or storage. Rooms that are not public stay neutral.
- Do not change `viewer/`, `tools/` or `docs/` for one building without telling the owner.
- Ask the owner only for decisions that belong to the owner: scope, rights, publication, contradictions the evidence cannot settle. Go on with other work meanwhile.

## 9. Final report

What is modelled and what is not; accuracy against survey, plans and laser scan; shares of measured, inferred and unknown; the ten largest uncertainties; open rights questions; what new evidence would help most.
