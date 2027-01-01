# Documents

We rebuild existing, mostly historic buildings as 3D models from plans, photographs and open data. AI agents write the models; people decide, check and approve.

**New here? Read [Start a new building](start-a-building.md).**

## Read

| I want to … | Document |
|---|---|
| **start a new building** | [start-a-building.md](start-a-building.md): who does what, seven steps with commands |
| **build or review a model** | [modeling-guide.md](modeling-guide.md): goals, rules, element by element, mistakes to avoid |
| **read it on paper** | [modeling-guide.pdf](modeling-guide.pdf): the same guide as A4 pages. After a change of the guide: `python tools/docs/guide_pdf.py` (`--check` tells whether the PDF is up to date) |

## Look up when needed

| I want to know … | Document |
|---|---|
| **how a project runs**: evidence, records, folders, names, reviews | [project-guide.md](project-guide.md) |
| **which information a model must carry**, and when it is accepted | [information-requirements.xlsx](information-requirements.xlsx) |
| **how stone, glass, wood and metal should look** | [tools/materials/README.md](../tools/materials/README.md) |
| **which files a release needs** | [delivery-guide.md](delivery-guide.md). Most people need only its checklist |
| **where to find plans, photographs and geodata** | [lookup/evidence-sources.md](lookup/evidence-sources.md) |
| **which building could be next** | [lookup/building-candidates.md](lookup/building-candidates.md) |
| **how the viewer works** | [viewer/README.md](../viewer/README.md) |

## Words

| Word | Meaning |
|---|---|
| **Agent** | An AI program that works on a task by itself. The *lead* gives out the work and joins the results |
| **BIMCraft** | The BIM program for all new models. Its files end in `.bimc` |
| **BIM, IFC** | A model whose parts know what they are; the open file format for exchanging it |
| **GLB** | The 3D file for the web viewer |
| **Package** | A part of the model with its own script, for example the roof |
| **Work set** | A group of parts that can be switched on and off |
| **Joint** | The line where two parts meet. One package owns it |
| **Exterior, Dollhouse, Floor plan, Walk** | Views of the viewer. *Dollhouse* takes away roof, top ceiling and outer walls, so that one looks into the rooms |
| **Provenance** | Where a value comes from and how sure it is |
| **Tolerance** | How far the real part may be away from the model, right in 95 of 100 cases |
| **Release** | A checked version with a number, for example `v003` |
| **`public/`, `work/`** | Published files of a building; its private workspace |

## For agents

1. New building: [start-a-building.md](start-a-building.md). Existing building: first its `work/AGENTS.md`, then `work/LOG.md`.
2. Then read only the guide for your task. The contents list at its top leads to the section.
3. If two texts disagree, this order counts: the owner's word, the building's `AGENTS.md`, the Excel for attributes, values, codes and limits, then the guides. Report the contradiction.
4. Commit, push or publish only when the owner asks for it.
5. On Windows use `py` where a command says `python`.

**Files read by programs:** the Excel and the three `*.schema.json` in this folder. Do not move or rename them. `research/` (collected standards) and `reviews/` (reviews of these documents) are private and not in git.

**Older names** in notes and logs: `handbook.md`, `conventions.md` → project guide; `viewer.md`, `model-contract.md`, `model-handoff.md` → delivery guide and `viewer/README.md`; `sources.md`, `candidates.md` → `lookup/`.
