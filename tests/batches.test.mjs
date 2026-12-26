// Static batching: merged chunks and render instances (viewer/js/render-merge.js).
import { registerHooks } from 'node:module';
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
registerHooks({ resolve(specifier, context, next) {
  if (specifier === 'three') return { url: new URL('../viewer/vendor/three/build/three.module.js', import.meta.url).href, shortCircuit: true };
  return next(specifier, context);
} });
const THREE = await import('three');
const { createRenderMerge, nearestFirst, CHUNK_VERTICES } = await import('../viewer/js/render-merge.js');
const { ELEMENT_LAYER } = await import('../viewer/js/render-instances.js');
const { pickElement, highlightElement } = await import('../viewer/js/inspection.js');
const { createSurroundingsStyle } = await import('../viewer/js/surroundings-style.js');
const { createCutPlanes } = await import('../viewer/js/plan-cut.js');

// The scene holds only what is drawn; the source meshes stay under a root of their own.
function fixture() {
  const scene = new THREE.Scene(), root = new THREE.Group();
  const box = new THREE.BoxGeometry(), slab = new THREE.BoxGeometry(2, 0.2, 2);
  const oak = new THREE.MeshStandardMaterial({ name: 'oak', color: 0x906030 }), stone = new THREE.MeshStandardMaterial({ name: 'stone', roughness: 0.4 });
  const glass = new THREE.MeshStandardMaterial({ name: 'glass', transparent: true, opacity: 0.3, depthWrite: false });
  const printed = new THREE.MeshStandardMaterial({ name: 'printed', transparent: true, opacity: 0.9 });
  const make = (geometry, material, x, id) => {
    const mesh = new THREE.Mesh(geometry, material); mesh.position.set(x, 1, 0); mesh.userData.viewer_id = id;
    mesh.castShadow = mesh.receiveShadow = true; root.add(mesh); return mesh;
  };
  const chairs = [0, 2, 4].map(x => make(box, oak, x, `chair-${x}`));
  const tables = [6, 9].map(x => make(slab, oak, x, `table-${x}`));
  const pier = make(box, stone, 12, 'pier');
  const pane = make(box, glass, 14, 'pane');
  const screen = make(box, printed, 15, 'screen');
  const mirrored = make(box, oak, 16, 'mirrored'); mirrored.scale.x = -1;
  const multi = new THREE.Mesh(box.clone(), [oak, stone]); multi.geometry.clearGroups(); multi.geometry.addGroup(0, 18, 0); multi.geometry.addGroup(18, 18, 1);
  multi.position.x = 18; multi.castShadow = multi.receiveShadow = true; root.add(multi);
  root.updateMatrixWorld(true);
  const meshes = [...chairs, ...tables, pier, pane, screen, mirrored, multi];
  for (const mesh of meshes) mesh.userData.bounds = new THREE.Box3().setFromObject(mesh);
  return { scene, root, meshes, chairs, tables, pier, pane, screen, mirrored, multi, oak, stone, glass };
}

