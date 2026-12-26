# Revit workflow

## Preflight and editing

Identify the actual Revit version, target process and document before live work. Read the MCP's context/API documentation and scripting skill, plus the repository toolkit. A historical process id is not current evidence. Follow existing save/checkpoint permissions; this skill grants no access to other documents.

A single Revit document is a serialized API/transaction target. Dry runs mutate temporarily and need the same scheduler. Authorized agents can prepare evidence/specifications offline. Recheck each hand-back against the latest baseline before committing.

Use stable product ids; reconcile native ids each run. Record inputs, dependencies, registry updates and verification. Report warnings by cause, without blanket dismissal. Preserve manual edits under the project's ownership policy.

## Constraints and functional probes

Use supported base/top levels and attachments, hosted families, actual floor openings, room-bounding settings and coherent stair/landing levels. Avoid overconstraining irregular fabric. Name and verify procedural dependencies where the API cannot persist a relationship.

Before bulk use, perform bounded functional probes in a disposable model or rolled-back transaction within an authorized session:
- move a wall; check its hosted window, void and room boundary;
- alter a level; check dependent floor, wall and stair geometry;
- edit a roof; inspect attached wall tops;
- edit/rebuild terrain; check excavations and parcel seams.

Inspect actual geometry after regeneration. A parameter proves storage, not behavior. Record native, procedural and unsupported relationships. Restore and verify the baseline. These are correctness probes, not speed benchmarks.

## Terrain operations

Current Autodesk documentation describes Toposolids from contours/CSV, independent splits, shape editing and excavations. Consult the installed API for callable operations: UI documentation does not prove MCP/API availability.

Use real splits or separate bounded Toposolids for independent parcel/site patches. Subdivisions remain dependent on their host; use them only when appropriate. Check native/exported exposed surfaces for overlaps.

Preserve control points and breaklines through conversion. Inspect native triangulation; split at an edge if the shaping method cannot preserve it. Imported data may be downsampled depending on import path/settings. Check retained coverage and geometric residuals; partition inputs before losing accuracy. Do not silently change application point limits.

Excavations are explicit dependencies. Documented versions support floors, roofs and Toposolids as excavators; stairs require a verified cut strategy. Inspect the actual cut elevation/volume, rather than assuming a floor underside cut. If rebuilding replaces the host, rebind cuts by product identity and recheck interfaces.

Autodesk's Cut Void Stability setting can perturb cuts to succeed, potentially by nearly 0.1 m. Inspect settings, warnings and actual geometry. Do not use a geometry-perturbing workaround to pass an accuracy gate without measuring its effect and finding an acceptable representation.

External constrained surface preparation can supply controls/patches for native Toposolids. Linked civil terrain may fit a requested workflow, but is not equivalent to locally editable terrain. Do not install software, substitute reference-only meshes or abandon editability merely because one operation failed.

## Families, roofs and export

Verify type/instance parameters, placement offsets and actual void behavior on an exemplar. Category alone does not prove correct hosting, quantities or export classification.

Treat notes from other versions/projects as hypotheses. Never change measured slopes or silently freeze wall tops because a prior workaround avoided an exception.

The full native model remains authoritative. Viewer instancing, tiling, decimation and materials are a separate process with their own measured deviation. Test an early representative exchange for units, orientation, identity, category, rooms, openings and site/context separation.

Authoritative links: [sources](sources.md).
