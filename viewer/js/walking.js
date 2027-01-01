import { Group, Mesh, Ray, Vector3 } from 'three';
import { Octree } from 'three/addons/math/Octree.js';
import { Capsule } from 'three/addons/math/Capsule.js';
import { collisionCandidate } from 'building-policy';

export function createCollisionWorld(meshes) {
  const group = new Group();
  let triangles = 0;
  for (const mesh of meshes) {
    if (!collisionCandidate(mesh)) continue;
    const proxy = new Mesh(mesh.geometry);
    proxy.matrix.copy(mesh.matrixWorld);
    proxy.matrixAutoUpdate = false;
    group.add(proxy);
    triangles += (mesh.geometry.index?.count ?? mesh.geometry.attributes.position.count) / 3;
  }
  const world = new Octree();
  world.maxLevel = 9;
  world.trianglesPerLeaf = 24;
  world.fromGraphNode(group);
  return { world, triangles, meshes: group.children.length };
}

// Several worlds walked as one, such as the building and the terrain around it: the contact
// solver sees the triangles of all of them.
export function combineWorlds(worlds) {
  const world = new Octree();
  world.getCapsuleTriangles = (capsule, triangles) => { for (const part of worlds) part.getCapsuleTriangles(capsule, triangles); };
  world.getRayTriangles = (ray, triangles) => { for (const part of worlds) part.getRayTriangles(ray, triangles); };
  return world;
}

// A fall this far below the last footing is no step or jump: the visitor is brought back. A safety net only,
// every room needs a floor (docs/modeling-guide.md, section 15).
const FALL = 2;
// Safe points are remembered this far apart, and the visitor returns at least this far from the place of the fall.
const TRAIL_STEP = 0.5, TRAIL_LENGTH = 40, BACK_OFF = 1;

export class Walker {
  constructor(camera, world) {
    this.camera = camera;
    this.world = world;
    this.radius = 0.28;
    this.eyeHeight = 1.65;
    this.duckHeight = 1.3;        // eye height under low doors, beams and slabs; old houses have many
    this.ducked = false;
    this.pause = 0;               // after a try that did not help, seconds until the next one
    this.sink = 0;                // the camera follows the head a little later: how far it is still above it
    this.capsule = new Capsule(new Vector3(), new Vector3(), this.radius);
    this.velocity = new Vector3();
    this.grounded = false;
    this.safePosition = new Vector3();
    this.trail = [];              // safe points on the way here, the oldest first
    this.footing = new Vector3(); // where the feet last touched anything, safe or not
    this.falls = new Set();
    this.forward = new Vector3();
    this.right = new Vector3();
    this.move = new Vector3();
    this.offset = new Vector3();
    this.down = new Ray(new Vector3(), new Vector3(0, -1, 0));
    this.normal = new Vector3();
    this.flying = false;
    this.hasPosition = false;
    this.hasSafePosition = false;
  }

  placeAt(feet) {
    this.capsule.start.copy(feet).add(new Vector3(0, this.radius + 0.02, 0));
    this.capsule.end.copy(feet).add(new Vector3(0, this.eyeHeight, 0));
    this.ducked = false;
    this.sink = 0;
    if (this.world.capsuleIntersect(this.capsule)?.depth > 0.03) {
      this.setDucked(true);
      if (this.world.capsuleIntersect(this.capsule)?.depth > 0.03) this.setDucked(false);
      this.sink = 0;
    }
    this.velocity.set(0, 0, 0);
    this.grounded = false;
    this.footing.copy(feet);
    this.camera.position.copy(this.capsule.end);
  }

  setDucked(ducked) {
    if (ducked === this.ducked) return;
    const change = ducked ? this.duckHeight - this.eyeHeight : this.eyeHeight - this.duckHeight;
    this.ducked = ducked;
    this.capsule.end.y += change;
    this.sink -= change;
  }

  // The surface straight below a point: where, how far, and whether it faces up enough to walk on.
  // Collision worlds reuse their triangles between queries, so the slope is read at once.
  ground(origin) {
    this.down.origin.copy(origin);
    const hit = this.world.rayIntersect(this.down);
    return hit ? { position: hit.position, distance: hit.distance, walkable: hit.triangle.getNormal(this.normal).y > 0.6 } : null;
  }

