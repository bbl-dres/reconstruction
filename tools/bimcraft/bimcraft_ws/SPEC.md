# Specification: Example House

The example is invented. Replace every row; name the source of each number or write "inferred".

| Point | Value | Source, method |
|---|---|---|
| Frame | x along the south front, y north into the house, z up, metres | docs/modeling-guide.md, "Position on the map" |
| Origin P0 | 10 m left and 10 m in front of the south-west outer corner P1, so P1 = (10, 10, 0); z = 0 is the finished ground floor at the entrance | rule |
| Position, height, rotation | `GEOREF` in `house.py` | none, invented |
| Reference points | P1, P2 set the frame, P3 tests it: `REFERENCE_POINTS` in `house.py` | XX-S002 |
| Square of ground | x -30 to 60, y -30 to 58: 40 m beyond the house on every side | rule |
| Outer walls, inner walls | 0.40, 0.15; one piece per storey | XX-S001 |
| Floor between the storeys | 0.30 in all: floor finish, slab 0.27, ceiling finish | difference of the levels; layers inferred |
| Triangle budget | 50 000 | small house |

| Storey code | Name | Original name | Level number | Finished floor | Clear height |
|---|---|---|---|---|---|
| `01` | First floor | not known | 01 | +3.00 | 2.70 |
| `00` | Ground floor | not known | 00 | 0.00 | 2.70 |
| `site` | Grounds | n/a | n/a | -0.45 | n/a |

Helper level, no storey: `roof`, the eaves at +5.80. The ridge lies at +7.90 (XX-S001, section).

| Room id | Name | Open to visitors | Contents | Public source |
|---|---|---|---|---|
| `mai-00-001` to `mai-00-003` | Hall, Kitchen, Living room | yes | as in the source | n/a |
| `mai-01-001` | Landing | yes | as in the source | n/a |
| `mai-01-002` | Not public | no | blank: outline from the plan | none |
| `mai-01-003` | Not public | no | estimated: no data | none |

Rooms that are not open also stand in `work/build/rooms_en.csv`.

| Package | Owns | Joint with others |
|---|---|---|
| `building` | walls, slabs, openings, stairs, front steps, roof, finishes, rooms | base slab carries the walls; walls begin 15 mm below the finished floor; front steps meet the threshold and stand 10 cm in the ground |
| `site` | ground, block of earth | runs 8 cm into the base slab; the block of earth closes the cut edge |
| `points` | origin and reference points | none; not exported to the web |

Not known: materials of the floors, thickness of the base slab, railing at the stair opening, way into the kitchen and into `mai-01-002`, everything about `mai-01-003`. Modelled as placeholder or inferred.
