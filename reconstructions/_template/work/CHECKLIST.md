# Checklist

One page to work along. Commands: [Start a new building](../../../docs/start-a-building.md). Rules: [modelling guide](../../../docs/modeling-guide.md); the words in *italics* are the titles of its sections. Tick a box only when you have seen the result.

**Before the first script**

- [ ] The example house runs through steps 4 to 6 without a change
- [ ] Uses, scope and date to show are written in [AGENTS.md](AGENTS.md)
- [ ] Every file is registered, with rights, a number `XX-S001`, and public or not public
- [ ] List of what nobody has seen: rooms, fronts, sides of the roof
- [ ] Every main dimension has two sources; differences above 5 cm are written down

**Decide, then write into `SPEC.md` and `house.py`**

- [ ] *Position on the map:* corner P1 = (10, 10, 0), x along the main front, z = 0 on the ground floor; two more corners from the survey; the height with its own source
- [ ] *Terrain, plants and surroundings:* the ground reaches at least 40 m beyond the house on every side
- [ ] *Storeys and rooms:* code, number, name, original name and floor height of every storey
- [ ] Rooms: id, name, original name, open to visitors; what is shown of closed rooms in `build/rooms_en.csv`
- [ ] No room is missing: rooms and walls fill the whole storey
- [ ] Window axes; lists of doors, windows and ornaments, with their photograph
- [ ] *Materials and textures:* id of the library, one colour each, with its photograph
- [ ] *Structure of the model:* packages, one owner for each joint, triangles per package

**For every element**

- [ ] Element word first, size in the type, no place in the name
- [ ] Id after the pattern; new ones at the end of the list
- [ ] Source, method, confidence, tolerance, what is assumed
- [ ] Walls and columns end at every storey; doors name both rooms

**For every storey**

- [ ] Every room has a floor under its whole outline, a ceiling and a door
- [ ] There is floor in every doorway and window niche
- [ ] The stair reaches both floors; its opening ends where the flight arrives; railings on the open sides
- [ ] Closed rooms: one neutral colour, empty, "Not public", a door that opens
- [ ] Nothing about security in shape, name or note

**Before you show it**

- [ ] 0 warnings in each package; `join.py shapes`, `door_check.py`, `plant_check.py` and `bim_audit.py` are clean
- [ ] The release command says PASS, no `NO`, every `warn` is explained
- [ ] `walk_check.py`: a floor under every room and a way to it
- [ ] Every front beside its photograph
- [ ] Exterior, Dollhouse, Floor plan and Walk looked at, on every storey
- [ ] [LOG.md](LOG.md) and [project.json](project.json) are up to date, open questions are written down
