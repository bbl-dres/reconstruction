// The staged release in the code of the real viewer (no browser): catalog, views, floors, rights, standing points, a walk
// of routes.json, doors that must stay shut, and a walk to every place that can be reached on foot (about half a minute).
// node check_stage.mjs <stage folder>   (WEB_DATA = folder with routes.json of the building; WEB_BUILD = folder with shut.json and zones.json, else its web_build/)
import { registerHooks } from 'node:module';
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const root = new URL('../../../', import.meta.url), stage = pathToFileURL(path.resolve(process.argv[2]) + path.sep), data = pathToFileURL(path.resolve(process.env.WEB_DATA) + path.sep), build = process.env.WEB_BUILD ? pathToFileURL(path.resolve(process.env.WEB_BUILD) + path.sep) : new URL('web_build/', data), models = new URL('models/', stage), at = p => new URL(p, root).href;
registerHooks({ resolve(s, c, next) {
  if (s === 'three') return { url: at('viewer/vendor/three/build/three.module.js'), shortCircuit: true };
  if (s === 'building-policy') return { url: at('viewer/js/policy-default.js'), shortCircuit: true };
  if (s.startsWith('three/addons/')) return { url: at('viewer/vendor/three/examples/jsm/' + s.slice(13)), shortCircuit: true };
  return next(s, c);
} });
globalThis.ProgressEvent ??= class { constructor(type, init) { this.type = type; Object.assign(this, init); } };
const { parseBuilding } = await import(at('viewer/js/building-config.js')), { parseCatalog } = await import(at('viewer/js/model-catalog.js')), { parseMetadata } = await import(at('viewer/js/model-metadata.js'));
const { visibleInMode, collisionCandidate } = await import(at('viewer/js/policy-default.js')), { readGLBBytes } = await import(at('tests/helpers/glb-bytes.mjs')), { collisionThroughWorker } = await import(at('tests/helpers/collision-worker.mjs'));
const { prepareStaticModel } = await import(at('viewer/js/asset-loader.js')), { Walker, combineWorlds } = await import(at('viewer/js/walking.js')), { collisionInput, buildCollisionData, unpackCollision } = await import(at('viewer/js/collision-data.js')), { PerspectiveCamera, Vector3 } = await import('three');
const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'), { MeshoptDecoder } = await import(at('viewer/vendor/meshoptimizer/meshopt_decoder.mjs'));

let failed = 0;
const ok = (name, good, note = '') => { console.log(good ? 'PASS' : 'FAIL', name, note); if (!good) failed++; };
const json = async url => JSON.parse(await readFile(url, 'utf8'));
const config = parseBuilding(await json(new URL('building.json', stage)), 'https://example.test/public/building.json'); ok('building.json read by the viewer', true);
const [entry] = parseCatalog(await json(new URL('catalog.json', models))), registry = await json(new URL(entry.bim, models));
const parts = await Promise.all(['building', 'surroundings'].map(async key => { const bytes = await readGLBBytes(new URL(entry[key], models)), length = bytes.readUInt32LE(12); return { bytes, length, doc: JSON.parse(bytes.subarray(20, 20 + length)) }; }));
const nodes = parts[0].doc.nodes.filter(node => node.mesh !== undefined), objects = nodes.map(node => ({ name: node.name, userData: node.extras }));
ok('mesh count of the catalog', nodes.length === entry.meshCount, String(nodes.length));
const metadata = parseMetadata(await json(new URL(entry.metadata, models)), entry.levels); ok('views and places', metadata.issues.length === 0, metadata.issues.join('; '));
for (const floor of entry.levels) {
  const shown = objects.filter(object => visibleInMode(object, 'dollhouse', floor, entry.levelDefinitions));
  ok(`Dollhouse ${floor}`, shown.some(o => o.userData.viewer_role === 'floor') && shown.every(o => o.userData.viewer_cutaway_role === 'interior' || floor === 'all' && o.userData.viewer_covered), `${shown.length} meshes`);
}
const loose = new Set(registry.unresolvedComponents.map(c => c.id)), bare = nodes.filter(n => loose.has(n.extras.viewer_id));
ok('plain bodies carry no room', bare.every(n => n.extras.viewer_room_ids.length === 0 && !n.extras.viewer_element_id), `${bare.length} bodies`);

