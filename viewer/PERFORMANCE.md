# Viewer performance

[← Viewer guide](README.md) · [Delivery guide](../docs/delivery-guide.md)

Budgets, current numbers, the decisions behind the drawing code, and how to measure. Numbers of **1 January 2027**.

## Budgets

Model limits are in the [modelling guide](../docs/modeling-guide.md): 1.2 million triangles for a house with garden, 1.7 million for a large museum or palace, 15 MB for the building file, 120 MiB for unpacked pictures and never above 256 MiB.

No target for frame rate or loading time is set. Useful marks: 8.3 ms per frame is the limit of a 120 Hz display, 16 ms gives 60 frames per second.

## Published files

From `glb-stats.mjs --summary`. MB is 10⁶ bytes. Transfer is the compressed file, textures are the unpacked pictures in graphics memory.

| Building file | Transfer MB | Mesh nodes | Triangles | Geometry MB | Textures MB | Materials |
|---|---:|---:|---:|---:|---:|---:|
| Bundeshaus v030 | 22.6 | 11,213 | 2,394,733 | 72.4 | 214.7 | 358 |
| Château de Prangins v002 | 10.4 | 8,922 | 1,147,984 | 38.6 | 59.6 | 270 |
| Landesmuseum Zürich v003 | 15.0 | 15,565 | 1,683,044 | 44.0 | 131.0 | 252 |
| Landgut Lohn v009 | 15.8 | 5,835 | 757,884 | 29.9 | 243.0 | 323 |
| Römerholz v002 | 12.8 | 6,757 | 703,486 | 26.1 | 237.9 | 237 |
| Villa Maraini v017 | 14.1 | 10,221 | 1,075,060 | 29.8 | 181.0 | 373 |

- **Over the limits:** the Bundeshaus in triangles and file size, Landgut Lohn slightly in file size. All but Prangins are above the 120 MiB wish for pictures; none is above 256 MiB.
- **Surroundings** add 0.1 to 3.1 MB; the largest are those of the Bundeshaus with 205,732 triangles.

## Frame time

`browser-profile.mjs`, one run each: headless Edge 159, Intel Arc Pro 140T (integrated), 1600 × 900 at DPR 1, local server. CPU and GPU are medians per frame. The frame period was 8.3 to 8.4 ms, the limit of the display, wherever it was recorded.

| View | Bundeshaus: CPU / GPU ms | Draw calls | Landgut Lohn: CPU / GPU ms | Draw calls |
|---|---:|---:|---:|---:|
| Exterior | 5.2 / 6.0 | 473 | 5.1 / 5.2 | 360 |
| Exterior with shadows | 7.1 / 6.5 | 471 | 3.9 / 4.7 | 335 |
| Dollhouse | 2.1 / 3.3 | 192 | 2.8 / 1.3 | 132 |
| Floor plan | 4.0 / 4.5 | 779 | 4.7 / 2.8 | 440 |
| One level | 1.5 / 3.2 | 154 | 2.1 / 2.4 | 134 |
| Walk | 5.2 / 5.3 | 405 | 3.2 / 4.3 | 275 |

| Loading and memory | Bundeshaus | Landgut Lohn |
|---|---:|---:|
| First frame | 2.75 s | 4.6 s (computer probably busy) |
| Longest task | 0.44 s | 0.85 s |
| Preparing Walk, in a worker | 3.7 s | 0.55 s |
| Page memory, at rest / peak | 432 / 881 MB | 262 / 618 MB |
| GPU process | 1,082 MB | 987 MB |

In the Bundeshaus no shader program was compiled inside the first frame. The Floor plan button took 22 ms. Switching Shadows on took 45 ms, and the first frame with shadows 62 ms. At rest nothing is drawn.

**Emulated phone** (390 × 844, CPU slowed, older `bundeshaus-v028`): first frame 11 to 13 s; CPU 26 ms in Exterior, 9 ms in Dollhouse, 28 ms in Floor plan, 15 ms in Walk. Emulation slows only the CPU, so this says nothing about the GPU of a phone.

## Decisions that still hold

Keep these when you change the viewer; each one removed a measured cost.

