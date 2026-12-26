# Worked examples

Synthetic examples in metres. These dimensions/thresholds are not evidence about any actual building or default project tolerances. They define observable outcomes, not prevalidated Revit scripts.

## T1 — Continuous terrain split

Extent: square (0,0), (20,0), (20,20), (0,20). Parcel: (5,5), (15,5), (15,15), (5,15). Terrain z = 0.1x + 0.05y.

Expected site footprint 100 m2; context 300 m2 with parcel-shaped hole; union 400 m2. Interior overlap and symmetric difference zero within numerical epsilon.

Shared corner heights: 0.75, 1.75, 2.25, 1.25 m. Both surfaces at (10,5): 1.25 m. Reuse seam controls; check native interpolated edges.

Inject a 0.03 m upward shift on one side. With a synthetic 0.005 m seam tolerance, T2 fails. Do not blend the error into the parcel geometry.

## T2 — Retaining wall at parcel boundary

Lower terrace z = 0.0; upper z = 1.2. They meet the two faces of a wall of measured 0.3 m thickness. Use separate patches at the toe/crest and a wall component.

Expected: supported 1.2 m change, no terrain triangle across the wall, no exposed terrace overlap, correct connection to each wall face. Equal-height seam acceptance is inappropriate. One heightfield cannot encode two elevations at the same XY on a vertical face.

## T3 — Terrace and external stair

Synthetic evidence: terrace finish +1.20; six rises of 0.20; five intermediate goings of 0.30 before the terrace landing; clear width 1.50. Declare tread-count conventions.

Section through the flight and both edges: terrain does not cover treads or enter the required pedestrian volume. Rebuild the supporting terrain, rebind the cut and reproduce the section. Missing excavation fails B5/T3 even if the terrain is valid.

A changed surveyed threshold needs a source-backed patch; do not move it just to meet a coarse raster.

## B1 — Hosted window

Wall: length 5.00, thickness 0.60, height 3.20. Opening: width 1.20, height 1.80, sill 0.90, center 2.00 from wall start. Frame reference: 0.15 from exterior face, giving an asymmetric reveal.

Expected cut z = 0.90 to 2.70, correct frame depth/orientation and room boundary. In an authorized disposable/rollback probe, translate wall by 0.10 perpendicular to itself: frame and void follow. Change width to 1.30; inspect both cut faces. Restore/verify the baseline. Stored width with unchanged void fails B5.

## B2 — False room-area pass

Source polygon 5.00 by 4.00 gives 20.00 m2. Actual finished walls enclose 4.80 by 4.00, giving 19.20 m2.

A source-space extrusion still reports 20.00 and passes extraction. A native room reports -4% difference and fails a synthetic 3% threshold. Check wall reference faces, finishes, phase and area convention; do not replace the room quantity with the label.

## C1 — Good fit, wrong placement

Fitted control points have 0.005 m RMS, but an independent checkpoint is 0.80 m away. The fit does not establish centimetre absolute accuracy. Investigate source coordinates, datum, units, axes and epoch. Report local fit and absolute mismatch separately.

## E1 — Fine detail, unknown fabrication

A stone cornice has a supported photographed outline but no section or fixing detail. Model the requested visible shape, mark inferred depth and retain unknown concealed assembly. Do not fabricate anchors or call it fabrication-ready to satisfy LOD 400.

## R1 — Assumed stair versus measured wall

An assumed run clashes with a wall in two registered plans. Review stair sections, dating and levels first. Automatically cutting the wall would pass clearance while reducing fidelity. Retain the unresolved route or explicitly uncertain hypothesis until evidence supports it.

## Use

Identify the applicable gate, native evidence needed and failure condition. During implementation execute relevant examples in an isolated authorized model and retain captures/run records. Arithmetic on inputs does not validate a native adapter.