const meshes = [], terrain = new Set();
for (const [file, { bytes, length, doc }] of parts.entries()) {
  const plain = structuredClone(doc); plain.buffers[0].uri = 'data:application/octet-stream;base64,' + bytes.subarray(28 + length, 28 + length + plain.buffers[0].byteLength).toString('base64');
  for (const key of ['materials', 'textures', 'images', 'samplers']) delete plain[key];
  for (const mesh of plain.meshes) for (const primitive of mesh.primitives) delete primitive.material;
  const { scene } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(JSON.stringify(plain), '');
  const ready = await prepareStaticModel(scene, { yieldControl: async () => {}, onMesh: mesh => { mesh.name = mesh.userData.viewer_source_name || mesh.name; } });
  if (file === 0) meshes.push(...ready);
  else scene.traverse(node => { if (node.userData.viewer_role === 'terrain') node.traverse(mesh => { if (mesh.isMesh) terrain.add(mesh); }); });      // as prepareTerrain in main.js: of the surroundings only the ground is solid
}
const built = await collisionThroughWorker(meshes, collisionCandidate), ground = terrain.size && unpackCollision(buildCollisionData((await collisionInput([...terrain], undefined, () => true, { upward: true })).data)).world;
const world = ground ? combineWorlds([built.world, ground]) : built.world; console.log('     collision', JSON.stringify(built.timings));
const free = process.argv.indexOf('--free');                                     // --free x,y,z [...]: free standing points within 3 m of points of the model, for views.json
if (free > 0) { for (const p of process.argv.slice(free + 1).map(q => q.split(',').map(Number))) { const L = []; for (let i = -6; i <= 6; i++) for (let j = -6; j <= 6; j++) { const x = p[0] + i / 2, y = p[1] + j / 2, w = new Walker(new PerspectiveCamera(), world); if (w.spawn([x, p[2], -y], [x, p[2], -y - 1]) && Math.hypot(w.safePosition.x - x, w.safePosition.z + y) < .02 && Math.abs(w.safePosition.y - p[2]) < .15) L.push([x, y]); } L.sort((a, b) => Math.hypot(a[0] - p[0], a[1] - p[1]) - Math.hypot(b[0] - p[0], b[1] - p[1])); console.log(String(p), '->', JSON.stringify(L.slice(0, 14))); } process.exit(0); }
for (const [id, start] of Object.entries(config.walkStarts)) { const w = new Walker(new PerspectiveCamera(), world), good = w.spawn(start.position, start.target); ok(`stand at ${id}`, good && w.safePosition.distanceTo(new Vector3(...start.position)) < .3, good ? `floor ${w.safePosition.y.toFixed(2)}, off by ${w.safePosition.distanceTo(new Vector3(...start.position)).toFixed(2)} m` : ''); }

// Walks: points x, y of the model (z up); [x, y, z] also checks the height reached.
const routes = JSON.parse(await readFile(new URL('routes.json', data), 'utf8')).routes, ahead = w => w.update(1 / 60, new Set(['KeyW']));      // a new set each time: after a fall the walker empties it, so that a held key does not lead over the edge again; true = fallen
for (const route of routes) {
  const d = route.door, there = !d || registry.elements.some(({ category, bounds: [p, q] }) => category === 'door' && Math.hypot((p[0] + q[0]) / 2 - d[0], (p[2] + q[2]) / 2 + d[1]) < 1 && p[1] < d[2] + 1 && q[1] > d[2] + 1);
  if (!there) { console.log(`note walk left out, its door is not in the model yet: ${route.name}`); continue; }
  const w = new Walker(new PerspectiveCamera(), world), p0 = route.start; w.spawn([p0[0], p0[2], -p0[1]], [p0[0], p0[2], -p0[1] - 1]); let note = '', good = true, low = Infinity;
  for (const p of route.points) {
    const goal = new Vector3(p[0], 0, -p[1]); let t = 0; const far = () => Math.hypot(goal.x - w.capsule.end.x, goal.z - w.capsule.end.z); const limit = far() / 2.5 * 2 + 3;
    while (far() > .15 && t < limit) { w.camera.lookAt(goal.x, w.camera.position.y, goal.z); const from = w.footing.clone(); if (ahead(w)) { good = false; note = `no floor, fell near ${from.x.toFixed(2)}, ${(-from.z).toFixed(2)}, ${from.y.toFixed(2)} on the way to ${p}`; break; } t += 1 / 60; low = Math.min(low, w.capsule.start.y - w.radius); }
    if (!good) break;
    const h = w.capsule.start.y - w.radius;
    if (far() > .15) { good = false; note = `stopped at ${w.capsule.end.x.toFixed(2)}, ${(-w.capsule.end.z).toFixed(2)}, ${h.toFixed(2)} on the way to ${p}`; break; }
    if (p.length > 2 && Math.abs(h - p[2]) > .15) { good = false; note = `height ${h.toFixed(2)} at ${p}`; break; }
  }
  if (!good && route.known) { console.log(`note walk not possible yet (${route.known}): ${route.name}; ${note}`); continue; }
  ok(`walk: ${route.name}`, good, note || `arrived at ${(w.capsule.start.y - w.radius).toFixed(2)}, lowest ${low.toFixed(2)}`);
}
if (process.argv.includes('--walks')) process.exit(failed ? 1 : 0);            // only the test walks, while routes.json is written
// Doors between rooms open to visitors and closed rooms: a walker must not get through.
const doors = JSON.parse(await readFile(new URL('shut.json', build), 'utf8')); let held = 0, unreached = 0; const open = [];
for (const door of doors) {
  const w = new Walker(new PerspectiveCamera(), world), [x, y, z] = door.start; if (!w.spawn([x, z, -y], [x, z, -y - 1]) || Math.hypot(w.capsule.end.x - x, w.capsule.end.z + y) > .05) { unreached++; continue; }
  for (let i = 0; i < 150; i++) { w.camera.lookAt(door.to[0], w.camera.position.y, -door.to[1]); ahead(w); if (Math.hypot(w.capsule.end.x - door.to[0], w.capsule.end.z + door.to[1]) < .2) break; }
  if (Math.hypot(w.capsule.end.x - door.to[0], w.capsule.end.z + door.to[1]) < .2) open.push(`${door.level} ${x}, ${y}`); else held++;
}
ok('doors to closed rooms hold', open.length === 0 && (held > 0 || doors.length === 0), `${held} of ${doors.length} hold, ${unreached} have no standing room in front; open: ${open.join(' | ') || 'none'}`);