  spawn(position, target) {
    const base = new Vector3().fromArray(position);
    // Search nearby if the nominal bookmark lies inside furniture or a wall.
    for (const [dx, dz] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1], [2, 0], [-2, 0], [0, 2], [0, -2], [3, 0], [-3, 0]]) {
      const floor = this.ground(base.clone().add(new Vector3(dx, 0.6, dz)));
      if (!floor || floor.distance > 2.5 || !floor.walkable) continue;
      this.placeAt(floor.position);
      const hit = this.world.capsuleIntersect(this.capsule);
      if (hit && hit.depth > 0.03) continue;
      this.trail.length = 0;
      this.safePosition.copy(floor.position);
      this.camera.lookAt(new Vector3().fromArray(target));
      this.hasPosition = true;
      this.hasSafePosition = true;
      return true;
    }
    return false;
  }

  adoptView() {
    this.trail.length = 0;
    const feet = this.camera.position.clone().add(new Vector3(0, -this.eyeHeight, 0));
    this.placeAt(feet);
    const floor = this.ground(feet.clone().setY(feet.y + 0.35));
    const hit = this.world.capsuleIntersect(this.capsule);
    const supported = floor && Math.abs(floor.position.y - feet.y) < 0.1 && floor.walkable && (!hit || hit.depth <= 0.03);
    if (supported) { this.safePosition.copy(feet); this.hasSafePosition = true; }
    else if (!this.hasSafePosition) this.safePosition.copy(feet);
    this.flying = !supported;
    this.hasPosition = true;
  }

  // Walk on from where the camera is: straight down onto the first surface below it (a floor,
  // the terrain), facing the same way with a level gaze. False if there is nothing below.
  dropBelow() {
    const floor = this.ground(this.camera.position);
    if (!floor) return false;
    const heading = new Vector3(0, 0, -1).applyQuaternion(this.camera.quaternion);
    // Looking straight down, the top of the screen points the way ahead.
    if (Math.hypot(heading.x, heading.z) < 1e-3) heading.set(0, 1, 0).applyQuaternion(this.camera.quaternion);
    heading.setY(0).normalize();
    this.flying = false;
    this.trail.length = 0;
    this.placeAt(floor.position);
    this.camera.lookAt(this.camera.position.clone().add(heading));
    this.safePosition.copy(floor.position);
    this.hasSafePosition = true;
    this.hasPosition = true;
    return true;
  }

  setFlying(enabled) {
    this.flying = enabled;
    this.velocity.set(0, 0, 0);
    if (!enabled && this.hasSafePosition) this.placeAt(this.safePosition);
  }

  reset() { this.placeAt(this.safePosition); }

  // Remember where the visitor stands well: a floor under the middle of the body, not only its edge.
  remember() {
    const floor = this.ground(this.capsule.start);
    if (!floor || !floor.walkable || floor.distance > this.radius + 0.18) return;
    this.safePosition.copy(this.capsule.start).y -= this.radius;
    this.hasSafePosition = true;
    const last = this.trail.at(-1);
    if (last && last.distanceTo(this.safePosition) < TRAIL_STEP) return;
    this.trail.push(this.safePosition.clone());
    if (this.trail.length > TRAIL_LENGTH) this.trail.shift();
  }

  // Back to the last safe point that is a little away from the edge. Points are used up, so a second
  // fall at the same place leads further back instead of repeating itself. One warning for each place.
  recover() {
    const edge = this.footing.clone();
    while (this.trail.length) {
      const point = this.trail.pop();
      const near = point.distanceTo(edge) < BACK_OFF;
      if (near && this.trail.length) continue;
      this.placeAt(point);
      const hit = this.world.capsuleIntersect(this.capsule);
      if (hit && hit.depth > 0.03 && this.trail.length) continue;
      this.safePosition.copy(point);
      break;
    }
    this.placeAt(this.safePosition);
    const place = p => [p.x, -p.z, p.y].map(value => (Math.round(value * 10) / 10 || 0).toFixed(1)).join(', ');
    if (this.falls.has(place(edge))) return;
    this.falls.add(place(edge));
    console.warn(`Walk: no floor, the visitor fell at ${place(edge)} (model metres x, y, z) and was brought back to ${place(this.safePosition)}.`);
  }

  update(delta, keys) {
    // Bound simulation steps so a tab pause cannot tunnel through a wall.
    const elapsed = Math.min(Math.max(delta, 0), 0.05);
    const steps = Math.max(1, Math.ceil(elapsed / (1 / 120)));
    for (let step = 0; step < steps; step++) this.step(elapsed / steps, keys);
    this.sink = Math.abs(this.sink) < 1e-3 ? 0 : this.sink * Math.exp(-elapsed * 14);
    this.camera.position.copy(this.capsule.end).y += this.sink;
    if (this.flying) {
      // Gone far out of the world.
      if (this.capsule.end.distanceTo(this.safePosition) <= 10000) return false;
      this.reset();
      return true;
    }
    if (this.grounded) this.remember();
    if (this.capsule.start.y - this.radius > this.footing.y - FALL) return false;
    // Fallen: true when the walker was brought back. Held keys must not lead over the edge again.
    keys.clear();
    this.recover();
    return true;
  }

  step(dt, keys) {
    this.camera.getWorldDirection(this.forward);
    if (!this.flying) this.forward.y = 0;
    this.forward.normalize();
    this.right.crossVectors(this.forward, this.camera.up).normalize();
    const front = Number(keys.has('KeyW') || keys.has('ArrowUp')) - Number(keys.has('KeyS') || keys.has('ArrowDown'));
    const side = Number(keys.has('KeyD') || keys.has('ArrowRight')) - Number(keys.has('KeyA') || keys.has('ArrowLeft'));
    this.move.copy(this.forward).multiplyScalar(front).addScaledVector(this.right, side);
    if (this.flying) this.move.y += Number(keys.has('KeyE')) - Number(keys.has('KeyQ'));
    if (this.move.lengthSq() > 1) this.move.normalize();
    const speed = keys.has('ShiftLeft') || keys.has('ShiftRight') ? 5 : 2.5;
    if (this.flying) {
      this.capsule.translate(this.move.multiplyScalar(speed * 2 * dt));
      return;
    }
    // Floor and wall touched at once give one slanting contact, which does not look like a floor: ask for the floor itself.
    if (!this.grounded && this.velocity.y < 1) {
      const floor = this.ground(this.capsule.start);
      this.grounded = Boolean(floor?.walkable && floor.distance < this.radius + 0.02);
    }
    if (!this.grounded || !this.move.lengthSq() || keys.has('Space')) this.advance(dt, keys, speed);
    else {
      // Walk upright. Where that leads nowhere, try the same step ducked, and keep what gets further.
      const before = this.capsule.clone(), velocity = this.velocity.clone(), wanted = speed * dt * this.move.length();
      const progress = () => (this.capsule.start.x - before.start.x) * this.move.x + (this.capsule.start.z - before.start.z) * this.move.z;
      this.advance(dt, keys, speed);
      const upright = progress() / this.move.length();
      this.pause = Math.max(0, this.pause - dt);
      if (!this.ducked && !this.pause && upright < wanted / 2) {
        const after = this.capsule.clone(), speedAfter = this.velocity.clone(), { grounded, sink } = this;
        this.capsule.copy(before); this.velocity.copy(velocity); this.grounded = true;
        this.setDucked(true);
        const further = () => progress() / this.move.length() > upright + wanted / 3;
        for (let tries = 0; tries < 3 && !further(); tries++) this.advance(dt, keys, speed);
        if (!further()) {
          this.pause = 0.1;
          this.capsule.copy(after); this.velocity.copy(speedAfter);
          Object.assign(this, { ducked: false, grounded, sink });
          if (grounded) this.footing.copy(this.capsule.start).y -= this.radius;
        }
      }
    }
    if (this.ducked) {
      this.setDucked(false);
      if (this.world.capsuleIntersect(this.capsule)?.depth > 0.005) this.setDucked(true);
    }
  }

  // One step of the body at its present height: forward, out of what it touches, up or down a riser.
  advance(dt, keys, speed) {
    const wasGrounded = this.grounded;
    const before = this.capsule.clone();
    this.velocity.x = this.move.x * speed;
    this.velocity.z = this.move.z * speed;
    if (this.grounded && keys.has('Space')) {
      this.velocity.y = 5;
      this.grounded = false;
      keys.delete('Space');
    }
    this.velocity.y -= 20 * dt;
    this.offset.copy(this.velocity).multiplyScalar(dt);
    this.capsule.translate(this.offset);
    this.grounded = false;
    let wallHit = false, climbed = false;
    for (let pass = 0; pass < 3; pass++) {
      const hit = this.world.capsuleIntersect(this.capsule);
      if (!hit || hit.depth < 1e-7) break;
      if (hit.normal.y > 0.5) this.grounded = true;
      if (Math.abs(hit.normal.y) < 0.5) wallHit = true;
      const into = this.velocity.dot(hit.normal);
      if (into < 0) this.velocity.addScaledVector(hit.normal, -into);
      this.capsule.translate(hit.normal.multiplyScalar(hit.depth + 1e-5));
    }
    // Step up small risers only when a supported, unobstructed landing exists.
    if (wallHit && wasGrounded && this.move.lengthSq() > 0 && !keys.has('Space')) {
      const lifted = height => before.clone().translate(new Vector3(this.offset.x, height, this.offset.z));
      const ground = this.ground(lifted(0.32).start.addScaledVector(this.move, this.radius));
      const rise = ground ? ground.position.y - before.start.y + this.radius : 0;
      // Under a low slab only the height of the riser itself is left for the head.
      const landing = rise > 0.01 && rise <= 0.32 && ground.walkable ? [0.32, rise + 0.02].map(lifted).find(body => !this.world.capsuleIntersect(body)) : null;
      if (landing) {
        this.capsule.copy(landing);
        this.velocity.y = 0;
        climbed = true;
      }
    }
    // Stay attached to shallow descents; never snap down a full stairwell.
    if (wasGrounded && !climbed && !this.grounded && this.velocity.y <= 0) {
      const ground = this.ground(this.capsule.start);
      if (ground && ground.distance <= this.radius + 0.18 && ground.walkable) {
        this.capsule.translate(new Vector3(0, this.radius - ground.distance + 1e-4, 0));
        this.grounded = true;
        this.velocity.y = 0;
      }
    }
    if (this.grounded) {
      this.velocity.y = Math.max(0, this.velocity.y);
      this.footing.copy(this.capsule.start).y -= this.radius;
    }
  }
}
