# Terrain and surroundings

## Source and authored site

Keep source terrain immutable. Build an editable site with explicit, source-backed corrections. Separate surrounding terrain/building context from the detailed site using the same frame.

For Switzerland, swissALTI3D provides a bare-earth starting surface and swissBUILDINGS3D contextual building forms. Roof/vegetation surface data is not bare earth. Cell size is not accuracy. Record actual tile, acquisition/edition, vertical reference, source class and uncertainty; see [sources](sources.md).

Declare the context extent for the requested setting/views. Avoid presentation edges dominating the result. Retain complete buildings crossing the outer boundary or explicitly record clipping. Do not split a building at a site parcel edge.

## Parcel split

1. Identify the best available parcel polygon, rights, date and reliability. If official geometry is unavailable, label the evidenced study boundary provisional.
2. Validate rings, holes, multiparts, units and topology without silently moving corners.
3. In plan derive site = context extent intersect parcel; surroundings = context extent minus parcel. Track additional exclusions.
4. Generate shared XY boundaries once. Reuse their controls/heights on both sides where the physical terrain is continuous.
5. Check native surfaces after triangulation: no unintended interior overlap; union covers extent minus explicit exclusions.
6. Where a parcel edge follows a retaining wall/step, model the real discontinuity and its component. Do not force unequal physical levels to match.
7. If native splitting fails, create bounded patches/tiles from the same authoritative constraints. Preserve parcel geometry and seam.

The parcel split controls ownership, editing and display. It does not create a physical trench, wall or grade change.

## Beyond a national elevation grid

Preserve crest/toe breaklines; tops/bottoms of retaining walls; terrace/pavement/threshold levels; treads/landings/ramps; kerbs/path edges; basin rims/water levels; holes, wells, basement exposure and excavations.

Use local surveys, registered CAD/sections, classified ground points and calibrated imagery as available. Do not smooth retaining edges or interpolate terrain through stairs, buildings or voids.

A 2.5D surface has one height per XY. Model vertical retaining faces/overhangs as separate components with terrain patches on each side. Representation thickness is not surveyed geological depth.

## Edit contract

The backend must support, directly or through reproducible stages:
- moving/adding/removing elevation controls;
- editing boundaries without drifting authoritative seams;
- preserving breaklines and independent upper/lower surfaces;
- terraces, ramps, holes and building/step excavations;
- rebuilding dependencies while preserving approved edits.

Classify controls as measured, derived seam, inferred or authored correction. Record source, old/new values, reason, patch and dependencies. Manual edits become specification patches or explicitly preserved owned elements.

Use [Revit workflow](revit-workflow.md) for Revit. Elsewhere prove equivalent resulting geometry/edit behavior rather than trusting tool names.

## Context buildings

Use stable identities, separate site/context and remove source hull duplicates replaced by detailed models. Preserve footprint, roof form, placement and height within context requirements. Do not infer interiors. National data can omit roof features and carry decimetre uncertainty.

Check closure, ground contact, date, axes and units. Do not automatically shift every hull onto terrain: investigate epochs/datums and distinguish basement depth from floating geometry.

## Outputs

Plan partition overlay; height residuals along continuous seams; sections through distinct constructed interfaces; source/control deviations; correction/breakline inventory; building replacement report; post-regeneration cut checks. See [validation](validation.md) and [worked examples](worked-examples.md).