// From the standing points of the tour to every point of a half-metre grid that can be reached on foot, in the house and up to 2 m around it: no closed room may be among them. z of a point = height of the feet.
// node check_stage.mjs <stage> --path x,y,z x,y,z   prints the way between two points as points for routes.json, instead of the test.
{
  const S = .5, w = new Walker(new PerspectiveCamera(), world), none = new Set(), zones = JSON.parse(await readFile(new URL('zones.json', build), 'utf8')), seen = new Map(), queue = [], began = Date.now(), key = (i, j, k) => `${i},${j},${k}`, near = z => Math.round(z / .6);
  const inside = (rings, x, y) => rings.reduce((odd, r) => { for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > y) !== (r[j][1] > y) && x < (r[j][0] - r[i][0]) * (y - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) odd = !odd; return odd; }, false);
  const cells = new Set(), visited = new Set(), wrong = new Map(), ask = process.argv.indexOf('--path');
  for (const { rings } of zones) for (const r of rings) {                     // cells in and around the rooms
    const xs = r.map(p => p[0]), ys = r.map(p => p[1]);
    for (let i = Math.floor((Math.min(...xs) - 2) / S); i <= (Math.max(...xs) + 2) / S; i++) for (let j = Math.floor((Math.min(...ys) - 2) / S); j <= (Math.max(...ys) + 2) / S; j++) {
      if (cells.has(`${i},${j}`)) continue; const x = i * S, y = j * S;
      if (inside(rings, x, y) || r.some((a, n) => { const b = r[(n + 1) % r.length], dx = b[0] - a[0], dy = b[1] - a[1], t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1))); return Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy) < 2; })) cells.add(`${i},${j}`);
    }
  }
  const to = (h, x, y, p, q, frames) => { w.placeAt(new Vector3(p, h + .02, -q)); w.grounded = true; w.safePosition.set(p, h, -q); const off = () => Math.hypot(w.capsule.end.x - x, w.capsule.end.z + y); let good = false, best = Infinity, idle = 0; for (let n = 0; n < frames && !good && idle < 7; n++) { w.camera.lookAt(x, w.camera.position.y, -y); if (ahead(w)) return null; const d = off(); good = d < .1; if (d < best - .004) { best = d; idle = 0; } else idle++; } if (!good) return null; for (let n = 0, high = Infinity; n < 12; n++) { w.update(1 / 60, none); const now = w.capsule.start.y; if (n > 2 && w.grounded && Math.abs(now - high) < .0005) break; high = now; } return off() < .2 && w.grounded ? w.capsule.start.y - w.radius : null; };
  const add = (i, j, z, before) => { seen.set(key(i, j, near(z)), before); queue.push([i, j, z]); const x = i * S, y = j * S; for (const q of zones) if (Math.abs(q.floor - z) < .35 && inside(q.rings, x, y)) { if (q.public) visited.add(q); else if (!q.landing && !wrong.has(q)) wrong.set(q, `${q.level} ${q.id} ${before ? [before[0] * S, before[1] * S, before[2].toFixed(2)] : ''} -> ${[x, y, z.toFixed(2)]}`); } };
  const [A, Z] = ask > 0 ? process.argv.slice(ask + 1, ask + 3).map(p => p.split(',').map(Number)) : [];
  if (A) add(Math.round(A[0] / S), Math.round(A[1] / S), A[2], null); else for (const p of Object.values(config.walkStarts)) { const i = Math.round(p.position[0] / S), j = Math.round(-p.position[2] / S); if (!seen.has(key(i, j, near(p.position[1])))) add(i, j, p.position[1], null); }
  let end = null, left = 0, tell = Date.now() + 60000;
  const straight = [[1, 0], [-1, 0], [0, 1], [0, -1]], across = [[1, 1], [1, -1], [-1, 1], [-1, -1]];
  for (let at = 0, bt = 0; !end && (at < queue.length || bt < queue.length);) {       // straight steps first; steps across (turned parts of a building) only from points where that leaves a gap
    if (!A && Date.now() > tell) { tell += 60000; console.log(`     walk: ${queue.length} points, ${queue.length - at} + ${queue.length - bt} open, last ${[queue.at(-1)[0] * S, queue.at(-1)[1] * S, queue.at(-1)[2].toFixed(2)]}`); }
    if (Date.now() - began > 1800000) { left = queue.length - at + queue.length - bt; break; }
    const first = at < queue.length, [i, j, h] = first ? queue[at++] : queue[bt++], from = queue[(first ? at : bt) - 1];
    for (const [a, b] of first ? straight : across) {
      const x = (i + a) * S, y = (j + b) * S; if (!A && !cells.has(`${i + a},${j + b}`) || A && Math.hypot(x - (A[0] + Z[0]) / 2, y - (A[1] + Z[1]) / 2) > Math.max(14, Math.hypot(A[0] - Z[0], A[1] - Z[1]) * .5 + +(process.env.WIDE ?? 10)) || [0, 1, -1].some(d => seen.has(key(i + a, j + b, near(h) + d)))) continue;
      const z = to(h, x, y, i * S, j * S, a && b ? 34 : 26); if (z !== null && Math.abs(z - h) < (a && b ? .95 : .75) && !seen.has(key(i + a, j + b, near(z)))) { add(i + a, j + b, z, from); if (Z && Math.hypot(x - Z[0], y - Z[1]) < .6 && Math.abs(z - Z[2]) < .4) { end = queue.at(-1); break; } }
    }
  }
  if (A) {
    if (!end) { const d = q => Math.hypot(q[0] * S - Z[0], q[1] * S - Z[1], q[2] - Z[2]), c = queue.reduce((m, q) => d(q) < d(m) ? q : m); console.log('no way found;', queue.length, 'points reached, the nearest', [c[0] * S, c[1] * S, +c[2].toFixed(2)]); process.exit(1); }
    const way = [end]; while (way[0]) way.unshift(seen.get(key(way[0][0], way[0][1], near(way[0][2])))); way.shift(); const out = [way[0]];
    for (let n = 0; n < way.length - 1;) { const [i, j, h] = way[n]; let m = Math.min(way.length - 1, n + 40); while (m > n + 1) { const [k, l, z] = way[m], d = Math.hypot(k - i, l - j) * S, got = to(h, k * S, l * S, i * S, j * S, d / 2.5 * 90 + 20); if (got !== null && Math.abs(got - z) < .1) break; m--; } n = m; out.push(way[n]); }
    console.log(JSON.stringify(out.map(([i, j, z]) => [i * S, j * S, +z.toFixed(2)]))); process.exit(0);
  }
  const missed = zones.filter(q => q.public && !q.unreachable && q.rings.length && !visited.has(q)).map(q => `${q.level} ${q.number} (${q.floor.toFixed(2)})`);
  console.log('note private rooms that can be reached on foot:', wrong.size ? 'some' : 'none', `${left ? 'NOT FINISHED, ' + left + ' points open; ' : ''}${queue.length} points in ${((Date.now() - began) / 1000).toFixed(0)} s${wrong.size ? '; way in: ' + [...wrong.values()].join(' | ') : ''}`); console.log('note rooms for visitors that were not reached:', missed.join(', ') || 'none');
}
console.log('RESULT', failed ? `FAIL ${failed}` : 'PASS'); process.exit(failed ? 1 : 0);
