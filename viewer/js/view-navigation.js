import { MathUtils, Spherical, Vector3 } from 'three';

// Camera snapshots are shared across modes and serializable in view links.
export function captureView(camera, control, level) {
  return {
    position: camera.position.clone(), target: control.target.clone(),
    zoom: camera.zoom, level,
    halfHeight: camera.isOrthographicCamera ? camera.top : null,
  };
}

// Distance at which a sphere of this radius fills the narrower side of the view, at the
// camera's current zoom.
export function fitDistance(camera, radius) {
  const halfFov = MathUtils.degToRad(camera.getEffectiveFOV() / 2);
  return radius / Math.sin(Math.min(halfFov, Math.atan(Math.tan(halfFov) * camera.aspect)));
}

// Nearest distance the orbit camera draws. Depth precision falls with the square of the distance and
// rises with this limit: at a fixed 0.08 m, surfaces 13 mm apart flicker from 130 m away. It grows with
// the distance to the point looked at, so close views keep 0.08 m.
export const nearLimit = distance => Math.max(0.08, distance / 150);

export function restoreView(saved, camera, control, aspect) {
  settle(control);
  camera.position.copy(saved.position);
  control.target.copy(saved.target);
  camera.zoom = saved.zoom;
  if (camera.isOrthographicCamera) {
    camera.top = saved.halfHeight;
    camera.bottom = -saved.halfHeight;
    camera.left = -saved.halfHeight * aspect;
    camera.right = saved.halfHeight * aspect;
  }
  camera.updateProjectionMatrix();
  control.update();
}

export function settle(control) {
  // Discard residual drag momentum before a discrete navigation action.
  const damping = control.enableDamping;
  control.enableDamping = false;
  control.update();
  control.enableDamping = damping;
}

export function viewHeight(camera, target) {
  return camera.isOrthographicCamera ? (camera.top - camera.bottom) / camera.zoom
    : 2 * camera.position.distanceTo(target) * Math.tan(MathUtils.degToRad(camera.getEffectiveFOV() / 2));
}

export function toPlan(source, target, camera, control, aspect, top = 150) {
  const height = viewHeight(source, target);
  restoreView({ position: target.clone().add(new Vector3(0, Math.max(150, top - target.y), 0)),
    target, zoom: 1, halfHeight: height / 2 }, camera, control, aspect);
}

export function fromPlan(source, target, direction, camera, control, aspect) {
  const distance = viewHeight(source, target) / (2 * Math.tan(MathUtils.degToRad(camera.getEffectiveFOV() / 2)));
  restoreView({ position: target.clone().addScaledVector(direction.clone().normalize(), distance),
    target, zoom: camera.zoom }, camera, control, aspect);
}

// Keep the same lens as well as position when moving between orbit and POV.
// matchLens keeps the source's effective field of view; otherwise the destination keeps its own lens.
export function copyPerspective(source, destination, { matchLens = true } = {}) {
  destination.position.copy(source.position);
  destination.quaternion.copy(source.quaternion);
  destination.zoom = matchLens ? Math.tan(MathUtils.degToRad(destination.fov / 2)) / Math.tan(MathUtils.degToRad(source.getEffectiveFOV() / 2)) : 1;
  destination.updateProjectionMatrix();
}

// Eye-level lens for Walk and Fly: about 90° across on landscape screens, as walkthrough
// viewers use, held between 60° and 80° vertically so tall phone screens do not bend into a fisheye.
export function eyeLevelFov(aspect) {
  return MathUtils.clamp(MathUtils.radToDeg(2 * Math.atan(1 / Math.max(aspect, 0.1))), 60, 80);
}

export function navigateView(camera, control, { zoom = 1, horizontal = 0, vertical = 0, pan = false }) {
  settle(control);
  const offset = camera.position.clone().sub(control.target);
  if (zoom !== 1) {
    if (camera.isOrthographicCamera) {
      camera.zoom = MathUtils.clamp(camera.zoom / zoom, control.minZoom, control.maxZoom);
      camera.updateProjectionMatrix();
    } else {
      offset.setLength(MathUtils.clamp(offset.length() * zoom, control.minDistance, control.maxDistance));
      camera.position.copy(control.target).add(offset);
    }
  }
  if (horizontal || vertical) {
    if (pan || camera.isOrthographicCamera) {
      const height = viewHeight(camera, control.target);
      const shift = new Vector3(horizontal, vertical, 0).applyQuaternion(camera.quaternion).multiplyScalar(height * 0.05);
      camera.position.add(shift);
      control.target.add(shift);
    } else {
      const spherical = new Spherical().setFromVector3(offset);
      spherical.theta -= horizontal * 0.12;
      spherical.phi = MathUtils.clamp(spherical.phi - vertical * 0.12, Math.max(0.01, control.minPolarAngle), control.maxPolarAngle);
      camera.position.copy(control.target).add(offset.setFromSpherical(spherical));
    }
  }
  control.update();
}
