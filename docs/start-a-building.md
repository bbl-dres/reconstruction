# Start a new building

[← All documents](README.md)

An AI agent does the research and writes the scripts that build the model. **You** choose the building, supply what you have, decide open questions, look at the result and approve it. You do not have to program.

**You get** a 3D model in the web viewer, an IFC file for other BIM programs, and a record of where every part comes from.

## The way of a building

![Six phases from left to right: set up, evidence, position, model, review, release. The agent works in all of them; below each phase stands what you decide. Model and review repeat until nothing important is open.](images/phases-of-a-building.svg)
*The agent works, you decide once in each phase.*

| Phase | The agent | You |
|---|---|---|
| **0 Set up** | Creates the folder, writes down uses and scope | Choose the building, its uses and the date to show |
| **1 Evidence** | Searches plans, photographs and geodata; registers them; lists the gaps | Hand over files, answer questions, order from archives |
| **2 Position and levels** | Fixes origin, north, storey heights and window axes; writes the list of parts | Look at the list of differences between the sources |
| **3 Model** | Envelope → inside → furniture → garden. Compares with photographs | **Look at the first version in the viewer** and say what is wrong |
| **4 Review** | Independent reviewers check; the builder corrects | Walk through every floor |
| **5 Release** | Files, tests, gallery entry | Approve the publication, or not |

## Before you start

- **Decide:** which building, for which [use](information-requirements.xlsx), shown at which date.
- **Install:** Windows, BIMCraft, Python 3.11 or later, Node.js 24, Git, Blender 5.2 (only for pictures) and an AI agent that can work in this folder. Then once: `py -m pip install -r tools/bimcraft/requirements.txt`.
- **Collect:** plans, photographs, links. For each: where does it come from, may it be published? "Unknown" is a good answer.

## What to say to the agent

> Start a new building "My House" at Example Street 1. Read `docs/start-a-building.md`. Uses: web viewer and IFC. Show the state of 2026. My files are in `C:\…`.

The rest of this page is for the agent. Someone in your team draws by hand? See [Drawing by hand](modeling-guide.md#18-drawing-by-hand).

---

## Steps for the agent

Example: id `my-house`, name "My House", code `MH`. Run the commands in Git Bash (part of Git), from the repository root unless a folder is named. Work along `work/CHECKLIST.md`, a copy of [this page](../reconstructions/_template/work/CHECKLIST.md): it lists what to decide and what to look at.

### 1. Create the folder

```sh
py tools/bimcraft/new_building.py my-house "My House" MH
```

Copies the template and the [starter kit](../tools/bimcraft/README.md) and fills in id, name, code and date. The code has two capital letters. The kit contains a tiny example house. **Run steps 4 to 6 once before you change anything:** they must pass. Together they take about two minutes. Only a trial? Add `--to FOLDER` outside the repository: it gets a copy of everything that is needed, and you run the commands from there.

*Done when* every place in the printed list is filled in.

### 2. Write down the task, register the evidence

Fill `work/AGENTS.md` and `project.json`: uses, date to show, scope, what is left out. `ORCHESTRATOR.md` is only for a team.

```sh
py tools/reference-catalog/references.py --workspace reconstructions/my-house/work --intake FILE --source WHERE-FROM
py tools/reference-catalog/references.py --workspace reconstructions/my-house/work --promote FILE-NAME --folder photos/exterior --kind photograph --title "South front" --rights unknown --number MH-S001 --available public --available-where "https://…"
py tools/reference-catalog/references.py --workspace reconstructions/my-house/work --validate --strict
```

`--intake` copies a file into `incoming/`. Look at it, then `--promote` moves it to its folder and writes its record. `--number` is the source number that the model uses. `--available` says whether anyone can see the source (`public`, `"not public"` or `unknown`): it decides what may be shown of closed rooms.

Where to search: [evidence sources](lookup/evidence-sources.md). Rules: [project guide, evidence](project-guide.md#5-evidence).

*Done when* `incoming/` is empty, every file has a record with its rights, and the check passes.

### 3. Describe the building

**First read these sections of the [modelling guide](modeling-guide.md):** Ten rules, Before modelling, What we show and what we never show, Position on the map, Structure of the model, Names, families and types, Storeys and rooms. They hold decisions that are hard to change later.

In `work/build/bimcraft_ws/`: `SPEC.md` holds origin, levels, packages and who owns which joint; `house.py` holds the same as data, with the source list, the position and three building corners from the survey (reference points). Storey names are English, with the original name beside them. Write the same position into `web_config.json`. For every closed room of which more than a blank room is shown, `work/build/rooms_en.csv` names the contents and the public source. How to choose the origin: [modelling guide, Position on the map](modeling-guide.md#8-position-on-the-map).

*Done when* every number names its source or says "inferred".

### 4. Build one package, look, build the next

```sh
cd reconstructions/my-house/work/build/bimcraft_ws
py kit.py            # empty model with levels and materials
py building.py       # one package; copy this file for the next one
py site.py
py points.py         # origin and reference points; tests the position
```

Read the rest of the [modelling guide](modeling-guide.md) before the first package. All commands of the program: `"C:/Program Files/BIMCraft/bimcraft-cli.exe" commands`. A new package also goes into `PARTS` in `house.py`. A package drawn by hand comes in with `py tools/bimcraft/start_file.py take my-house FILE.bimc PACKAGE`, run from the repository root.

*Done when* each package says "0 warnings" and looks like its photographs.

### 5. Join and check

```sh
py join.py
py join.py export    # the next four checks and the pictures read these files
py join.py shapes
py door_check.py
py plant_check.py
py bim_audit.py
sh render.sh out/export/All.glb views/check.json out/pictures
```

*Done when* no id is used twice, no door is blocked, the audit shows nothing of high or medium weight, and you have looked at the pictures beside the evidence. Pictures show mistakes that no check finds.

### 6. Make the release files and look at them

```sh
cd ../../../../..    # the repository
py tools/bimcraft/web_bimcraft/web_bimcraft.py my-house   # builds, packs and tests web files and IFC
py tools/model-checks/walk_check.py reconstructions/my-house/work/build/web_stage   # floor under every room, way to every room
py tools/bimcraft/web_bimcraft/preview.py my-house        # prints the address, for example http://localhost:8060/reconstructions/my-house/
```

Settings: `web_config.json` (names, storeys, position, uses, licence), `texts.py` (visible words), `views.json` (saved views), `routes.json` (test walks).

The end of the output compares the files with the [information requirements](information-requirements.xlsx). `NO` is a broken rule: correct it. `warn` needs a reason, for example a stair opening in the floor. `listed as not known` names each missing value, for example the official building id: look for it once more, then leave it listed. Never fill it with a guess.

*Done when* the release command says `PASS`, the walk check finds nothing, no requirement is marked `NO`, you can explain every `warn` and every value that is not known, and Exterior, Dollhouse, Floor plan and Walk look right. **Show it to the owner now,** long before it is finished.

### 7. Review and release

[Review rounds](project-guide.md#10-checks-and-review-rounds), then the [release checklist](delivery-guide.md#10-release-checklist). Publishing needs the owner's yes.

## Always

- Nothing is invented. What is not known is written down as unknown.
- Nothing from `work/` is published.
- Nothing goes public without the owner's yes.
