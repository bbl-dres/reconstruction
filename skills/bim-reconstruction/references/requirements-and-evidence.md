# Requirements and evidence

## Modeling contract

For each component group specify intended use, represented date, included geometry, required attributes/documentation, native category and edit behavior, evidence, model-to-source tolerance, absolute/relative uncertainty and acceptance check. Location, detail, appearance and parametric behavior are separate requirements.

Treat LOD 300 as an orientation until its content is defined. Existing repositories may use a parameter called LOD for geometric detail (LOG); retain that meaning and schema. Under BIMForum terminology, LOD 400 includes fabrication/assembly/installation information. Detailed ornament alone does not establish that reliability. Honor finer geometry requests without inventing hidden fixings, construction layers or material performance.

| Group | Geometry and relationships | Evidence and independent acceptance |
|---|---|---|
| Walls/slabs | Thickness, levels, irregularities above tolerance, joins, openings, soffits | Registered plans/sections; extracted model cuts and room boundaries |
| Roofs/openings | Eaves/ridges/valleys, junctions, opening dimensions, reveals, frames, host cuts | Sections, roof plans, calibrated elevations/photos, survey; complete feature inventory |
| Stairs/thresholds | Flights, landings, risers, goings, soffits, openings, evidenced rails | Floor-to-floor sections, connectivity, model clearance and arrival checks |
| Important details | Named profiles, reliefs, stonework, joinery | Close imagery/dimensions; inferred depth/assembly disclosed |
| Site interfaces | Terraces, walls, stairs, ramps, kerbs, top/bottom connections | Survey points/breaklines; interface sections and residuals |
| Terrain/context | Declared extent, terrain and building hulls/roof forms | Dataset identity/date, alignment, seam checks |

Numerical tolerances are project decisions supported by evidence, not inherent in a LOD label. Set them before accepting a package; do not widen them retrospectively just to pass.

## Sources and represented state

Register source identity, date, coverage, units, coordinate/height reference and calibration. Rank evidence by relevance to the attribute and state, not a blanket newest-wins rule. Reconcile revisions element by element: unchanged, modified, added, removed or unresolved. A later plan can establish XY without establishing soffits or a historic roof profile.

Use physical facade keys with drawing-name aliases where north labels disagree. Inventory expected rooms, openings, roof features and site structures. Rejected extraction candidates stay in the evidence ledger; never instantiate them as a fallback or erase the coverage gap.

Keep per-attribute evidence. Example: wall XY measured from a plan, top inferred from a neighboring bay, appearance photo-supported, hidden construction unknown. Preserve element-level method/confidence fields and link the detailed record. Unknown dimensions are not zero.

## Control and uncertainty

Use a local origin and documented geographic transform. Confirm units, axis order, rotation and vertical datum separately. A navigation pin or title-block altitude does not establish survey control.

Distinguish calibration residuals on fitted points, independent checkpoint residuals, local model-to-source deviation, and absolute uncertainty of source/geographic placement. A tiny fit residual cannot cancel biased source coordinates. Reserve independent checks where available; otherwise report unvalidated placement.

Do not call twice an RMS a 95% absolute guarantee without an appropriate error model, bias assessment and sample basis. Preserve the project's Tol_H/Tol_V convention while recording its actual basis.

## Evidence-limited work

Do not distort measured geometry to accommodate an inferred feature. Revisit the feature, registration, date and interpretation first. A documentary reconstruction can contain explicit assumptions; it cannot certify unknown current conditions. Ask a focused evidence question only when investigation cannot resolve a material decision.
