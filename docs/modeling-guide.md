# 3D modelling guide

[← All documents](README.md)

How we build models of existing heritage buildings: goals, rules and mistakes to avoid. It rests on finished models and on guides of building owners, surveyors and heritage offices.

**Everyone** reads sections 1 to 4, **drafters** also 5 to 11 and 18. **AI agents** read everything before the first work package.

- **Information that the model must carry:** [information-requirements.xlsx](information-requirements.xlsx), here called the Excel. A model without it is not finished
- **Evidence, records, folders, release:** [project guide](project-guide.md)
- **Files for the web viewer and IFC:** [delivery guide](delivery-guide.md)

Status: draft, 1 January 2027.

## Contents

1. [Goals and words](#1-goals-and-words)
2. [Ten rules](#2-ten-rules)
3. [Before modelling](#3-before-modelling)
4. [What we show and what we never show](#4-what-we-show-and-what-we-never-show)
5. [Information and detail](#5-information-and-detail)
6. [Units, numbers and language](#6-units-numbers-and-language)
7. [Reading plans, photographs and survey data](#7-reading-plans-photographs-and-survey-data)
8. [Position on the map](#8-position-on-the-map)
9. [Structure of the model](#9-structure-of-the-model)
10. [Names, families and types](#10-names-families-and-types)
11. [Storeys and rooms](#11-storeys-and-rooms)
12. [The building, element by element](#12-the-building-element-by-element)
13. [Materials and textures](#13-materials-and-textures)
14. [Terrain, plants and surroundings](#14-terrain-plants-and-surroundings)
15. [What the web viewer needs](#15-what-the-web-viewer-needs)
16. [IFC, files and quantities](#16-ifc-files-and-quantities)
17. [Check and accept](#17-check-and-accept)
18. [Drawing by hand](#18-drawing-by-hand)
19. [Limits of BIMCraft and the web](#19-limits-of-bimcraft-and-the-web)

## 1. Goals and words

A good model:

- **looks like the building.** People who know it recognise every front and every visitor room
- **can be checked.** Every element says where its shape comes from, how it was measured and how far it may be off
- **is a real building model.** Walls are walls, doors are doors, equal things share one type
- **is also a database.** Every element, type, room and storey carries the [required information](#the-model-is-also-a-database)
- **is light.** It opens quickly in the browser
- **can be continued.** Someone else can open, understand and change it

It is not a survey, an as-built record, or a design or construction model. It says nothing about prices, structure, energy or fire safety.

### Words used in this guide

| Word | Meaning |
|---|---|
| **Family, type, instance** | A design, for example a panelled door; one size and finish of it; each place where it stands |
| **Work package** | A part of the model with one builder, for example the roof |
| **Work set** | Elements that are switched on and off together |
| **Closed room** | A room that is not open to visitors |
| **Inferred** | Concluded, not measured: from symmetry, a similar part or usual construction |
| **Tolerance** | How far the real part may be from the model, right in 95 of 100 cases |
| **Cadastral survey** | The official map of land parcels and building outlines |
| **IFC, GLB** | Open file format for building models; 3D file for the web viewer |
| **Dollhouse** | View without roof, top ceiling and exterior walls |

## 2. Ten rules

1. **Evidence first.** No element without a source, and nothing only to make the model look complete. Where the evidence ends, mark as *inferred*: a plain surface, a pattern between two proven places, or the estimated outline of a room. A pattern beyond the last proven place needs a written reason.
2. **Proportion before detail.** Check outline, axes, storey heights and opening sizes before any ornament.
3. **Two sources for every main dimension:** for a front an elevation *and* a photo, plan or survey. If they differ by more than 5 cm, write down which one you used and why.
4. **Count before you model.** List windows, doors, columns, lamps and ornaments with type, place and photo.
5. **One thing, one family,** placed many times, with types for size and finish.
6. **One owner per joint.** Where two work packages meet, one owns the joint. Write it down before work starts.
7. **Every room exists and can be entered,** also closed rooms. Each has a solid floor and a way in.
8. **Nothing twice, nothing floating.** No two bodies in one place, no two faces in one plane, no piece without support.
9. **Texture instead of geometry** for everything flatter than about 3 cm: joints, tiles, parquet, stucco relief. Leave out what nobody sees from 5 to 10 m.
10. **Look, compare, correct.** Render the model from where the photo was taken, put both side by side, and repeat until they agree, for every front and every visitor room.

## 3. Before modelling

Have these ready. Most rework came from skipping one.

| Prepare | Content |
|---|---|
| **Purpose** | What the model is for, and who receives it |
| **Evidence** | At least a floor plan of every storey, sections with every storey height, and three lengths measured at the building: length, width, one storey height. List what is missing |
| **State to show** | One date for the whole model, for example "after the reopening of May 2026" |
| **Origin** | Place, national coordinates, height, rotation, three measured points ([section 8](#8-position-on-the-map)) |
| **Model ground** | The square around the property ([section 14](#14-terrain-plants-and-surroundings)) |
| **Storey table** | Number, code, name, height of the finished floor ([section 11](#11-storeys-and-rooms)) |
| **Window axis table** | Per front, named by compass direction: axes from left to right seen from outside; width, sill and head per storey |
| **Type lists** | Windows, doors, columns, lamps, furniture, ornaments: design, count, places, photo |
| **Room list** | Id, name, open to visitors or not, public source, contents shown |
| **Material list** | Each colour with the photo it was taken from |
| **Joint table** | Which package owns which wall, slab, joint and lining |
| **Triangle budget** | Per package |

## 4. What we show and what we never show

The models are public. Anyone can read everything in them: shape, names, notes, ids, pictures and the IFC file. Ask two questions, in this order.

**1. Is it about security?** Then we never show, name or hint at it, **even if it has been published somewhere.**

| What | In the model |
|---|---|
| **Equipment:** cameras (CCTV), sensors, detectors, alarms, security gates, scanners, turnstiles, card readers, locks | Left out, without a note |
| **Rooms:** security control rooms, guard rooms, bank vaults, strongrooms, storage of collections, shelters for cultural property, cells, rooms for servers, communication, power, fuel and building control | A blank room called "Not public", like every other blank room |
| **Protection** against break-in, blast or bullets | Ordinary glass, door or wall; its class is not written down |
| **Knowledge:** access rights, patrols, routes of protected persons, deliveries of valuables, escape routes without signs | Not written down |
| **Weak points:** open safety problems, structural weaknesses and calculations, damage that helps an intruder | Left out, without a note |
| **Hidden rooms and passages** | Solid wall, without a note. The only exception to rule 7; the owner of the building decides |

**2. Is it already public?** Then we may show it.

| Public | Not public |
|---|---|
| Official websites of the owner, the authorities and the institution | Plans and lists from the owner, unless the owner releases them. We take only the [outline of closed rooms](#rooms-that-are-not-public-or-not-known) from them |
| Books, journals, press, films | Anything marked internal or confidential, also when it can be found online |
| Public walkthroughs, 360° tours, open days, guided tours | Private photos from inside, posts by staff |
| Open archives, inventories and open geodata | A room seen only through a window or from a drone |

- **Write down the public source** of every closed room that is shown with its contents. Without one it stays blank.
- **Never leave out a security room** or give it a special name or colour: that would show where it is.
- **Private life is not public:** no names of residents or staff, no use of private rooms, no personal objects.
- **Public is not free to copy.** A photograph in a book may show how a room looks. The picture itself needs a licence.
- **The building can be protected too.** If the architect or artist died less than 70 years ago, ask for permission before publishing, or record the decision of the owner.
- **Many public pieces can together say too much.** If in doubt, leave it blank and ask the owner of the building.
- **Working files:** sensitive originals stay in `work/`, which is not published. Notes there do not describe security either.

**Before every release**

1. Search all names, notes, ids and texts for the words above. `requirements_check.py --words` searches `bim.json` only: search viewer texts, about page, file names and picture data by hand.
2. Look at every closed room, in the web scene and in the IFC file.
3. Ask the owner whether something has changed: a new use, a new occupant, a new wish.

**Published by mistake?** Take it offline first, then tell the owner. Have it removed from the Git history and from caches too, and assume that somebody has copied it.

## 5. Information and detail

### The model is also a database

A model is shape **and** information. A door has an id, type, storey, two rooms, size, material and source, so the model can be searched, counted and maintained. The [Excel](information-requirements.xlsx) says what is required:

- **EIR, information requirements:** which information we ask for, for which use, in which format and IFC field, and how it is checked. Sheets *Attributes*, *Rules*, *Values*.
- **LOIN, level of information need:** how much shape, how many facts and which documents an element needs for its use, and no more. Sheet *Elements* and the use columns of *Attributes*. The column *Base* is for every model.

**These requirements can change.** Each edition has a number. The model states the edition it was made for (*Requirements version*, for example 0.4.0) and is checked against it. A newer edition applies from the next release of the model. The sheet *Changes* shows what is new and which older models are affected.

- **Fill in while modelling:** source, method and what is assumed. One entry for a group, such as all windows of a front, is enough.
- **Choose from the lists.** Free text cannot be counted or checked.
- **Leave no silent gap.** Write `unknown`, or leave the value out and list it as not known, as the Excel says.
- **A finely modelled guess is still a guess.** Decide level of shape, information, tolerance and reliability separately.

### Levels of detail

| Level | Meaning | For example |
|---|---|---|
| **100** | Plain body with the right position and size | Neighbouring buildings |
| **200** | Recognisable shape, main dimensions | Furniture, lamps, trees, terrain |
| **300** | Exact outline and openings, profiles that shape the look | Walls, stairs, doors, windows, ceilings |
| **350** | 300 plus fine profiles | The few rooms and pieces that carry the character, each one named |

![The same window four times. Level 100: a plain panel. Level 200: hood, surround, frame and sashes as simple shapes. Level 300: exact outline with segmental head, sill and glazing bars. Level 350: in addition the fine profiles.](images/levels-of-detail.svg)
*The same window at four levels, from the front and cut from above.*

The sheet *Elements* gives the level and tolerance of each element. Other offices use numbers such as "LOD 300" with another meaning: agree with partners on example pictures.

**Crooked walls.** If a wall bends by more than its tolerance, follow it with a few straight pieces. Describe what still differs.

**Accuracy.** Archive drawings and photographs give decimetres, at best a schematic 1:100 survey: not enough to plan construction work. With a good laser scan, aim for 1 cm at edges, 2.5 cm on surfaces and 5 cm on crooked old parts such as roofs, not for more.

### How heavy the model may be

- **House or villa with garden:** 1.2 million triangles. **Large museum or palace:** 1.7 million.
- **Building file,** house and garden: 15 MB. **Pictures,** unpacked in memory: 120 MiB, never above 256 MiB.

Every shape is drawn as triangles. The viewer simplifies nothing: a chair placed a thousand times is drawn a thousand times. Make the most repeated pieces the simplest, share few pictures and avoid long thin triangles. **Too heavy?** Simplify far trees first, then the ground beyond the property, the building last.

## 6. Units, numbers and language

| What | Write | Not like this |
|---|---|---|
| Length, height, position | Metres, up to three decimals: `2.135` | `213.5 cm`, `2,135` |
| Area, volume | m² and m³, rounded as the Excel says: `74.4` | `74.4 m2` in a number field |
| Angle, roof pitch | Degrees with decimals: `32.5` | `32°30'` |
| Share | 0 to 1: `0.35` | `35 %` |
| Date | Year-month-day: `2026-12-31` | `31.12.2026` |
| Not known | `unknown` or left out, as the Excel says | `0`, `-`, `?` |
| Does not apply | `n/a`, for example no number on the door | `none`, `-` |

**Millimetres** stand only in type names and on drawings, as whole numbers. BIMCraft works in millimetres inside; the scripts convert once.

**Everything in the model is in British English:** storeys, rooms, families, materials, notes. Proper names stay: "Goethe-Zimmer" becomes "Goethe room". The name on the plan goes into the field *Original name*, exactly as written.

## 7. Reading plans, photographs and survey data

### Which source counts

- **What is there, its form and number:** the newest dated photo. The newest aerial photo decides what still stands.
- **Size and place:** written figure, then survey, then scaled plan, then photo.
- **No figure and no better evidence:** round walls to 1 cm and openings to 5 cm. Draw straight and at right angles unless the plan differs by more than the tolerance.
- **Sources differ by more than the tolerance:** write it into the list of open questions.

### Survey data

In 95 of 100 cases the real point is within this distance, in metres.

| Source | In plan | In height |
|---|---|---|
| Survey on site, laser scan from the ground | 0.02–0.05 | 0.02–0.05 |
| Swiss cadastral survey, corner of a building | 0.20 in towns and building zones; 0.40 on farmland | none |
| Laser scan from the air | 0.40 | 0.20 |
| Swiss height model, below 2,000 m | – | 0.60; older data 1.00 |
| Swiss aerial photo with 10 cm pixels, on the ground | 0.30 | – |

- **Aerial photo:** use it to count and recognise. Roofs and tree tops lean away from its centre: take their place from the survey or laser scan. Its date is that of the flight, not of the download.
- **Laser scan:** leave out people, cars, number plates and false points behind glass and mirrors. Measure in the points, not in a mesh made from them. Record device, date, coordinate system, proven accuracy and how far the model differs from the scan. Keep the original.
- **Abroad,** take the accuracy from the description of the data.
- **Before you mix two sources,** compare them at ten clear points, such as ridges and paved ground. Correct a constant shift and write it down.

### Reading plans

- **Scale every plan and CAD file** on two known lengths, one in each direction. Copies are often stretched in one direction only. CAD files are often in millimetres, old plans in feet, which differed by region.
- **Read** title block, revision date, confidentiality mark and remarks. A recent export date does not make an old drawing a survey.
- **Test every sheet against the building:** overall size, storey heights, window axes, doors, roof. Note whether it shows the building or only a design.
- **Lay all storeys over each other** on stairs, chimneys and outer corners. If they do not fit, check the sheets before you move a wall.
- **Check which front a sheet shows.** Index lists mix up sides.
- **Dashed lines** are parts above the cut, for example wall over an opening. Outlines of stoves and fixtures are not walls.
- **A gap in a wall** is an opening without a door, unless a source shows that the wall ends there.
- **Remove tiny spikes** (about 4 cm) from traced outlines. They show as rods later.

### Reading photographs

- Solve the camera position from known points before you measure. An assumed eye height makes the result *inferred*.
- Note the date and compare several years: rooms and roofs change.
- A cropped copy of a photo is not a second source.

### Building phases and doubt

- **Show one date, with all its layers.** Later additions stay. Do not return a building to its "best" period. If the building changes after a release, make a new version.
- **Date nothing by its style.** Period, copy, rebuilt or protected: only from a heritage source. A copy is named as a copy.
- **Old evidence.** If it is more than ten years older than the date shown, say why the part still looks like this, or mark it as assumed. Photographs were retouched and plans show what was intended: check both against what stands today.
- **Say what is assumed:** shape, size, place or material. Do not fade or colour the public model; visitors see the reliability when they click a part.
- **Look at the model coloured by confidence** before a release. It shows where a front rests on guesses.

## 8. Position on the map

The model stays near 0,0,0. This point, the origin, is tied to the map.

1. **One origin per site,** for all buildings, garden and surroundings.
2. **Place it beside the building.** Take a clear outer corner of the main building, above the plinth. The origin lies exactly 10 m to the left and 10 m in front of it, so this corner is (10, 10, 0). If something stands there, use another whole number of metres and write it down.
3. **Axes:** x along the main front, y into the building, z up, in metres. **z = 0 is the finished ground floor at the main entrance.**
4. **Make it visible:** a marker with its tip on the point, arrows for x, y, z and map north, and a label, in the locked work set `01 Reference points`. The label shows coordinates, height, rotation and both reference systems. The marker goes into the IFC, not into the web model.
5. **Tie it to at least three building corners** from the survey, on different sides of the building. Fit the model to two and test it with the third. Better: eight corners or more, three only for the test. Never calculate a corner from the origin: it always fits and proves nothing. The survey may show the plinth, up to 10 cm outside the wall.
6. **Never move the origin and never scale the building to fit the map.** With a better survey only coordinates and rotation change, in a new version. Report the difference that remains. About 1 cm per 100 m, in the high Alps 2 to 3 cm, comes from the map projection and is no error.
7. **The height needs its own source:** a levelled threshold or a height on a section. Cadastral corners have none. Otherwise take the ground at the entrance from the national height model and add the step up to the floor; the tolerance is then at least 0.60 m. Never guess the height system of a plan.
8. **Test the rotation,** because a wrong plus or minus sign does not show in the model. Calculate where the three corners land on the map: within 0.30 m of the surveyed place, or within the stated accuracy of a map of 1:5000 or coarser.

![Left, the building from above: the origin P0 lies 10 m to the left and 10 m in front of corner P1, so P1 is at 10, 10, 0. x runs along the main front, y into the building; map north points in another direction. P2 is the opposite corner, P3 a third one. Right, a section at the main entrance: z = 0 is the finished ground floor.](images/origin-and-reference-points.svg)
*The origin P0 lies 10 m beside the building. The model is fitted to the surveyed corners P1 and P2 and tested with P3.*

- **Models already begun** keep their origin. Add only the marker and the points.
- **North** comes from the fit to the survey, never from the arrow on a plan.
- **Swiss sites** use LV95 for the position and LN02 for the height. LV95 numbers have seven digits; east starts with 2, north with 1. Six digits or fewer mean the old system LV03: convert them with swisstopo REFRAME, never by adding a fixed number.
- **Swiss heights:** a raw GPS height is 47 to 51 m too high. Many devices correct this: test yours at a point with a known height. Heights on plans from before about 1927 may be 3.26 m higher than today's.
- **Other countries:** find out the official system first.

## 9. Structure of the model

- **One place for every element:** project, site, building, storey, room. Its **base level** is the storey it belongs to, in the Excel *Main storey*.
- **Three scopes:** `building`, `site` (the property) and `surroundings`.
- **One model with work sets,** not several files: envelope, interior structure, finishes, furniture, site, plants, surroundings.
- **Native elements.** Make a wall as a wall and a stair as a stair. General objects are only for ornament, sculpture and what has no better class.
- **Elements know their host:** an opening its wall or slab, a door its opening, a railing its stair. Cut stair wells and shafts as openings; never build a wall or slab of pieces around a hole. A niche is a recess with the wall behind it.
- **Slabs** end at the inner face of the exterior walls and lie on the interior walls, unless a source shows otherwise. Each floor height and each thickness has its own slab. Where two heights meet, the edge between them is closed.
- **Structure and finish are separate.** Walls and slabs are single bodies, without inner layers unless there is evidence. Floor finish, lining, skirting and ceiling are their own elements.
- **Do not claim what is not known,** for example that a wall is load-bearing or fire-rated.

### Split walls and columns at every storey

A wall that runs from the cellar to the roof appears on the wrong storeys or stands alone in the air. Split walls can be shown, counted and exported by storey.

![Section through two storeys. Right: every wall and column is one piece per storey. The exterior wall goes from finished floor to finished floor, interior walls and columns from the slab to the underside of the slab above. Wrong: one wall or column runs through all storeys and cuts the slab.](images/walls-and-columns-per-storey.svg)
*Every wall and column ends at its storey. The floor finish is drawn thicker than it is.*

| Element | Base level | From | To |
|---|---|---|---|
| **Exterior wall** | Storey it stands on | Finished floor | Finished floor above, or eaves |
| **Interior wall** | Storey it stands on | Slab | Underside of slab, vault or roof above |
| **Column, pier, pilaster** | Storey it stands on | Slab or base | Underside of beam, vault or capital line above |
| **Lining, panelling** | Storey of the room | Finished floor | Ceiling |
| **Stair, ramp,** one per flight or per storey | Storey where it begins | Floor or landing below | Floor or landing above |
| **Gable, parapet** | Storey at whose height it begins | Top of the wall below | Roof, or its own top |
| **Slab with floor finish** | Storey whose floor it carries | – | – |
| **Ceiling, vault, visible beam** | Storey of the room below | – | – |
| **Balcony, loggia, terrace slab** | Storey whose door opens onto it | – | – |
| **Roof, dormer, gutter, chimney above the roof** | Storey directly below the roof, usually loft or attic | – | – |

- **The pieces stand exactly on each other:** same outer face, no gap, no overlap. If the wall gets thinner above, only the upper piece changes.
- **In the program,** set base level and height, or base and top level. A small offset is fine, for example down to the slab, but never lift a wall by a whole storey. If a floor height is wrong, correct the level, not each element, then check stairs, sills and linings.
- **On the lowest storey** the exterior wall goes at least 0.30 m into the ground.
- **Walls beside a high hall or stair hall** are split at the height of the storeys around it.
- **These stay in one piece,** on the storey where they begin, and list all storeys they touch: pilasters and columns that really run through several storeys, a wall piece with a window that crosses the storey line, lift shafts, downpipes. Write the reason down once per kind.
- **A chimney** above the roof is a piece of its own. Inside the building it is a wall and is split.
- **Nothing is copied** to show it on two storeys.

## 10. Names, families and types

One pattern for all names, so that people and scripts find the same thing.

| What | Pattern | Example | Not like this |
|---|---|---|---|
| **Family, element** | Element word, kind, what is special | Window, casement, segmental head | Old window north, Window 12 |
| **Type** | Size in mm, finish, what else differs | 1000 × 2100, oak, painted white | Type 1 |
| **Material** | Material, colour or finish | Sandstone, green-grey | Stone 2 |
| **Storey** | Name from [section 11](#11-storeys-and-rooms); other buildings after a comma | First floor, gatehouse | 1. OG |
| **Room** | English name | Dining room | Room 12 |
| **View** | Kind, what it shows | Section, main stair | View 3 |
| **Work set** | Number, content | `20 Interior structure` | Layer 7 |

1. **The first word says what it is.** Every element code has its fixed words in the sheet *Codes*: `E02.1` is "Exterior wall", never "Outer wall".
2. **Types begin with the size** as modelled: width × height, or width × height × depth. With a single number, say what it is: "400 thick", "1000 high". A lawn has no useful size: write only the finish. If nothing differs, write "One size".
3. **Never in the name of a family, type or element:** place, room, person, private use, building code, copy number, "Standard", "Component", abbreviations. Only inside BIMCraft do the letters of the building stand in front.
4. **Form:** singular, first letter capital, parts separated by commas. No `: / | ; _`.
5. **Correct a name** with the script or the command *Rename*; do not draw the element again. If the new name already exists, check first whether both are the same thing.

![One window design is the family: Window, casement, segmental head. It has two types, 1000 × 2100 and 800 × 1400, both oak, painted white. They are placed nine times on a front; each place is an instance. Wrong would be nine families for the same window.](images/family-type-instance.svg)
*Family = design, type = size and finish: here one design, two sizes, nine places.*

- **Always families:** doors, windows, columns, balusters, lamps, furniture, sanitary fixtures and trees.
- **Do not mirror a door or window.** Set its hand in the program, so that the opening direction stays right.
- **Compare all places of a type** before you round its size. A place without evidence of its own gets the method "Transferred from a similar part".
- **Test:** of all types of doors, windows, shutters, columns, lamps, sanitary fixtures and plants, fewer than 40 % are placed only once. If there are more, write down why. Never merge different things to reach the number.

### Ids and files

**An id never changes and is never used again,** because sources, decisions and older versions point to it. Change an element, do not delete it and draw it again. If it must be rebuilt, it keeps its id.

Only small letters, digits and hyphens, no accents. Two exceptions: capitals where the pattern says so, and `_` in work packages and own fields.

| What | Pattern | Example |
|---|---|---|
| **Building id** | Short name | `example-house` |
| **Building code** | Two capitals, for sources, decisions and own fields | `EH-S001`, `EH-D012`, `EH_Confidence` |
| **Building part** | 2 to 4 capitals; small letters inside ids | `MAI`, `GAT` |
| **Element id** | `<building>-<part>-<storey code>-<kind>-<nnn>`; new ones get the next number | `example-house-mai-00-door-007`, `example-house-gat-01-door-003` |
| **Mark in lists** | Letter and number | `W03` window, `D12` door |
| **Reference point** | P and number; P0 is the origin | `P1` |
| **Work package** | One or two words | `roof`, `interior_east` |
| **Texture file** | [Library id](../tools/materials/README.md), number | `stone-sandstone-green-grey-01.jpg` |
| **Release, its files** | Building id, `v`, three digits | `example-house-v003` |

## 11. Storeys and rooms

The storey numbers and the split between *room id* and *room number* follow the Swiss Federal Office for Buildings and Logistics (BBL, CAD guideline 1.0, 2026). The names and the order of the rooms are our own rules.

### Storeys: name and number

Each storey has **one number**, **one code** and **one English name**:

1. **00 is the storey of the main entrance,** also on a slope with a lower door. If steps inside lead up from the door to the rooms, z = 0 is the floor of the rooms; the vestibule belongs to the same storey and has its own height.
2. **The name follows the use, the number follows the count.** Every storey with rooms gets the next number, also a mezzanine, attic or loft. With a *Lower ground floor* at -1, the *Basement* below it is -2.
3. **Basement or lower ground floor?** Measure outside at the main front. More than half of the room height below the ground: *Basement*, even with small windows. Otherwise: *Lower ground floor*.
4. **A few steps are not a storey.** Floors that differ by less than half a storey height belong to the same storey; each room has its own floor height. Landings, galleries within a room, eaves and ridge are not storeys either.
5. **Every building on the site counts for itself.** An attached part with its own entrance and a dividing wall from ground to roof is usually a building of its own. The main building needs no addition. The others get their name after a comma and their part in front of the code: *First floor, gatehouse*, `gat-01`.
6. **Outside** is the storey *Grounds* with the code `site`.
7. **The code never changes,** the name may be corrected. It is `u1`, not `-1`, because a second hyphen in an id would be read wrongly. Models begun before 2027 keep their older codes, such as `eg` and `og1`.

![Section through a house. The storey of the main entrance is the ground floor, number 00, its floor is z = 0. Upwards: mezzanine 01, first floor 02, attic 03, loft 04. Downwards: basement -1 with the storey code u1. In all other storeys the code is the number.](images/storey-names-and-level-numbers.svg)
*Count up and down from the main entrance without a gap. With a mezzanine, the first floor is 02.*

| Storey | Name in the model | Level number | Storey code | On German, French, Italian plans |
|---|---|---|---|---|
| Second storey below the ground floor | Second basement; under a lower ground floor: Basement | -2 | `u2` | 2. Untergeschoss; 2e sous-sol; secondo piano interrato |
| First storey below, under ground | Basement | -1 | `u1` | Untergeschoss, Keller; sous-sol, cave; piano interrato |
| Same, more than half above the ground | Lower ground floor | -1 | `u1` | Tiefparterre, Souterrain; rez-de-chaussée inférieur; seminterrato |
| **Storey of the main entrance** | **Ground floor** | **00** | `00` | Erdgeschoss, Parterre; rez-de-chaussée; piano terra |
| Same, about half a storey above the ground | Raised ground floor | 00 | `00` | Hochparterre; rez-de-chaussée surélevé; piano rialzato |
| Low storey between two others | Mezzanine | next number | `01` | Zwischengeschoss; entresol; mezzanino |
| First full storey above the ground floor | First floor | next number | `01`, or `02` above a mezzanine | 1. Obergeschoss; premier étage; primo piano |
| Following storeys | Second floor, Third floor … | next number | `02`, `03` … | 2. Obergeschoss; deuxième étage; secondo piano |
| Rooms to use below the roof | Attic | next number | `03` | Dachgeschoss, Mansarde; combles; sottotetto |
| Empty space below the roof | Loft | next number; n/a if nobody can stand in it | `04`; `roof` with n/a | Estrich (Switzerland), Dachboden; grenier, galetas; solaio |

**Read the section, not only the word.** "1. Stock" can mean the ground floor on old plans, and "Estrich" is a floor screed in Germany. "Bel étage" and "piano nobile" are names of honour, not storeys: use the number and keep the word as original name.

### Rooms: name and number

A room can have three numbers. Do not mix them.

| Number | What it is | Example |
|---|---|---|
| **Room id** | Ours, for every room: building part, storey code, three digits. It links doors, furniture and sources to the room | `mai-00-004`: main building, ground floor, fourth room |
| **Room number** | As on the door or plan. None there: n/a | 12 |
| **Owner's number** | From the list of the owner, for example the AOID of the BBL | Not public |

**In which order**

1. Ground floor: the room behind the main entrance is 001. Other storeys: the landing or hall of the main stair is 001. Every storey begins again.
2. Then **clockwise, seen from above:** begin with the room on the left as you come in, follow the exterior walls round, then take the inner rooms.
3. A small room with only one door, such as a cupboard, follows the room it opens from.
4. Lifts, shafts and voids come after the rooms, balconies and terraces at the end.

**When something changes,** never renumber the other rooms. A room found later takes the next free number. If a room is divided, the larger part keeps the number and the other takes the next free one. If two rooms become one, the lower number stays and the other is never used again.

**The room name** is English, begins with a capital and says the use or the historic name: *Dining room*, *Stair hall*, *Ladies' salon*, *Goethe room*. No number in it, except when two rooms have the same name: *Bedroom 1*, *Bedroom 2*, in the order of their ids.

![Plan of a ground floor with ten rooms. 001 is the entrance hall, 002 the room on the left as you come in, 003 the cupboard that opens from it. 004 to 007 follow clockwise along the exterior walls, 008 is the stair hall inside, 009 the lift, 010 the terrace. The room id mai-00-004 means main building, ground floor, fourth room. The walls of a room are a, b, c, d, clockwise from the wall with the entrance door.](images/room-numbering.svg)
*First the entrance hall, then clockwise along the exterior walls. The inner stair hall, the lift and the terrace come last.*

**The walls of a room** have letters, clockwise from the wall with the entrance door: a, b, c, d. Use them in notes: "stove on wall c".

**Where a room ends**

- From finished floor to finished ceiling. Where no wall ends it, close the outline at the arch, beam or step and mark that side as open. Doors name both rooms they connect, windows the room they light.
- **Room area** is the net floor area inside the finished walls (SIA 416), without columns and shafts. Below a sloping ceiling it is the whole floor up to the walls.
- A stair hall or public lift shaft is one room per storey. A hall over two storeys is one room on its lower storey, with its full height. On the storey above, a *void* marks only the outline of the gap: no area, no height, no volume. A gallery that people can walk on is a room of its own there.
- Below 0.25 m² nothing is a room of its own: a small shaft counts as wall, the gap between two flights belongs to the stair hall, a niche is left out of the outline.
- Balconies, terraces and roof terraces are *outdoor* areas and do not count as floor area.

### Rooms that are not public or not known

**Model every room,** also closed rooms. A missing room is a hole in the plan and in the floor. A closed room without a public source is blank and is called "Not public":

- *Blank* means one light neutral colour (`neutral.volume` in the [material library](../tools/materials/README.md)), no furniture, lamps, equipment or ornament. It is still a real room with a floor and a door.
- *Not public* also means: no number, original name or use, and nothing about them in its id or notes.

The source decides how much is shown:

| What we have | Outline, floor, ceiling, doors | Contents | Name |
|---|---|---|---|
| **Public source,** or the room is open to visitors | As in the source | As in the source | Real name |
| **Not open, no public source** | From the plan, simplified. Only if the owner of the building objects: estimated, as in the next row | Blank: plain floor, walls and ceiling | "Not public" |
| **No data** | Estimated from the walls, windows and storeys around it; method *inferred*, confidence *low* | Blank | "Not public"; if visitors may enter: "Room, use not known" |

![Four times the same room. Public source: furniture, floor and wall as in the source, name Dining room. Not public: floor and door, but blank, name Not public. No data: size estimated, drawn dashed here, blank, name Not public. Wrong: the room is left out or a solid block.](images/shown-blank-or-estimated-room.svg)
*Every room exists. Only its contents depend on the source. The dashed lines are only in this drawing, not in the model.*

## 12. The building, element by element

The sheet *Elements* of the [Excel](information-requirements.xlsx) says what else to model and what to leave out. Names of the parts: picture after the first table.

### Fronts and roofs

| Element | Do | Avoid |
|---|---|---|
| **Exterior walls** | Outer face on the cadastral outline, or behind it where the survey shows the plinth. Show a lean of more than 3 cm. Split where a source shows another building period | One wall [through several storeys](#split-walls-and-columns-at-every-storey) |
| **Masonry** | Size of blocks, height of courses. Count the corner stones and their alternating lengths on both sides of the corner | A regular pattern by feeling; even rows for rubble stone |
| **Windows** | Look at the head (straight, segmental, round, pointed), number of panes, stone or wooden surround, second window layer. Measure width, height and reveal depth of the opening, then sashes and panes. Same axis on all storeys unless a source shows otherwise. Transparent glass | Widths from one plan sheet; modern undivided panes; one surround for all |
| **Hoods above windows** | Does the moulding itself bend, or does an arch sit on a straight one? | A straight cornice with an arch added |
| **Balconies, loggias, terraces** | Slab of its own from the outer face of the wall, with its real height and the step at the door. Railing or parapet on every open side; consoles as in the photo | The floor slab of the room running through; no door |
| **Cornices, mouldings** | One profile along the whole outline, around the corners | Pieces that stop at the edge |
| **Ornaments** | List all designs first; the right one at each place; simplified closed body, right silhouette | One ornament everywhere; old and new version together |
| **Roofs** | Look at the form (gable, hipped, mansard), covering, finish of ridge, hip and eaves. Planes from laser scan heights, ridge and eaves from photos, dormers and chimneys counted on the latest aerial photo | Ridge tiles where there is sheet metal |
| **Glass roofs** | Frame, main bars, transparent glass; the room below is visible | A closed surface below |

![Left, a front with the names of its parts: ridge, hip, chimney, dormer, eaves, cornice, corner stones, moulding, baluster, surround, leaf, threshold, plinth. Right, a window from the front and cut from above: hood, head, surround, glazing bar, pane, sash, sill, frame, reveal, wall, lining.](images/parts-of-a-front.svg)
*The names that this guide uses.*

**The size of a window or door** is the opening in the wall, not the free passage: with splayed reveals the narrowest place, with an arch the height to its crown.

### Doors, stairs, railings and columns

| Element | Do | Avoid |
|---|---|---|
| **Doors, gates** | Opening, frame, leaf, swing direction and threshold from the plan; leaf closed. Rectangular door in an arched niche? Jib door, covered like the wall? | A leaf in a wall without an opening; arched door; white slab |
| **Front steps** | Steps that lead only to a door belong to the building, storey of the door. Count them; the top one meets the threshold | Ground running through |
| **Stairs** | Count the steps. Which end is up? Straight or winding? Open or closed underneath? Landings have their own height, carpet follows the steps. The opening in the floor ends where the flight arrives | Slab over the flight; carpet that cuts through steps |
| **Railings, parapets** | Open bars or closed parapet? Measure the rhythm of the balusters and the pattern of one full field. Corner posts stand in line with both sides | Thin bars instead of stone; a pattern from another building |
| **Columns, pilasters** | Base, shaft, capital. Does the order continue inside? Free columns turn with the beam or vault above | Outside order repeated on a flat interior wall |

### Rooms

- **Interior walls** stop at the wall or column they meet, with closed ends. They never cross each other or rise through the roof.
- **Floors:** one face per material and room. Measure the module and the width of the border.
- **Ceilings, vaults:** real height. Coffers, or a barrel, groined, ribbed or net vault? Where do the ribs start? Do not use the simplest vault everywhere.
- **Wall linings:** 3 to 6 mm in front of the wall, with the same openings.
- **Furniture** faces the table or the room and stands on the floor, clear of doors and walls.
- **Lamps** hang from the ceiling or are fixed to the wall, the right type per room.
- **Artworks:** for pictures a neutral panel in the right place and size, no copy without rights. For fixed sculpture a simple shape.

## 13. Materials and textures

One material list per building. Packages take from it and add no near-equal versions. For each material:

1. **Recognise it:** stone, plaster, or wood painted like stone? Choose the nearest entry in the [material library](../tools/materials/README.md). It gives the usual colour, gloss, opacity and pattern size.
2. **Compare the colour** with a photo in daylight, beside something white or grey in the *same* photo, never alone. Name the photo.
3. **Measure the pattern.** Count boards, tiles or courses along a known length.

| Topic | Rule |
|---|---|
| **Direction** | Boards, herringbone and borders as in the photo. Stone courses are level, line up at corners and follow the curve of a vault |
| **Variation** | Stones and boards differ in size and tone. No stain or knot that visibly repeats |
| **Continuity** | One pattern runs across neighbouring faces |
| **No visible repeat** | On roofs and other large faces the picture is about 8 m wide, and no tile comes twice in it. Dark, light and mossy tiles are spread evenly, without patches. Check from 50 m away |
| **Joints** | Real width and colour |
| **Age** | The state of the chosen date: patina, worn steps, repairs. Not "as new", no invented dirt |
| **Gloss** | Plaster is matt; polished stone and varnished wood shine a little |
| **Metal** | Gilding, brass and mirrors are set as metal. Old copper, zinc, lead and painted iron are not |
| **Glass** | A body of its own with its own material. Clear, milky or coloured: check in a photo. Milky glass hides what is behind it |
| **Imitation** | Plaster painted as marble looks like marble, but is recorded as plaster |
| **Wall paintings** | Free of rights: a simplified drawing of our own. Otherwise a plain field in the main colour |

**Never** cut textures out of photographs or paint light or shadow into them. Never use one colour for two materials: BIMCraft assigns textures by colour.

## 14. Terrain, plants and surroundings

**Model ground.** A square with its sides along the model axes, fixed before modelling. It holds the whole property and reaches at least 40 m beyond the main building; sides of 160 to 340 m have worked. Everything ends at its edge; a block of earth closes the cut.

| Element | Show | Take it from | Avoid |
|---|---|---|---|
| **Terrain** | One surface with sharp edges at walls, stairs and banks. It may leave the data by 3 cm at the house, 12 cm on the property, 35 cm beyond | National height model, grid 0.5 m | Terrain over steps or inside rooms |
| **Garden stairs** | Counted steps | Photo, survey | A smooth ramp |
| **Garden walls** | Line, top, and the ground on both sides: often higher on one | Survey, laser scan | Gaps to the ground |
| **Paths, streets** | One surface per material; roadway level from kerb to kerb unless measured | Cadastral survey, aerial photo | Parked cars, signs, bins |
| **Lawn, meadow** | Part of the ground with its own material | Aerial photo | Blades of grass |
| **Hedges, beds** | Line or outline, width, height, edging | Dated aerial photo; height from scan or photo | Single small plants |
| **Water** | Rim, flat clear surface, visible bed | Survey, dated photo | Water that follows the terrain |
| **Trees** | Natural shape by species group: trunk, crown, leaves | [Below](#trees) | Balls on sticks |
| **Neighbours** | Plain body with roof, grey by default | Open 3D building data; count on the newest aerial photo | Windows, doors, balconies |

**Ground at walls.** A height grid turns a wall into a slope. Within about 1 m of a wall, carry the height on from the same side. Let the ground run 5 to 10 cm into the wall and cut it out below the building. Ground that you shape yourself is *inferred*.

**Edge of the property.** Property and surroundings share one edge with the same heights. A real step there, such as a wall, stays a step. The edge never cuts through a building.

**Neighbours on the ground.** Check date and height system of the data before you move a house up or down to meet the terrain.

**Historic garden.** First axes, terraces, paths, basins and beds, then the plants. A bed without evidence stays lawn or gravel.

### Trees

- **Proof:** only trees that the newest aerial photo or laser scan shows. Plans often hold trees that are gone.
- **Place:** trunk from the tree register or survey (± 0.5 m), otherwise from the scan (± 1 m). The crown may sit metres beside the trunk.
- **Height:** highest scan point minus ground; below a larger tree, from a photo.
- **Species:** from a register or specialist, otherwise "broadleaf" or "conifer".
- **Wood:** fill holes in the canopy with trees marked *inferred*. Seen from above, crowns cover at least 75 % of the real canopy.
- **Season:** one for the whole model.
- **Clear space:** no leaves in stairs, roofs or walls, nor lower than 2.1 m over a path. Test the crown, not only the trunk.

## 15. What the web viewer needs

Each part needs the right storey, room and role, for example floor or door. All fields and values: [delivery guide](delivery-guide.md#4-storeys-dollhouse-and-walking).

- **Exterior** shows everything; garden and surroundings are grey at first. Judge garden colours with grey switched off.
- **Dollhouse** hides the exterior walls with their windows, doors and cladding, tall furniture along them, the roof and the ceiling over the level one looks into. Interior walls and everything on them always stay. A wall counts as exterior when it has a room on one side and the open air on the other, so room outlines must be complete. Mark everything fixed to an exterior wall as part of the outer shell: linings, curtains, pictures, downpipes. Otherwise it hangs in the air or blocks the view. Mark ceiling parts as ceiling, not as decoration.
- **Floor plan** cuts 1 m above the floor of the storey, so the floor height must be right. Windows with a higher sill do not show.

![The same small house three times. Exterior: everything is shown. Dollhouse: roof, top ceiling, exterior walls and everything fixed to them are hidden, here drawn dashed; floors, interior walls, doors, stairs and furniture stay. Floor plan: cut 1 m above the floor, so a window with a higher sill does not show.](images/views-of-the-web-viewer.svg)
*What each view shows. What is fixed to an exterior wall must disappear with it.*

### Walk

![Section through a house. The visitor is 0.56 m wide and 1.93 m high, sees from 1.65 m and climbs steps of up to 0.32 m. A door leaf with the role decoration lets visitors through, a leaf with the role door stops them. Right: a floor under the whole room. Wrong: a room without a floor, the visitor falls.](images/walking-through-the-model.svg)
*A visitor needs a floor under every room and a way into it.*

| Walk | Rule |
|---|---|
| **Floors** | Every room has one under its whole outline, also closets, lift shafts, landings, attics and closed rooms. Only stair wells and voids stay open. No holes in doorways, window niches and at joints between packages. The upper face points up. A floor that is only hidden in the export is not a floor: model it |
| **Way in** | Every room can be reached on foot from the main entrance, also blank ones. List exceptions with the reason, such as a lift shaft or a loft with a hatch only; for closed rooms this list stays in `work/` |
| **Doors** | The viewer does not open doors. Model the leaf closed with the role `decoration`: visitors walk through it. The role `door` is solid and only for doors that stay shut |
| **Visitor** | 0.56 m wide, 1.93 m high, eye height 1.65 m; ducks to 1.58 m in low places. Check every passage narrower than 0.70 m or lower than 1.70 m |
| **Steps** | Up to 0.32 m each. Higher ones stop the visitor |
| **Furniture** | Solid. Leave the real way free |
| **Railings, parapets** | Solid, never with the role `decoration`. Stair wells and voids have a railing or wall, as in the real building |
| **Edge of the model** | Ground reaches it everywhere; nobody can step into nothing |

**Test** with `walk_check.py`, then walk every storey yourself: a script does not see everything. Never widen a real door or change a real step for the viewer. Note the place instead.

## 16. IFC, files and quantities

**IFC.** A script writes the file, its quality comes from the model. More: [delivery guide](delivery-guide.md#9-ifc).

- **Set the element code** of each family, for example `E15.1` for an interior door. The sheet *Codes* then gives the IFC class, eBKP-H, DIN 276, OmniClass and Uniclass. Never type these by hand.
- **Only real storeys** are exported. Helper levels such as eaves, imported plans and test pieces stay in the native file.
- **Closed bodies.** Walls, slabs and roofs have no gaps in their surface, or their volume cannot be calculated. Openings for doors, windows and stairs are fine.
- **Position.** The place on the map is stored as `IfcMapConversion` with `IfcProjectedCRS`. Some programs ignore it or turn the model the wrong way: check P1 to P3 and map north after import.
- **Test early.** Open the first storey in an IFC viewer: storeys, names, colours, one known length. Before working with a partner, exchange a small test file.

**Files.** Change only the original: the native model (`.bimc`), or the scripts if scripts build it, never the joined file. Then export IFC, `building.glb`, `bim.json`, plans, lists and pictures again. Plans, lists and pictures name the release. An IFC that is read back in is no longer a full model.

- **Save a copy before** joining, importing, renaming, cleaning up or updating the program, and open the copy once. A file saved by a newer version may not open in the old one.
- **Import only what you know:** source, date, scale, coordinate system and right to use it. Library parts of others need a licence that lets us pass them on.
- **One owner per work package.** Others report an error, they do not repair it.
- **Hand over a package** with its number of elements, what is assumed, open questions and check results. Records: [project guide](project-guide.md#7-records).

**Quantities.** Areas, lengths, volumes and counts are calculated by script, never typed. They are **indicative**: good for a first estimate or the first planning of a renovation, not for a tender, contract or bill. The sheet *Attributes* says which element has which quantity.

## 17. Check and accept

| When | Check |
|---|---|
| **After each import** | Scale in both directions, position, storey heights |
| **After each package** | Names, codes, number of windows and doors against the lists |
| **After each join or clean-up** | Same ids and same number of elements per storey as before; no material or type lost |
| **Before a release** | All rows of the sheet *Rules*. Then 20 elements by eye: is the information true, not only filled in? Outside: ground heights against the national height model (rule R44), a view from above beside the aerial photo, every path and stair walked |

The builder checks first, then somebody else. Scripts find what is missing, only people find what is wrong. A check that was not made is listed as not made, never as passed. Give one reviewer only the relations: alignment, corners, routes, repetition. Review rounds: [project guide](project-guide.md#10-checks-and-review-rounds).

### Common mistakes

| Mistake | Check |
|---|---|
| Every piece is its own family | `bim_audit.py` |
| Wrong IFC class or storey; walls and columns through several storeys | `requirements_check.py` |
| Rooms or garden without a floor, rooms without a way in | `walk_check.py`, `door_check.py`; then walk |
| Two faces in one plane: they flicker, areas are wrong. Keep 3 to 6 mm apart inside, 15 mm outside | `join.py shapes` |
| Mouldings or bands across a door or window | `quantities.py`; view of every front and room |
| Plants and carpets in stairs | `plant_check.py` for plants on outdoor stairs; carpets by eye |
| Open slots and missing linings between packages | View from inside and outside |
| Dollhouse blocked, or parts left hanging in it, for example small floor pieces in window niches | All storeys in Dollhouse |
| Pieces that float after their wall has moved; corner posts that do not follow both sides | View from below, from the side and from above |
| Windows out of line between storeys, or too wide | Axis table, plan and a second source |
| One ornament everywhere; wrong or near-equal colours | Pictures side by side, front by front |

**Where the scripts are:** `requirements_check.py`, `walk_check.py` and `ifc_mapping_check.py` in `tools/model-checks/`, `quantities.py` in `tools/model-pipeline/`, the others in the BIMCraft folder of each building ([project guide](project-guide.md#building-with-bimcraft)). Mistakes in the process: [project guide](project-guide.md#14-process-mistakes-to-avoid).

![Six pairs, right and wrong. Windows: the same axis on every storey. Moulding: runs around the corner. Moulding at a door: ends at the surround. Railing: the corner post follows both sides. Lining: 3 to 6 mm in front of the wall, not in the same plane. Stair: reaches the landing, without a gap.](images/common-mistakes.svg)
*Six mistakes that are easy to see and slow to repair.*

## 18. Drawing by hand

The same rules hold for scripts and for drawing with the mouse. **One work package is made in one way only.**

**You need** the start file `start.bimt` and the project workbook (both in [`tools/bimcraft/start/`](../tools/bimcraft/README.md)), the plans, and from the lead, who joins the packages, the source numbers and the position on the map.

**Set up**

- [ ] New project from the start file. Name: `<building>_<package>_<date>.bimc`
- [ ] Storeys and floor heights entered
- [ ] One plan per storey placed, scaled on its longest dimension, checked in the other direction, locked
- [ ] Storeys laid over each other: stairs, chimneys and corners fit

**Draw, storey by storey.** Use only types that begin with the letters of the building.

- [ ] Exterior walls on their outer face, clockwise, otherwise they lie outside the line. Then slabs, then interior walls
- [ ] Openings on the axes of the table; doors, windows, passages
- [ ] Stairs, openings in the floor, railings
- [ ] Floor finish in every room, also under the doors
- [ ] Rooms, with the room id in the field *Number* and "open to visitors" filled in
- [ ] Then roof, ceilings, linings, furniture, garden

**Information:** select a group and fill in source, method and what is assumed. A new type needs a name, and an element code only where the name leaves the kind open.

**Check after every storey**

- [ ] Number of doors and windows as in the lists
- [ ] No source empty
- [ ] Sections through the stair and an exterior wall: no gap, no overlap
- [ ] Every front beside its photo
- [ ] Preview walked through in the web viewer: ask the lead for it

**Hand over** the `.bimc` file, the workbook, the number of elements, and what is assumed or open. No IFC and no web files: the export makes them.

**The lead** then runs `py tools/bimcraft/start_file.py take <building> <file.bimc> <package>`. It gives ids, work set, confidence and tolerance, or stops with a list of what is missing. **Go on in the new file** `<name>_with-ids.bimc`, so that the ids stay.

## 19. Limits of BIMCraft and the web

Seen with BIMCraft 1.0.0-pre.1; check again after an update.

| Limit | What to do |
|---|---|
| About 10,000 triangles per family, over all types | Stay below 9,900; split large families by design |
| 32 pictures per project, 10 of them used by the template, at most 1,024 pixels | Plan the pictures per building; combine small patterns |
| A family with an existing name is merged, not replaced | Use a new name, or delete the old family first, then count again |
| An opening in another work set than its wall is lost on export | Put both in the same set |
| Many arched windows in one wall become rectangles | At most three per wall segment |
| Round bodies always have 32 sides | Build small round pieces with 8 to 24 sides yourself |
| Rooms given to furniture automatically are often wrong | Write the room as an own value |
| IFC export has no textures, GLB export loses them | Textures are added again by colour |
| Tall parts show only on their base level | [Split them](#split-walls-and-columns-at-every-storey), or list all storeys they touch: the web viewer reads this list |
| Each triangle of the ground becomes a closed prism with 8 triangles in the raw export | Count the ground eight times in the budget |
| Pieces of ground lose their colour in the 3D view and in the export | Colour them with view filters and keep these when joining |
| 100 MiB per file on the web | Check after every export |
