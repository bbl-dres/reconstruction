import { Plane, Vector3 } from 'three';

// Floor plan's section: a plane above the level's floor and one below the level. Building materials
// carry these planes only while a section is shown. A shader that can clip discards fragments, and
// GPUs then give up rejecting hidden surfaces early: with planes parked out of reach, as they were
// before, every other view paid for them (a third of the frame inside the Bundeshaus). The number of
// planes is part of a shader program's key, so main.js compiles the other variant in the background.
export const PARKED = 1e9;

export function createCutPlanes() {
  const planes = [new Plane(new Vector3(0, -1, 0), PARKED), new Plane(new Vector3(0, 1, 0), PARKED)];
  return {
    planes,
    // Keeps what lies between bottom and top (world heights in metres).
    cut(top, bottom) { planes[0].constant = top; planes[1].constant = -bottom; },
    park() { planes[0].constant = PARKED; planes[1].constant = PARKED; },
    // Gives the materials the planes, or takes them away again.
    attach(materials, on) { for (const material of materials) material.clippingPlanes = on ? planes : null; },
    get top() { return planes[0].constant; },
  };
}
