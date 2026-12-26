# Sources and limits

Reviewed 2026-10-17. This is an original operational guide, not a reproduced manual, certification or assertion that every cited organization's rules apply.

## Owner-supplied research

In the reconstruction repository, start at docs/research/README.md and findings.md. Source PDFs/conversions remain there and are not bundled here. These are PDF page references; check the original when a converted diagram/table is ambiguous.

| Source | Relevant material | Use |
|---|---|---|
| Bauen digital Schweiz / buildingSMART Switzerland, LOIN Grundlagen, January 2024 | pp. 9–18, 22; md/2024-01-LOIN-Grundlagen.md | Requirements per use/component; separate geometry, information and documentation |
| Same publisher, LOIN Hochbau Anwendung, January 2024 | pp. 11–40; md/2024-01-LOIN-Hochbau-Anwendung.md | Component-specific information needs |
| Same publisher, LOIN Landschaftsarchitektur Anwendung, January 2024 | pp. 5–10; md/2024-01-LOIN-Landschaftsarchitektur-Anwendung.md | Different requirements for terrain, constructed surfaces and vegetation |
| Same publisher, Bestandesaufnahmen Umgebung, June 2026 | pp. 5–8, 10–26; md/2026_06_Leitlinien_Bestandesaufnahmen_Landschaft_DE.md | Absolute/relative accuracy, survey/modeling reports, breaklines and connection heights |
| Historic England, BIM for Heritage HEAG154, 2017 | sections 2.2–2.3, PDF pp. 15–23; md/HEAG 154 BIM for Heritage.md | Validate legacy data; tolerance versus detail; uncertainty and irregularity |
| Wuppertal / Darmstadt, Modellierungsgrundlagen, October 2021 | sections 2.2–2.5, PDF pp. 13–18; md/Modellierungsrichtlinie._Hauptdokument.md | Appropriate component tools, coordinated frames, rooms and trial exchanges |

The supplied SBB IM-70018 v5-0 copy is classified internal. It is organization-specific, not redistributed or adopted as a mandatory standard here. None of these seven documents is a BBL mandate. See the research README before redistributing originals. No source tables, diagrams or PDFs are copied into this skill.

## Public technical references

- [BIMForum LOD Specification 2025](https://bimforum.org/wp-content/uploads/2026/01/LOD-Spec-2025-Part-I-Official.pdf): LOD 400 includes fabrication, assembly and installation requirements; fine visible geometry alone cannot establish those uses.
- [swissALTI3D](https://www.swisstopo.admin.ch/en/height-model-swissalti3d): bare-earth elevation; 0.5 m/2 m grid; accuracy varies by source generation and is distinct from grid size.
- [swissBUILDINGS3D 3.0 Beta](https://www.swisstopo.admin.ch/en/landscape-model-swissbuildings3d-3-0-beta): context/roof forms; stated precision approximately 0.3–0.5 m in plan/height; small roof features generally absent.
- [Revit 2027 imported Toposolids](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-Model/files/GUID-A1E1DE84-29AE-4B99-B377-091C0AC45249.htm): contour/CSV import and downsampling.
- [Revit 2027 splits](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-Model/files/GUID-40DAA2D0-9797-4937-AE6B-51EC92D599BC.htm): independently editable splits.
- [Revit 2027 subdivisions](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-Model/files/GUID-BA7C38A7-7E8B-45CC-B4A3-950D19B48C66.htm): regions dependent on the host.
- [Revit 2027 excavations](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-Model/files/GUID-21047A44-6030-49E8-B1B9-03366EA6A0C2.htm): excavator categories and Cut Void Stability perturbations.

Recheck API behavior in the installed version before implementation. Worked examples are original synthetic scenarios, not source dimensions or an adopted tolerance standard.
