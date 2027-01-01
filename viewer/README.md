# Viewer guide

[← All documents](../docs/README.md) · [Live app](https://bbl-dres.github.io/reconstruction/)

The shared 3D viewer for all buildings: how to use it, test it and change it. It is plain JavaScript with Three.js: no build step, no installation, no server program. What a building must deliver to be shown is in the [delivery guide](../docs/delivery-guide.md); speed measurements are in [viewer/PERFORMANCE.md](PERFORMANCE.md).

The models are experimental reconstructions made by an AI from drawings, photographs and open data. None is a survey.

## Contents

- [Using the viewer](#using-the-viewer): start, navigation, light, sharing, troubleshooting
- [Development](#development): where the code is, tests, performance evidence
- [Runtime](#runtime): loading, drawing, the link of a shared view
- [Design and layout](#design-and-layout): design values, languages, screen sizes, accessibility

## Using the viewer

### Start locally

```sh
python tools/serve.py --building bundeshaus
```

Open the printed address, for example [localhost:8000/reconstructions/bundeshaus/](http://localhost:8000/reconstructions/bundeshaus/); the gallery is at [localhost:8000](http://localhost:8000/). Use `--port 8001` for another port; on Windows `.\tools\serve.ps1 -Building bundeshaus` also works. The server binds to localhost, never serves `work/`, `tools/`, `tests/` or dot folders, and negotiates precompressed model delivery. A generic static server works but may transfer larger files; `file://` cannot load the modules or models.

All runtime dependencies are in the repository: edit and refresh.

### Browser and hosting

The viewer needs WebGL 2, ES modules and import maps, fetch streams and native dialogs; walking collision uses a worker. There is no WebGL 1 fallback. Explicit gzip assets need `DecompressionStream('gzip')` when hosting delivers the raw compressed bytes. Check actual capabilities and failures rather than a browser brand.

Serve the building folder with `index.html`, `public/` and their relative paths, and keep JavaScript responses as JavaScript, not an HTML error page. Deploy the catalog only after the files it references. An old tab can keep an earlier module graph after a deployment.

Walk and Fly look by dragging, so they never need pointer lock. Clipboard access has a selectable-link fallback. Storage failures do not stop viewing but lose saved preferences. WebGL context loss shows a reload error; the scene is not restored automatically.

### Navigate and inspect

Without a shared view the page opens in **Exterior** with all levels of the published version, surroundings on in muted grey and Sun & sky off; stored preferences and URL values take precedence.

Layout: model tree and places floating at the top left; Lighting and Surroundings centred at the top; GitHub, All reconstructions, language, Help and More at the top right; Home and zoom at the right edge; the view dock at the bottom centre; the navigation switch at the bottom right. The interface shows no counts or statistics.

The dock chooses what the scene shows; the navigation switch chooses how you move.

| View | Shows |
|---|---|
| Exterior | The full building and its surroundings. |
| Dollhouse | The interior from outside, with enclosure, attached lining, roofs and ceilings hidden. The surroundings file is hidden too, as in Floor plan, and returns with Exterior. |
| Floor plan | Orthographic top view of one level, cut 1 m above its floor. Standing objects are drawn whole; what hangs above the cut is cut away. Choose the level in the model tree; drag to pan, scroll or pinch to zoom. |

| Navigation | Controls |
|---|---|
| Orbit | Drag to orbit, right-drag to pan, scroll or pinch to zoom. |
| Fly | Starts from the current camera without collisions. WASD or arrows move, drag looks, E rises, Q descends, Shift speeds up. |
| Walk | Starts where the camera is, at eye level with collisions: from a raised view it drops onto the first surface below (a floor or the terrain); with nothing below it keeps flying. WASD or arrows move, drag looks, Shift speeds up, Space jumps; the visitor ducks where the head is blocked. Touch screens add a direction pad. Who falls through a hole in a floor is put back on the last safe place, and the console names the hole. This is a safety net: close the hole in the model ([walk test](../tools/model-checks/README.md#walk-test)). |

Fly and Walk use an eye-level lens (about 90° across on landscape screens, held between 60° and 80° vertically); Orbit keeps 45°. Switching keeps position and gaze. Fly and Walk keep the Exterior or Dollhouse visibility they started from; Floor plan returns to Orbit. Phones offer Orbit and Walk only. Clicking or tapping inspects in every mode; dragging looks around. **Home** and **Zoom to** return Fly and Walk to Orbit before framing. **Zoom in** and **Zoom out** move closer in Orbit and Floor plan and narrow the lens (up to four times) in Fly and Walk.

Exterior and Dollhouse share a camera; Floor plan keeps the focus and returns to the previous perspective. With the canvas focused, arrows rotate (pan in Floor plan), Shift + arrows pan, + / − zoom, R fits the building (only in Orbit and Floor plan, because it sits beside E), H or ? opens Help, and Escape closes a dropdown or the callout.

**Model** lists the version's levels top to bottom, then categories, types and elements. With a BIM registry, elements are whole products on their primary storey; components without a product follow their height to the nearest level as *Other components*. Without a registry, each mesh is an element grouped by its exported category and type. Choosing a level filters every view to it; choosing it again shows all levels. Rows offer **Zoom to**, **Isolate** and **Show or hide**; **Show all** clears both. Hiding is a viewing aid: collisions and shared links ignore it. **Filter** matches every word against an element's path. Long lists show 50 rows at a time. **Places** lists saved views and points of interest.

Clicking an element highlights it and opens a callout with category, level, type, room and IFC class: **Zoom to**, **Hide**, **In tree**, and **Properties & sources** with the remaining properties, inferred values with their confidence and each evidence text once. Hits behind cut planes are ignored; empty space, the close button or Escape clears the selection. Context buildings are not inspectable.

Only the latest version is published: the catalog lists it alone and retired versions stay in the building's gitignored `work/archive/models/`. A link naming a retired version opens the published one with a notice, keeping its camera, mode and compatible floor. A URL pins a version label, not immutable bytes.

### Surroundings, lighting and quality

Building and surroundings download together behind one loading card; if the surroundings fail, the building opens alone and the surroundings get their own retry. A link that turns surroundings off or opens Floor plan loads the building first. The **Surroundings** dropdown has **Show surroundings** and **Grey**, both on by default and remembered locally. Grey covers everything whose `viewer_model_scope` is `site` or `surroundings`, trees included, whether it comes in the surroundings file or in the building file, so every building opens the same way. Hiding surroundings does not unload them; open with `?surroundings=0` to skip the download on a constrained device.

**Lighting** opens the daylight dropdown: **Sun & sky** reveals date, hour, sunrise and sunset and **Now**; **Shadows** (off by default), **Brightness** and **Reset lighting** are always available. The default studio lighting ([lighting.js](js/lighting.js)) is a warm key sun, by default from the model's south-east at 42°, and a prefiltered outdoor sky, tuned to read as a sunny day without shadow maps. A building with `studioSun` in its `building.json` (a day and a local clock time) is lit from where the sun really stands there and then; choose a time that lights its main front, with the sun at about 35–45°. Daylight uses the same light budget, so toggling keeps exposure. Times are local times of the site (time zone in the catalog), with daylight saving. The sun preview is qualitative, not daylight or energy analysis.

**More → Rendering quality** caps drawing-buffer resolution, the shadow map and the transmission buffer. The effective DPR is the lowest of device DPR, preset cap and pixel budget ([renderBudget](js/view-layout.js)):

| Preset | Pixel budget | DPR cap | Shadow-map side | Transmission scale |
|---|---:|---:|---:|---:|
| Automatic, touch-first | 3 million | 1.25 | 1024 | 0.5 |
| Automatic, other devices | 5 million | 1.5 | 2048 | 1 |
| Lower power | 2 million | 1 | 1024 | 0.5 |
| Higher detail | 8 million | 2 | 2048 | 1 |

Presets reduce render-target cost, not download size or geometry. Automatic is an input-device heuristic, not a GPU benchmark.

### Share a view and troubleshoot

**More → Copy view link** captures version, mode, floor, camera, zoom and surroundings ([Shared view URL](#shared-view-url)); lighting, time and selection are not shared. A localhost link points to the recipient's own machine.

After a deployment, a missing module or Meshopt decoder usually means an old page: refresh fully or open a new window. Sun & sky needs a valid geographic reference for the version. For a report, include the URL, browser and OS, viewport and DPR, quality, surroundings and daylight state, the first console error and the failed request.

## Development

### Repository map

| Location | Purpose |
|---|---|
| [viewer/shell.html](shell.html) | Shared interface markup; `{{name}}`, `{{place}}`, `{{about}}` and `{{links}}` are filled from the building configuration |
| [viewer/js/boot.js](js/boot.js) | Loads `public/building.json` and the shell, then starts `main.js` |
| [viewer/css](css) | Design tokens and component styles |
| [viewer/js](js) | Scene, loading, navigation, lighting, inspection and walking |
| [viewer/js/policy-default.js](js/policy-default.js) | Default cutaway, floor and walking policy for buildings authored to the [model contract](../docs/delivery-guide.md#3-object-properties) |
| [viewer/js/lighting.js](js/lighting.js) | Shared studio lighting and the daylight light budget |
| [viewer/vendor](vendor) | Pinned Three.js, SunCalc and Meshopt runtime |
| `reconstructions/<id>/index.html` | Thin entry page: stylesheets, import map (including `building-policy`) and `boot.js` |
| `reconstructions/<id>/public/` | `building.json`, `about.html`, `models/` and `profiles/` (older Blender importer only). `policy/` of the Bundeshaus is its former policy, used by the tests |
| [tools/model-pipeline](../tools/model-pipeline) | Compression, BIM registry, IFC export with the [information requirements](../docs/information-requirements.xlsx), Blender conversion, audit and vendoring |
| [tools/model-checks](../tools/model-checks) | Checks of models, attributes and IFC content |
| [tools/revit/export](../tools/revit/export) | Revit export chain to GLB, `bim.json` and `viewer.json` |
| [tools/serve.py](../tools/serve.py) | Local server for the gallery and all viewers |
| [tests](../tests) | Runtime and asset-pipeline regression checks |

Three.js is pinned to 0.185.1. The vendoring scripts (`vendor_three.py`, `vendor_suncalc.py`, `vendor_meshoptimizer.py`) refresh pinned dependencies and verify integrity; runtime loading never depends on a CDN.

### Tests

Needs Node.js 24, Python 3.11 or later and `python -m pip install -r tools/model-pipeline/requirements-bim.txt`; the walk test also needs scipy. Run from the repository root; for runtime or pipeline changes, the full suite is:

```powershell
node --test --test-concurrency=4 tests/*.test.mjs
python tests/import_versions_test.py
python tests/serve_test.py
python tests/bim_test.py
python tests/docs_test.py
python tests/requirements_test.py
python tests/materials_test.py
python tests/bimcraft_kit_test.py
python tests/walk_check_test.py
```

The Bundeshaus geometry tests read the archived versions from `reconstructions/bundeshaus/work/archive/models/` and are skipped without it. Most tests resolve `building-policy` to the former policy of the Bundeshaus, because they use its archived versions. Browser checks remain necessary for WebGL textures, native date and time pickers and touch devices. After an import, check the building and context pair, all modes, key spaces, inspection and daylight.

### Performance evidence

Record the app revision, model hash, full camera URL, viewport, device and effective DPR, quality, lighting, surroundings, and browser, OS and hardware; the URL alone omits lighting and quality.

| Check | Evidence to record |
|---|---|
| Cold and warm load | Cache state, transfer bytes, time to usable building and to ready context separately; loading, failure and retry states |
| Repeat navigation | Exterior → Dollhouse → Plan → return, floor changes, selection and context toggles; retained focus, no stale geometry |
| Rendering cost | Same camera and lighting with and without `instances=0`; shadow refresh versus cached shadows; idle stop and background-tab pause |
| Movement and input | Walk and Fly start at once and switch in place, walls and stairs, keys released on blur; keyboard and touch tested separately |
| Fidelity | Studio and daylight, glass, texture colour and detail, section visibility and clipped picking against the same frozen views |
| Devices | Actual phones, tablets and laptops where available; memory and context-loss symptoms, browser zoom, orientation changes. Emulation is not device acceptance |

Report median and tail times over repeated runs. `renderer.info` counts allocations and submissions, not memory; the About timer measures CPU submission, not GPU time. Budgets, current numbers and scripts are in [PERFORMANCE.md](PERFORMANCE.md).

## Runtime

### Loading and rendering

- Fetch, decompression and preparation respond to cancellation; parsing and shader compilation already running finish first and late assets are disposed. Version changes navigate the page. See [asset-loader.js](js/asset-loader.js) and [main.js](js/main.js).
- Rendering runs on demand and sleeps at rest; background tabs pause. Collision is prepared into a BVH in a worker. Surroundings meshes with `viewer_role: terrain` get their own collision world, joined to the building's for walking, with triangles turned to face up; neighbouring buildings have no collision.
- Floor compatibility and walking surfaces come from the building policy: [policy-default.js](js/policy-default.js) for all published buildings. The import map of a building page can name another one.
- Surroundings compile their shaders before they appear; a context failure has its own cleanup and retry.
- Shadows need both Sun & sky and Shadows; maps refresh only when light, visibility or coverage change.
- Glass is drawn as ordinary transparent glass ([glass.js](js/glass.js)): glTF transmission is converted on load, with no refraction pass. Clear panes are about 25 % opaque with a tint of their colour, frosted glass up to 60 %, photographic glass at least 70 %.
- Materials carry Floor plan's cut planes only while it is shown, because a shader that can clip slows down every view ([plan-cut.js](js/plan-cut.js)). Its shader variants, like those for shadows, are compiled in the background ([shader-warmup.js](js/shader-warmup.js)); visibility rules run once per mode or level change ([visibility-rules.js](js/visibility-rules.js)).
- Opaque surfaces are drawn nearest first, so hidden ones are not shaded. Floor plan instead keeps the order of the materials, which decides between surfaces in one plane.
- Decoded images are closed once they are uploaded; a lost WebGL context therefore needs a page reload, which the error card offers.
- Source assets own their geometry, materials and textures; page exit disposes them while keeping back/forward-cache pages. Selection overlays a tint and edges without touching shared materials or batches.

Output is sRGB with Khronos PBR Neutral tone mapping at exposure 1, which keeps base colours and saturation up to its highlight shoulder. This assumes physically plausible [base colours](../docs/delivery-guide.md#base-colours); the viewer does not rescale albedo.

### Static batching

[model-primitives.js](js/model-primitives.js) normalizes compatible opaque glTF primitives into one mesh with material groups and the parent's BIM identity. [render-merge.js](js/render-merge.js) then prepares what is drawn, separately from these source meshes:

- **Merged chunks:** static meshes are copied into shared buffers in world coordinates, one chunk per material, up to 65,535 vertices and about 48 m. Materials that differ only in their base colour share a chunk; the colour moves into the vertices. Blended glass gets chunks of up to 16 m, for back-to-front sorting.
- **Instances:** repeated geometry whose copies would add 6,000 vertices or more is drawn with [render-instances.js](js/render-instances.js).
- **Ordinary meshes:** glass that writes depth, skinned, morphed and other special meshes draw themselves.

The source meshes keep their IDs, hierarchy and metadata and remain the authority for picking, collisions and highlights. They are on layer 1 and not in the drawn scene. Hiding, levels and cutaways choose index ranges of the chunks; changes to source visibility or materials require `sync()`. Source transforms must not change after loading.

There is no level-of-detail step: see [the measurements](PERFORMANCE.md#lod-decision).

For comparisons, add `stats=1` and open **Help → About this model** for draw calls, triangles, CPU submission time and DPR; `instances=0` draws every mesh on its own at the same camera.

### Shared view URL

Coordinates are local glTF metres, Y up. Unrelated query parameters and the hash are preserved.

| Parameter | Meaning |
|---|---|
| `version` | Catalog ID, for example `bundeshaus-v030`; omitted means the published version. A retired version opens the published one with a notice. |
| `view` | `3d` (Exterior), `dollhouse`, `floorplan`, `walk`, `fly`; `orbit` and `plan` are accepted aliases. |
| `floor` | `all` or a level ID of that version's catalog entry; Floor plan requires one level and opens on `planLevel` from `building.json` where that version has it, else `principal`, else the first level. |
| `pos`, `target` | Camera and look target X,Y,Z, each component within ±10,000 m, at least 0.01 m apart. |
| `zoom` | Plan: 0.4–12; perspective: 0.05–20. Invalid values use 1. Walk always opens with its eye-level lens. |
| `height` | Unzoomed orthographic vertical span, 0.01–20,000 m; required for an explicit Floor plan camera. |
| `orbit` | Previous perspective offset direction, used when Floor plan returns to 3D. |
| `surroundings`, `muted` | `1` on, `0` off; shared values override defaults without changing stored preferences. |

The address updates with `replaceState` about three times a second; Copy view link flushes at once. Coordinates round to five decimals, invalid values fall back safely, and explicit URL cameras win over session state. Walk links never start movement. [view-url.js](js/view-url.js) is the parser. Bookmark cameras in `viewer.json` follow their [own contract](../docs/delivery-guide.md#6-viewerjson).

## Design and layout

### Tokens

[shell.html](shell.html) holds the markup; each building page loads [token.css](css/token.css), [app-tools.css](css/app-tools.css), then [main.css](css/main.css). Tokens own palette, typography, spacing, radii, shadows, motion, control sizes, component widths and outer margins; component CSS owns layout, states and media queries. app-tools.css holds what every page shares: the top bar with its toolbar, dropdowns and help panel. The gallery loads it too and the splat viewers inline it (`make_viewer.py`), so change the toolbar there, not per page. [interface.js](js/interface.js) owns tabs, dropdowns and sidebar state; [model-tree.js](js/model-tree.js) builds the tree without the DOM.

Use semantic tokens such as `--color-text-muted`, `--color-surface-raised` and `--shadow-panel`, not one-off values. Neutral selected states mark navigation, warm accents daylight and inferred evidence, blue outlines keyboard focus, and `--color-selection` (cyan) the scene highlight. System font and rem typography; 4 px spacing steps; floating controls 40–44 px, phone dock buttons 52 px, tree rows 44 px, walking targets at least 48 px; 16 px text in touch inputs. `--viewport-*`, `--dropdown-*`, `--depth` and `--arrow-y` are runtime values, not theme tokens.

### Languages

[viewer/data/i18n.json](data/i18n.json) holds every interface string by key in English (the default), German, French and Italian; the language menu switches them at once and the choice is remembered locally. Model content stays as authored: element, room and level names, saved places, the about page and **Properties & sources**. German uses Swiss spelling (ss, never ß).

In [shell.html](shell.html), `data-i18n="key"` sets an element's text, `data-i18n-attr="aria-label:key title:key"` sets attributes, and `data-i18n-html` is reserved for the keyboard help's `<kbd>` markup. Code uses `t('key', { name })` from [i18n.js](js/i18n.js) and `formatNumber` for numbers. Add each new key to all four languages: [tests/i18n.test.mjs](../tests/i18n.test.mjs) fails on a missing, unused or untranslated key, mismatched placeholders, or ß.

The gallery and the splat viewers have the same language menu with their own tables: [gallery/data/i18n.json](../gallery/data/i18n.json) and the splat overlay's `i18n.json` in the von Wattenwyl-Haus work folder. All pages remember the choice under the same key. Gallery entries in [reconstructions.json](../gallery/data/reconstructions.json) carry their own `translations`, checked by the same test.

### Responsive layout and accessibility

| Layout | Sidebar | Edge margin | Bottom gap |
|---|---|---:|---:|
| Desktop, at least 1100 px wide | Floats at the top left up to the dock; collapses to its header | 24 px | 28 px |
| Large desktop, at least 1800 × 900 | Floating, 320 px | 32 px | 32 px |
| 761–1099 px wide | Floating; starts collapsed | 24 px | 28 px |
| Phone landscape, 761–1099 px wide and at most 500 px high | Floating; starts collapsed | 16 px | 16 px |
| Phone, at most 760 px wide | Bottom sheet, collapsed to "Model · level" | 20 px | 20 px |

Margins add safe-area insets. Below a 780 px stage the dock keeps only icons; dropdowns use the available height like a sheet on small screens; the inspector callout stays between the toolbar and the dock. On phones the toolbars are icon-only, Help, GitHub and All reconstructions move into More, and Floor plan's cut slider floats above the dock. In Walk and Fly on touch screens the direction pad sits at the bottom left and Jump, Rise and Descend replace the navigation hint.

Dropdowns are native popovers that return focus to their trigger. The tree is a single Tab stop with arrow-key movement; tabs support arrows, Home and End. Reduced motion disables UI transitions and camera damping. Acceptance also includes browser zoom, keyboard-only use, a screen-reader pass and reflow at 320 CSS pixels ([W3C reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)); these are requirements, not a WCAG conformance claim. The current layout has been checked in a headless browser at 1440 × 900, 1280 × 800, 1024 × 768, 844 × 390 and 390 × 844, not on physical devices.