// The triangles drawn, as text, with the material each is drawn with: what the renderer would submit.
// The buffers are read here because nothing is uploaded in Node.
const corner = v => v.toArray().map(n => (Math.round(n * 1e4) / 1e4 || 0).toFixed(4)).join(' ');
function* triangles(mesh, matrix = mesh.matrixWorld) {
  const { geometry, material } = mesh, { index, attributes: { position } } = geometry, v = new THREE.Vector3(), total = index.count;
  const groups = Array.isArray(material) ? geometry.groups : [{ start: 0, count: total, materialIndex: -1 }];
  for (const group of groups) for (let i = group.start; i < group.start + group.count; i += 3) {
    const corners = [0, 1, 2].map(c => corner(v.fromBufferAttribute(position, index.getX(i + c)).applyMatrix4(matrix)));
    // A mirrored matrix turns the winding, which the renderer compensates for (frontFace).
    if (matrix.determinant() < 0) corners.reverse();
    const first = corners.indexOf([...corners].sort()[0]);
    yield { key: [...corners.slice(first), ...corners.slice(0, first)].join(', '), material: group.materialIndex < 0 ? material : material[group.materialIndex] };
  }
}
function drawnTriangles(merge) {
  merge.root.updateMatrixWorld(true);
  const list = [];
  for (const chunk of merge.chunks) if (chunk.visible) list.push(...triangles(chunk));
  const matrix = new THREE.Matrix4();
  for (const batch of merge.batches) if (batch.visible) for (let i = 0; i < batch.count; i++) { batch.getMatrixAt(i, matrix); list.push(...triangles(batch, matrix.clone())); }
  for (const mesh of merge.root.getObjectByName('Ordinary meshes').children) list.push(...triangles(mesh));
  return list;
}
const keys = list => list.map(({ key }) => key).sort();
const sourceKeys = meshes => keys(meshes.flatMap(mesh => [...triangles(mesh)]));

test('every element is drawn exactly once, at its place and with its winding, in fewer draw calls', async () => {
  const { scene, meshes, screen, pane, mirrored, multi } = fixture();
  const merge = await createRenderMerge(meshes, scene);
  assert.deepEqual(keys(drawnTriangles(merge)), sourceKeys(meshes));
  // Oak, stone and glass: one chunk each. A pane that writes depth is sorted on its own.
  assert.equal(merge.chunks.length, 3);
  assert.deepEqual(merge.ordinary, [screen]);
  assert.equal(merge.placements, meshes.length - 1);
  for (const mesh of [pane, mirrored, multi]) assert.equal(mesh.layers.mask, 1 << ELEMENT_LAYER, `${mesh.userData.viewer_id} is drawn by a chunk`);
  assert.ok(screen.layers.isEnabled(0));
  assert.ok(merge.chunks.every(chunk => chunk.castShadow && chunk.receiveShadow));
  merge.dispose();
});

test('normals follow rotation, uneven scale and mirroring', async () => {
  const scene = new THREE.Scene(), material = new THREE.MeshStandardMaterial();
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 1, 2, 5), material);
  mesh.position.set(3, 1, 2); mesh.rotation.set(0.4, 1.1, -0.3); mesh.scale.set(-2, 1, 0.5); mesh.updateMatrixWorld(true);
  const merge = await createRenderMerge([mesh], scene);
  const { normal } = merge.chunks[0].geometry.attributes, expected = new THREE.Vector3(), actual = new THREE.Vector3();
  const matrix = new THREE.Matrix3().getNormalMatrix(mesh.matrixWorld);
  for (let i = 0; i < normal.count; i++) {
    expected.fromBufferAttribute(mesh.geometry.attributes.normal, i).applyNormalMatrix(matrix);
    actual.fromBufferAttribute(normal, i);
    assert.ok(expected.distanceTo(actual) < 1e-3);
  }
  merge.dispose();
});

test('repeated detailed geometry is instanced instead of copied', async () => {
  const scene = new THREE.Scene(), root = new THREE.Group(), geometry = new THREE.SphereGeometry(0.4, 60, 60), material = new THREE.MeshStandardMaterial();
  const meshes = Array.from({ length: 4 }, (_, i) => { const mesh = new THREE.Mesh(geometry, material); mesh.position.x = i; root.add(mesh); return mesh; });
  root.updateMatrixWorld(true);
  const merge = await createRenderMerge(meshes, scene);
  assert.equal(merge.batches.length, 1); assert.equal(merge.batches[0].count, 4); assert.equal(merge.chunks.length, 0);
  assert.notEqual(merge.batches[0].material, material, 'a material shared with ordinary meshes would change programs within every frame');
  meshes[1].visible = false; merge.sync();
  assert.equal(merge.batches[0].count, 3);
  merge.dispose();
});

