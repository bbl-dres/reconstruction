# Reference library tool

`references.py` manages each reconstruction's evidence library in `reconstructions/<id>/work/references/`: intake into `incoming/`, validation of `manifest.json` (hashes, paths, duplicates, derivative parents, decision sources, unindexed files) and queries. The `research/` sub-folder of the library holds interpretation and is skipped by the validator. The index is the manifest together with `research/register.md`.

- `python tools/reference-catalog/references.py --workspace reconstructions/<id>/work --validate` verifies the library. Missing rights, records that do not fit `manifest.schema.json` and files waiting in `incoming/` are warnings. With `--strict` they are errors: use it for new buildings.
- `python tools/reference-catalog/references.py --workspace reconstructions/<id>/work --intake <file> --source <URL-or-identity>` copies an unverified item into `incoming/`.
- `python tools/reference-catalog/references.py --workspace reconstructions/<id>/work --promote <file> --folder photos/exterior --kind photograph --title "<title>" --rights unknown` moves a looked-at file from `incoming/` to its folder and writes its record. Optional: `--number XX-S001` (number in the source list), `--available public --available-where "page or link"` (anyone can see the source), `--licence`, `--publication yes|no`, `--created`, `--level`, `--space`, `--note`. The allowed kinds are in `manifest.schema.json`.
- `python tools/reference-catalog/references.py --workspace reconstructions/<id>/work --resolve <old-path-or-source-id>` finds current records.

Run from the repository root. Standard library only; the format test needs the Python package `jsonschema`. Source files and metadata belong in the workspace, never in this folder. Model screenshots belong in `work/reviews/`.
