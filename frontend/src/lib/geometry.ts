import type { LatLng, RouteOption } from "../types";

/** The whole route line, stitched from its risk-coloured segments. */
export function routePath(route: RouteOption): LatLng[] {
  const path: LatLng[] = [];
  route.segments.forEach((segment, i) => {
    path.push(...(i === 0 ? segment.path : segment.path.slice(1)));
  });
  return path;
}

/** At most `max` points, always keeping both ends (used for the heatmap request). */
export function downsample(path: LatLng[], max: number): LatLng[] {
  if (path.length <= max) return path;
  const step = (path.length - 1) / (max - 1);
  return Array.from({ length: max }, (_, i) => path[Math.round(i * step)]);
}

function planarDistance(a: LatLng, b: LatLng): number {
  const dx = (b[1] - a[1]) * Math.cos(((a[0] + b[0]) / 2) * (Math.PI / 180));
  return Math.hypot(dx, b[0] - a[0]);
}

/** The point a given fraction (0-1) of the way along a path. */
export function pointAtFraction(path: LatLng[], fraction: number): LatLng {
  const lengths = [0];
  for (let i = 1; i < path.length; i++) {
    lengths.push(lengths[i - 1] + planarDistance(path[i - 1], path[i]));
  }
  const target = Math.max(0, Math.min(1, fraction)) * lengths[lengths.length - 1];
  let i = 1;
  while (i < lengths.length - 1 && lengths[i] < target) i++;
  const span = lengths[i] - lengths[i - 1] || 1;
  const t = (target - lengths[i - 1]) / span;
  const [a, b] = [path[i - 1], path[i]];
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
}

/** How far along the route (0-1) the truck is at a moment, from checkpoint ETAs. */
export function progressAt(route: RouteOption, time: number): number {
  const cps = route.checkpoints;
  const first = Date.parse(cps[0].eta);
  if (time <= first) return 0;
  for (let i = 1; i < cps.length; i++) {
    const eta = Date.parse(cps[i].eta);
    if (time <= eta) {
      const prev = Date.parse(cps[i - 1].eta);
      const t = eta === prev ? 0 : (time - prev) / (eta - prev);
      const mile = cps[i - 1].mile + (cps[i].mile - cps[i - 1].mile) * t;
      return mile / route.distance_miles;
    }
  }
  return 1;
}
