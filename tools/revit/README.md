# Revit toolkit

For reconstructions that exist as a Revit model. New models, and all six published ones, are made in BIMCraft ([project guide](../../docs/project-guide.md#3-modelling-programs)). The scripts run through the pyRevit MCP. What a model must be: [modelling guide](../../docs/modeling-guide.md).

## Environment

- Revit 2027 with pyRevit 7, its agent host enabled (`pyrevit configs agent enable`), the model open in that session. Otherwise the MCP reports `no_revit`.
- Python 3.11 or later with numpy and Pillow; Node.js 24 for the checks.
- **Only the owner saves the Revit file:** the agent runtime cannot. Keep at most one committed package unsaved.
- **Units:** metres in records, millimetres for element dimensions, feet inside the Revit API. `rvt_base.py` holds the only conversion; never convert elsewhere.
- **One Revit call at a time.** Parallel calls report `revit_busy`. If the report names a window, a dialog is open: tell the owner.

## Build loop

```text
specification  →  stage, dry run  →  read changes and warnings  →  commit  →  picture and log  →  owner saves
  →  provenance stage last  →  checks  →  export chain  →  look in the viewer
```

1. **Start:** `get_context`, then `get_skill("revit-scripting")`. Under policy `auto`, `run_modify` without `dry_run` commits at once; `run_query` changes nothing.
2. **Change a stage** in `work/build/revit_ws/stages/`, never the model by hand. A stage can be run again: it finds its elements by tag and Mark. `MANIFEST.json` records the order. New stages start from `stage_template.py`.
3. **Run it** with the workspace `work/build/revit_ws`, `inputs={'part': 'all'}`, first `dry_run=true`, then `false`:

   ```python
   import io
   exec(compile(io.open(r'<work>\build\revit_ws\stages\s12_openings.py', encoding='utf-8').read(), 's12_openings.py', 'exec'), globals())
   ```

4. **Record:** run id in the stage header and in the manifest (`manifest_record`), picture (`capture_view`), log entry. `save_run_record.py` copies run records out of the pyRevit profile.
5. **Provenance last:** run the provenance stage after every geometry package; every element must be covered.
6. **Check:** `checks.py` with `run_query`, inputs `{'prefix': 'XX', 'tag': 'agent:xx'}`.

## Files

| File | Runs in | Use |
|---|---|---|
| `rvt_base.py` | Revit (IronPython 2.7) | Helpers: units, transactions, tags, marks, levels, rooms, registries with backups. Copied into `work/build/revit_ws/` |
| `provenance_params.py` | both | The provenance parameters; lies beside `rvt_base.py` |
| `shared_parameters.py` | Python | `--prefix XX --out FOLDER` writes the shared-parameter file, once per building |
| `provenance_stage.py` | Revit | Last stage: binds the parameters and fills them from the tags; settings in `provenance.json` |
| `checks.py` | Revit | Duplicate marks, untagged elements, missing method, free wall ends, stairs that do not arrive, rooms without area, furniture, open to the sky, through the roof |
| `stage_template.py` | Revit | Frame of a stage |
| `save_run_record.py` | Python | `--round work/reviews/<round> --run <id>` |
| `export/` | both | Export chain, below |
| `test_*.py`, `export/test_storey_classification.py` | Python | Tests; run them after a change |

## Export chain

Settings: `work/build/export/export_config.json`, made from `export/export_config.example.json`. Run from the repository root:

```text
x01_export_views.py        run_modify: the two export views and filters    inputs {'config': <path>}
x02_export_geometry.py     run_query per set: inputs {'config', 'view', 'set', 'out': <export>/raw, 'lod': 6}
x03_export_metadata.py     run_query per set: inputs {'config', 'set', 'out': <export>/raw}
python tools/revit/export/x10_build_glb.py        --config <export>/export_config.json
python tools/revit/export/x11_build_bim.py        --config ...
python tools/revit/export/x12_metadata_files.py   --config ...
python tools/revit/export/x20_publish.py          --config ...        release folder, catalog entry, content check
node   tools/revit/export/validate.mjs <id> <export>/stage
python tools/revit/export/serve_preview.py --building <id> --stage <export>/stage
python tools/revit/export/publish_catalog.py --config ...   [--dry]   makes it the one published version
```

`x20_publish.py` and `publish_catalog.py` write into `public/models/`: only with the owner's yes. Then run the [tests](../../viewer/README.md#tests) and look at Exterior, Dollhouse on every floor, Floor plan and Walk.

**Floors away from the storey height:** `storeyLevelPatterns` maps a storey id to patterns of Level names, for example `{"e2": ["^CP_CHA_E2(?:_|$)"]}`. Other names go by height. Unknown storeys and double matches stop the export.

## Pitfalls

Mistakes that can happen in any program are in the [modelling guide](../../docs/modeling-guide.md#common-mistakes).

| What happens | Prevention |
|---|---|
| Feet and metres mixed: distances 10.8 times too large, tests find nothing | Convert only with `ft()` and `m()` of `rvt_base.py` |
| One failing transaction rolls back the whole stage | Small parts, each in its own transaction |
| `ChangeTypeId` on a stair resets its number of risers | Read the number before, set it again after |
| Wall joins move wall ends by up to 0.4 m | Check the ends after joining |
| A duplicated baluster pattern refuses every family | Build the pattern on a new type first |
| DirectShapes stop the geometry export | Use loadable Generic Model families with a `Material` parameter |
| `LoadFamily` or `Regenerate` fails inside an open transaction | Load families outside the stage transaction |
| `NewFamilyInstance` takes z as offset from the level | Pass z minus the level height |
| An opening without a door leaves rooms open | Use a door family without a leaf |
| Ceilings hide the rooms in Dollhouse | Tag ceilings `:ceiling` and vaults `:vault` |
| The ground is not cut by stairs or sub-divisions | Model the zones as separate toposolids |
| The viewer still loads the old files | Run `publish_catalog.py` |