test('materials that differ only in colour share a chunk and one draw call', async () => {
  const scene = new THREE.Scene(), root = new THREE.Group(), box = new THREE.BoxGeometry();
  const make = (material, x) => { const mesh = new THREE.Mesh(box, new THREE.MeshStandardMaterial(material)); mesh.position.x = x; root.add(mesh); return mesh; };
  const red = make({ color: 0xa02010 }, 0), dark = make({ color: 0x050607 }, 2), rough = make({ color: 0xa02010, roughness: 0.2 }, 4);
  root.updateMatrixWorld(true);
  const merge = await createRenderMerge([red, dark, rough], scene);
  assert.equal(merge.chunks.length, 2);
  const [shared] = merge.chunks, { color, position } = shared.geometry.attributes, actual = new THREE.Color();
  assert.equal(shared.geometry.groups.length, 1);
  assert.ok(shared.material[0].vertexColors); assert.equal(shared.material[0].color.getHex(), 0xffffff);
  for (let i = 0; i < position.count; i++) {
    const expected = (position.getX(i) < 1 ? red : dark).material.color;
    actual.fromBufferAttribute(color, i);
    for (const c of ['r', 'g', 'b']) assert.ok(Math.abs(actual[c] - expected[c]) < 1e-4);
  }
  // A replacement with a colour of its own is not tinted by the vertices.
  red.material = new THREE.MeshStandardMaterial({ color: 0x777777 }); merge.sync();
  const replaced = shared.material.find(material => !material.vertexColors);
  assert.equal(replaced.color.getHex(), 0x777777); assert.equal(shared.geometry.groups.length, 2);
  merge.dispose();
});

test('chunks stay within 16-bit indices and cover a limited area', async () => {
  const scene = new THREE.Scene(), root = new THREE.Group(), material = new THREE.MeshStandardMaterial();
  const meshes = Array.from({ length: 60 }, (_, i) => { const mesh = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2, 16, 16, 16), material); mesh.position.x = i * 3; root.add(mesh); return mesh; });
  root.updateMatrixWorld(true);
  const merge = await createRenderMerge(meshes, scene);
  assert.ok(merge.chunks.length > 1);
  for (const { geometry } of merge.chunks) {
    assert.ok(geometry.attributes.position.count <= CHUNK_VERTICES && geometry.index.array instanceof Uint16Array);
    assert.ok(geometry.boundingSphere.radius < 60, 'culled in parts');
  }
  assert.deepEqual(keys(drawnTriangles(merge)), sourceKeys(meshes));
  merge.dispose();
});

test('picking finds the source element, never the chunk, and the highlight overlays it', async () => {
  const { scene, meshes, chairs } = fixture();
  const merge = await createRenderMerge(meshes, scene);
  const ray = new THREE.Raycaster(new THREE.Vector3(2, 1, 10), new THREE.Vector3(0, 0, -1)); ray.layers.enable(ELEMENT_LAYER);
  assert.equal(pickElement(ray, meshes), chairs[1]);
  for (const proxy of [...merge.chunks, ...merge.batches]) { const hits = []; proxy.raycast(ray, hits); assert.equal(hits.length, 0); }
  const clear = highlightElement(chairs[1]), loose = merge.root.getObjectByName('Ordinary meshes');
  assert.equal(chairs[1].children.length, 3);
  assert.ok(chairs[1].children.every(part => part.layers.isEnabled(0)), 'the overlay is drawn while the chunk draws the element');
  assert.ok(!loose.children.includes(chairs[1]));
  merge.overlay([chairs[1]]);
  assert.ok(loose.children.includes(chairs[1]), 'the renderer reaches the overlay through the listed element');
  assert.equal(chairs[1].layers.mask, 1 << ELEMENT_LAYER, 'the element itself is still drawn by the chunk only');
  merge.sync();
  assert.ok(loose.children.includes(chairs[1]), 'a visibility change keeps the overlay');
  clear(); merge.overlay([]);
  assert.ok(!loose.children.includes(chairs[1]));
  merge.dispose();
});

