# Validation rules

## Four separate results

1. Evidence adequacy: can sources support the requested attribute, date and accuracy?
2. Model fidelity: does actual model geometry fit evidence within declared tolerances?
3. BIM behavior: are categories, hosts, rooms, quantities and edit dependencies correct?
4. Exchange fidelity: does the delivered/exported result preserve the intended model?

A valid model can be inaccurate. Exact input polygons can generate wrong geometry. Matching an old source does not establish current conditions.

## Check records

Record check id, model revision/hash, expected scope/population, observed/tested population, exclusions/missing items, method, reference data, frame/units, threshold and basis, measured result, worst-location evidence, status and finding ids.

Statuses: pass, fail, not-tested, evidence-limited, or not-applicable with reason. Missing data/checks never default to pass. Empty scope is not a pass unless the inventory establishes genuine non-applicability.

Set tolerances before acceptance. Distinguish topology epsilon, model-to-source tolerance and survey uncertainty. Name units/statistics: maximum, percentile, RMS, 1 sigma, estimated 95%, etc. Report bias/outliers; do not bury a local failure in an average.

## Gate catalogue

| ID | Check | Acceptance logic |
|---|---|---|
| E1 | State/expected-element inventory | Every expected item modeled or explicitly unresolved; no silent omission |
| C1 | Units, transform, heights, independent control | Correct round trip; local/absolute residuals separate; no unsupported accuracy claim |
| B1 | Native plans/sections | Positions, thicknesses, levels meet group tolerances; significant irregularities retained |
| B2 | Native rooms | Closed, correct phase/level, non-overlapping; area convention and independent boundary/area comparison |
| B3 | Openings/roof features | Inventory complete; hosts/cuts, size, orientation, heights and roof junctions checked |
| B4 | Circulation/enclosure | Required routes accounted for; arrivals, holes, clearances/clashes checked; no fabricated passage to make assumptions fit |
| B5 | Constraints/regeneration | Representative edits and repeat stages preserve relations, identities and approved manual edits |
| T1 | Terrain plan partition | Union equals extent minus holes; no unintended gaps/overlaps; parcel boundary within declared tolerance |
| T2 | Continuous terrain seams | Same boundary geometry; native interpolated heights within seam tolerance |
| T3 | Breaklines/built interfaces | Crest/toe and connection heights preserved; no terrain bridge through walls, steps or holes |
| T4 | Terrain accuracy/edits | Native surface checked against retained source and independent control; corrections and downsampling quantified |
| T5 | Context buildings | Expected buildings present once; detailed replacements deduplicated; placement/roofs/ground contact checked |
| X1 | Native validity/exchange | Nonempty valid geometry; identity, provenance, categories, units, rooms, cuts and export deviation checked |

A real step on the parcel boundary uses T3; do not impose continuous-height T2 there.

## Terrain metrics

Check plan partition by symmetric difference between intended domain and union of patch footprints, plus pairwise interior overlap. Count holes correctly. Equal area totals cannot establish correct partition: a gap and overlap can cancel.

Compare heights on native top faces at common boundary XY samples, including edge interiors and every change of segment/triangle. Equal endpoints do not guarantee a matching seam. At physical discontinuities check each side against its own connection line.

Use vertical residuals for terrain heights and appropriate 3D/normal distance for near-vertical structures. Report sample distribution, occlusion and no-data areas. Separate deliberate, evidenced terrace corrections from unintended raster deviations.

## Architecture metrics

Get areas/boundaries from native rooms/walls. Validate source-polygon extraction separately. Compare shape/location in overlays and sections: equal area alone is insufficient.

Use model geometry for clashes/clearances, with declared numerical tolerance and intended contact/joins distinguished from harmful intersections. Collision-free invented stairs still fail evidence requirements.

## Review and completion

Review every critical interface and inventory coverage. Sample repetition only after validating the type, while checking instance variations/placement. Retain plans, sections, facade matches, terrain seam overlays and worst residual locations.

Close findings through verified correction, stronger evidence or an explicitly accepted scope change. Explanations do not pass unresolved requirements. When evidence is exhausted, report a partial result and targeted acquisition needs. Two rounds without improvement do not establish correctness.
