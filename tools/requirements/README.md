# Information requirements: master data

[information-requirements.xlsx](../../docs/information-requirements.xlsx) is written from the tables in `data/`. Both people and scripts use the same content: the scripts read `requirements.json`.

| To change something | Do this |
|---|---|
| In a text editor | Edit `data/*.csv`, then `py tools/requirements/build.py` |
| In Excel | Edit and save the workbook, then `py tools/requirements/from_xlsx.py`, then `build.py` |

- `build.py` checks the tables first (ids, lists, examples, schema keys, IFC4 names) and refuses to overwrite edits in Excel that were not taken over. `build.py --check` only checks.
- **Ids never change and are never used twice.** A new meaning is a new row; the old one is withdrawn.
- Every change gets a line in `data/changes.csv` and a new version number.
- A rule marked "script" names a function that exists.

| File | Content |
|---|---|
| `data/` | One table per sheet |
| `requirements_data.py`, `geodesy.py` | Shared functions |
| `requirements.json` | The same content for scripts, generated |

Test: `py tests/requirements_test.py`