test('visibility follows elements, hidden ancestors, floors and cutaways', async () => {
  const { scene, root, meshes, chairs, tables, screen } = fixture();
  const merge = await createRenderMerge(meshes, scene), visible = () => meshes.filter(mesh => mesh.visible);
  chairs[1].visible = screen.visible = false; merge.sync();
  assert.deepEqual(keys(drawnTriangles(merge)), sourceKeys(visible()));
  root.visible = false; merge.sync();
  assert.deepEqual(drawnTriangles(merge), []);
  assert.ok(merge.chunks.every(chunk => !chunk.visible));
  root.visible = chairs[1].visible = true; tables[0].visible = false; merge.sync();
  assert.deepEqual(keys(drawnTriangles(merge)), sourceKeys(visible()));
  merge.dispose();
});

test('the chunk bounds cover what is shown, so a view never culls it', async () => {
  const { scene, meshes, chairs } = fixture();
  const merge = await createRenderMerge(meshes, scene);
  for (const mesh of meshes) mesh.visible = mesh === chairs[2];
  merge.sync();
  const [chunk] = merge.chunks.filter(item => item.visible);
  assert.ok(chunk.geometry.boundingSphere.center.distanceTo(new THREE.Vector3(4, 1, 0)) < 1e-6);
  assert.ok(chunk.geometry.boundingSphere.radius >= Math.sqrt(0.75) - 1e-6);
  merge.dispose();
});

test('an element with another material (Floor plan uncut copy) is drawn with it meanwhile', async () => {
  const { scene, meshes, chairs, oak } = fixture();
  const cut = createCutPlanes(); cut.attach([oak], true);
  const merge = await createRenderMerge(meshes, scene, { isPlan: () => true });
  const uncut = Object.assign(oak.clone(), { clippingPlanes: null });
  chairs[0].material = uncut; merge.sync();
  const mine = new Set(keys([...triangles(chairs[0])])), drawn = drawnTriangles(merge);
  assert.ok(drawn.filter(({ key }) => mine.has(key)).every(({ material }) => !material.clippingPlanes), 'drawn whole');
  assert.ok(drawn.filter(({ material }) => material.name === 'oak' && material.clippingPlanes).length > 0, 'the rest stays cut');
  assert.deepEqual(keys(drawn), sourceKeys(meshes));
  chairs[0].material = oak; merge.sync();
  assert.ok(drawnTriangles(merge).filter(({ key }) => mine.has(key)).every(({ material }) => material.clippingPlanes === cut.planes));
  merge.dispose();
});

test('the muted surroundings swap the drawn materials with the elements', async () => {
  const { scene, root, meshes, chairs } = fixture();
  const style = createSurroundingsStyle(root);
  const merge = await createRenderMerge(meshes, scene);
  const mine = new Set(keys([...triangles(chairs[0])])), colour = () => drawnTriangles(merge).find(({ key }) => mine.has(key)).material;
  style.setMuted(true); merge.sync();
  assert.equal(colour().color.getHex(), chairs[0].material.color.getHex(), 'the muted grey');
  assert.ok(chairs.every(mesh => mesh.layers.mask === 1 << ELEMENT_LAYER), 'all still drawn by the chunk');
  style.setMuted(false); merge.sync();
  assert.equal(colour().name, 'oak');
  merge.dispose(); style.dispose();
});

test('instanced copies take up and drop the Floor plan cut with their sources', async () => {
  const scene = new THREE.Scene(), root = new THREE.Group(), geometry = new THREE.SphereGeometry(0.4, 60, 60), material = new THREE.MeshStandardMaterial();
  const meshes = Array.from({ length: 4 }, (_, i) => { const mesh = new THREE.Mesh(geometry, material); mesh.position.x = i; root.add(mesh); return mesh; });
  root.updateMatrixWorld(true);
  const merge = await createRenderMerge(meshes, scene), cut = createCutPlanes();
  cut.attach([material], true); merge.sync();
  assert.equal(merge.batches[0].material.clippingPlanes, cut.planes);
  cut.attach([material], false); merge.sync();
  assert.equal(merge.batches[0].material.clippingPlanes, null);
  merge.dispose();
});

