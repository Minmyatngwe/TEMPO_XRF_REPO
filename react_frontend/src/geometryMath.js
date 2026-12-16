// Preview convention: the backend's angle convention must be verified before submission.
// Elevation is polar inclination from +Y, 90° in the horizontal XZ plane.
// Azimuth is measured from +X toward -Z, preserving the old top-view orientation.
const rad = Math.PI / 180;
export const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
export function positionOf({dist, az, elev}) {
  const r = Math.max(0, Number(dist) || 0), a = (Number(az) || 0)*rad;
  const e = clamp(Number(elev) || 0, 0, 180)*rad;
  return [r*Math.sin(e)*Math.cos(a), r*Math.cos(e), -r*Math.sin(e)*Math.sin(a)];
}
export function anglesOf([x,y,z], fallbackAz=0) {
  const dist = Math.hypot(x,y,z);
  if (dist < 1e-8) return null;
  const az = Math.hypot(x,z) < 1e-8 ? fallbackAz : ((Math.atan2(-z,x)/rad)%360+360)%360;
  return {dist, az, elev: Math.acos(clamp(y/dist,-1,1))/rad};
}
export function separation(a,b) {
  const u=positionOf({...a,dist:1}),v=positionOf({...b,dist:1});
  return Math.acos(clamp(u.reduce((s,x,i)=>s+x*v[i],0),-1,1))/rad;
}
