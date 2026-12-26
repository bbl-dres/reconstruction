---
name: bim-reconstruction
description: Reconstruct or revise evidence-based BIM buildings, site terrain and surrounding buildings from drawings, surveys, point clouds and photographs. Use for native building components, heritage geometry, parcel terrain splits, modeling requirements and accuracy validation, including Revit workflows. Not for a mesh-only visualization or a performance benchmark.
---

# BIM reconstruction

Build an editable, evidence-backed model of the requested building and site. Preserve the user's chosen software, scope, target state and detail priorities. A plausible image, a valid IFC, or an element count does not establish fidelity.

## Start with the project

Read the project instructions, current state, evidence register and modeling brief. Reuse verified calibration and extraction work; an earlier model is a hypothesis to check, not a survey. Do not access or change a live model merely to prepare a brief.

Separate geometric detail/completeness, fit to evidence, accuracy in the geographic frame, evidence reliability/date, and native edit behavior. Declare concrete requirements per component group before modeling it. Do not manufacture information to satisfy a level number. See [requirements and evidence](references/requirements-and-evidence.md).

## Load only the relevant method

| Task | Read |
|---|---|
| Walls, floors, roofs, openings, stairs, rooms, historic details | [Building components](references/building-components.md) |
| Survey terrain, parcels, terraces, retaining walls, context buildings | [Terrain and surroundings](references/terrain-and-surroundings.md) |
| Revit authoring, constraints, families, transactions, terrain operations | [Revit workflow](references/revit-workflow.md) |
| Acceptance, deviation reports, coverage or misleading passes | [Validation](references/validation.md) |
| Need a concrete implementation or review example | [Worked examples](references/worked-examples.md) |
| Need research or authoritative product documentation | [Sources](references/sources.md) |

For terrain work read terrain and validation. For Revit building work read building components and Revit workflow. Use the project's existing helpers and parameter conventions.

## Work loop

1. Resolve the package's evidence and coordinate frame. Record conflicts and unknowns at attribute level.
2. Choose component representations and dependencies that preserve measured geometry. Validate a representative difficult junction before repeating it.
3. Produce a reviewable specification. Apply changes within the authorized model/session and existing save routine.
4. Inspect actual resulting geometry, rooms and relationships, then independently compare them with evidence. Include sections and coverage.
5. Repair failed requirements. Continue independent packages while a genuine evidence gap remains.
6. Hand back the native result, decisions, validation and limitations. Claim only the scope that passed.

Use stable product identities. Keep evidence, specifications and generated elements distinct so rebuilds preserve approved edits. Where several agents are already authorized, parallelize interpretation and offline preparation; serialize access to a single Revit document, including dry-run transactions.

## Completion

The project defines numerical tolerances and scope. Missing evidence, missing checks and excluded components remain visible in acceptance results. Do not convert them into passes through an explanation, a high detail label or a smaller denominator. Stop when requirements pass, or report an evidence-limited partial result with a concrete next evidence need. Do not impose a time/token budget or additional publication/approval workflow that the user did not request.