test('disposal restores the sources, and an aborted preparation leaves them as they were', async () => {
  const { scene, meshes } = fixture();
  const merge = await createRenderMerge(meshes, scene);
  merge.dispose();
  assert.equal(merge.root.parent, null);
  assert.ok(meshes.every(mesh => mesh.layers.mask === 1), 'sources draw themselves again');
  merge.dispose(); // twice is harmless
  const controller = new AbortController();
  // Aborts at the first pause; a slice of zero length pauses after every step.
  await assert.rejects(createRenderMerge(meshes, scene, { signal: controller.signal, slice: 0, wait: async () => { controller.abort(); } }), { name: 'AbortError' });
  assert.ok(meshes.every(mesh => mesh.layers.mask === 1)); assert.equal(scene.children.length, 0);
});

test('opaque surfaces are drawn nearest first, and in a fixed order in Floor plan', () => {
  let plan = false;
  const order = nearestFirst(() => plan), item = (z, material, id) => ({ groupOrder: 0, renderOrder: 0, z, material: { id: material }, id });
  const near = item(0.2, 9, 1), far = item(0.7, 1, 2);
  assert.deepEqual([far, near].sort(order), [near, far]);
  plan = true;
  assert.deepEqual([near, far].sort(order), [far, near], 'by material, whatever the depth');
});

test('Floor plan draws with the original materials, in their order, and returns to the shared ones', async () => {
  // Seen from above, the foot of a wall and the floor lie in one plane: the material order decides which shows.
  const scene = new THREE.Scene(), root = new THREE.Group(), box = new THREE.BoxGeometry(), ball = new THREE.SphereGeometry(0.4, 60, 60);
  const materials = [0x111111, 0x222222, 0x333333].map(color => new THREE.MeshStandardMaterial({ color }));
  const make = (geometry, material, x) => { const mesh = new THREE.Mesh(geometry, material); mesh.position.x = x; root.add(mesh); return mesh; };
  const meshes = [make(box, materials[2], 0), make(box, materials[0], 2), ...[4, 5, 6, 7].map(x => make(ball, materials[1], x))];
  root.updateMatrixWorld(true);
  let plan = false;
  const merge = await createRenderMerge(meshes, scene, { isPlan: () => plan }), [chunk] = merge.chunks, [batch] = merge.batches;
  assert.equal(chunk.geometry.groups.length, 1);
  plan = true; merge.sync();
  assert.deepEqual(new Set(chunk.material), new Set([materials[0], materials[2]]));
  assert.ok(chunk.material.every(material => !material.vertexColors), 'the vertex colours do not tint them a second time');
  const item = material => ({ groupOrder: 0, renderOrder: 0, z: 0, id: 0, material });
  assert.deepEqual([...chunk.material, batch.material].map(item).sort(nearestFirst(() => true)).map(({ material }) => material), [materials[0], batch.material, materials[2]],
    'an instanced copy keeps the place of its original');
  plan = false; merge.sync();
  assert.equal(chunk.geometry.groups.length, 1); assert.ok(chunk.material[0].vertexColors);
  merge.dispose();
});

test('the viewer merges by default and draws every mesh on its own with ?instances=0', async () => {
  const main = await readFile(new URL('../viewer/js/main.js', import.meta.url), 'utf8');
  assert.match(main, /const useBatching = new URL\(location\.href\)\.searchParams\.get\('instances'\) !== '0';/);
  assert.match(main, /if \(useBatching\) return createRenderMerge\(meshes, scene,/);
  assert.match(main, /scene\.add\(root\);\s+return null;/);
});