| Decision | Why | Code |
|---|---|---|
| Static meshes are merged into chunks per material; heavy repeats are instanced | Fewer draw calls: thousands became hundreds | [render-merge.js](js/render-merge.js), [render-instances.js](js/render-instances.js) |
| Materials that differ only in base colour share one; the colour lies in the vertices | Fewer chunks and state changes | [render-merge.js](js/render-merge.js) |
| No change of shader program within a frame: instances draw with their own copies of a material, glass in a single pass | Switching variants costs CPU time in every frame | [render-instances.js](js/render-instances.js), [glass.js](js/glass.js) |
| Glass without refraction | Refraction draws the whole scene a second time | [glass.js](js/glass.js) |
| Cut planes only while Floor plan is shown | A shader that can clip slows down every view | [plan-cut.js](js/plan-cut.js) |
| Variants for Floor plan and shadows compile in the background | Before, the switch froze the page for 1 to 2 s | [shader-warmup.js](js/shader-warmup.js) |
| Opaque surfaces are drawn nearest first, except in Floor plan | Hidden surfaces are not shaded | [render-merge.js](js/render-merge.js) |
| One visibility pass per change, with remembered answers | Before, each change ran the rules twice | [visibility-rules.js](js/visibility-rules.js) |
| Model downloads start before the sky is built | The sky blocks the page for a few hundred ms | [main.js](js/main.js) |
| Pictures and chunk data are released after the upload | Less page memory; a lost WebGL context needs a reload | [render-merge.js](js/render-merge.js), [main.js](js/main.js) |

`renderer.compileAsync` takes the number of cut planes from the last draw, not from the material. Use `compileScene` of `shader-warmup.js` instead.

### LOD decision

**No levels of detail for now.** In a test on `bundeshaus-v028`, a third of the triangles lowered the GPU time in Exterior from 6.1 to 3.3 ms. That is the most one can gain, and both values fit into 8.3 ms. The price would be one more export step, a second set of indices and visible switching.

Nearly all GPU time is geometry, not pixels. A weak GPU would therefore gain from levels of detail, not from a lower resolution. **Think again when a real phone or an older laptop needs more than about 16 ms of GPU time in Exterior.** The way: simplified indices over the same vertices, made with meshoptimizer, chosen per chunk by distance. The source meshes for picking, Walk and Floor plan stay exact.

### Tried and dropped

| Idea | Result |
|---|---|
| Smaller chunks | Walk: 0.7 to 1.0 ms less GPU, 1.1 to 1.9 ms more CPU |
| `BatchedMesh` per material | Slower on the GPU than merged chunks |
| 16-bit normals, no antialiasing, single-sided materials | No clear gain |
| Lower resolution while moving | The time is geometry, not pixels |
| KTX2 or smaller pictures for phones | Not built: needs a real phone to judge and an encoder |
| Parsing in a worker | Little to gain |

## Open

- Real phones and Safari are untested.
- The first click on an element compiles four highlight programs, about 80 ms once.
- Memory has a high peak while loading.

## How to measure

Start `python tools/serve.py --port 8047` in the repository root, then run the scripts from there. They only read, need Node.js 24 and no packages, and start a headless Edge or Chrome where a browser is needed.

| Script | Answers |
|---|---|
| `node viewer/perf/glb-stats.mjs --summary` | What is in the published files: size, triangles, pictures, materials |
| `node viewer/perf/browser-profile.mjs --building <id>` | Loading, frame time in every view, draw calls, memory. `--mobile` emulates a phone |
| `node viewer/perf/compare-frames.mjs --variant "a=URL" --variant "b=URL"` | Which of two set-ups is faster, measured in turn in one browser |
| `node viewer/perf/compare-views.mjs --building <id> --out <folder>` | Whether a change keeps the picture: screenshots and share of changed pixels |
| `node --expose-gc viewer/perf/load-profile.mjs <id>` | Time of the loading code without a browser |
| `node viewer/perf/run-page.mjs "http://127.0.0.1:8047/viewer/perf/batching-benchmark.html?building=<id>"` | Ways of batching, compared |

The head of each script lists its options.

- Repeat and compare medians. Runs differ by about 15 %; a busy computer makes more difference than most code changes.
- Compare the same camera, size, DPR, light and surroundings. Name the version of the model, browser and graphics chip.
- Use `compare-frames.mjs` for a decision, not two separate runs.
- Check the picture with `compare-views.mjs` after every change of the drawing code.
