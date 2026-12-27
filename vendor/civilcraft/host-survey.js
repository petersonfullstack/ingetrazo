// SPDX-License-Identifier: Apache-2.0
// The surveyor's work: traverses, field books, least squares, checks of what was built, points by calculation, surfaces by method.
import { parseTraverse, runTraverse } from 'app/traverse.js';
import { readCollector, jobPoints, toObservations } from 'app/collector.js';
import { adjustNetwork, adjustLevels, minimalConstraints } from 'app/adjust.js';
import { checkString, checkSurface, checkDrain } from 'app/asbuilt.js';
import { polar, turned, bearingBearing, distanceDistance, bearingDistance, stationOffsetPoint, atInterval, between } from 'app/point-create.js';
import { gridSurface } from 'app/gridding.js';
import { smoothContours } from 'app/contour-smooth.js';
import { legalDescription, parseBearing } from 'app/parcels.js';
import { levelFromText } from 'app/survey.js';
import { buildProfile } from 'app/profile.js';
import { U, xy, P3, grounds, faces, alignmentOf } from './ground.js';

const D2R = Math.PI / 180;

export default {
  traverse({ text, mode, start, backsight = 0, close = null }) {
    const p = parseTraverse(text, mode);
    if (!p.legs.length) return { ok: false, problems: p.errors.map((e) => `${e.line}: ${e.msg}`) };
    const r = runTraverse({ start: xy(start), mode, backsight, legs: p.legs, close: close ? xy(close) : 'loop', closingAngle: p.closingAngle });
    return { ok: true, stations: r.stations, angular: r.angular, linear: r.linear, length: r.length, precision: Number.isFinite(r.precision) ? r.precision : null, problems: [...p.errors.map((e) => `${e.line}: ${e.msg}`), ...r.problems] };
  },
  /** A field book: its points, and the adjustment of those seen more than once. */
  fieldbook({ text, angle = 'deg', adjust = true, sdDir = 5, sdDist = 0.005 }) {
    const job = readCollector(text, { angle }), got = jobPoints(job);
    let adj = null;
    if (adjust && job.setups.length) {
      const q = toObservations(job, { sdDir: (sdDir / 3600) * D2R, sdDist });
      if (q.obs.length > 2 * q.free.length) {
        const r = adjustNetwork(Object.values(q.points).some((p) => p.fixed) ? q.points : minimalConstraints(q.points, q.obs), q.obs);
        adj = { points: Object.fromEntries(Object.entries(r.points).map(([id, p]) => [id, { x: p.x, y: p.y, fixed: !!p.fixed }])), sigma0: r.sigma0, dof: r.dof, chi2: r.chi2, ellipses: r.ellipses || {}, converged: r.converged, obs: r.obs.map((o) => ({ type: o.type, from: o.from ?? o.at, to: o.to ?? o.fore, value: o.value, v: o.v, w: o.w, flag: !!o.flag })) };
      }
    }
    return { format: job.format, setups: job.setups.length, points: got.points, stored: got.stored, reduced: got.reduced, checks: got.checks, codes: got.problems.map((p) => [p.code || '', p.station ?? p.line ?? '']), adjusted: adj };
  },
  levelling({ heights, obs }) { return adjustLevels(heights, obs); },
  /** Points measured against a surface, a road or a network of pipes. */
  asbuilt({ key, points, tolV, tolH, road = null, net = null, reach = 1e9 }) {
    const P = points.map((p) => ({ n: p[0], x: p[1], y: p[2], z: p[3] }));
    if (net) return checkDrain(net, P, { reach, endReach: reach, tolInv: tolV, tolH, tolFall: tolV });
    if (road) { const pr = buildProfile(road.pvis || []); return checkString(alignmentOf(road), P, { level: (s) => pr.elevationAt(s), tolH, tolV, reach }); }
    const s = grounds.get(key);
    return checkSurface(P, { elevation: (x, y) => s.elevationAt(x, y, 1e-6), tolV });
  },
  /** Points by calculation; angles in degrees, azimuths clockwise from north. */
  cogo({ how, a, b = null, az = 0, az2 = 0, d = 0, d2 = 0, angle = 0, side = 'right', count = null, spacing = null, road = null, sta = 0, to = 0, step = 20, off = 0 }) {
    const th = (v) => (90 - v) * D2R, A = a && { x: a[0], y: a[1], ...(a[2] !== null && a[2] !== undefined ? { z: a[2] } : {}) }, B = b && { x: b[0], y: b[1], ...(b[2] !== null && b[2] !== undefined ? { z: b[2] } : {}) };
    const many = (r) => (r.ok ? { ok: true, points: (r.points || r.rows || [r]).map((p) => [p.x, p.y, p.z ?? null]) } : { ok: false, why: r.why || '' });
    if (how === 'polar') return many(polar(A, th(az), d) && { ok: true, points: [polar(A, th(az), d)] });
    if (how === 'turned') return many({ ok: true, points: [polar(A, turned(Math.atan2(B.y - A.y, B.x - A.x), angle, side), d)] });
    if (how === 'directions') return many(bearingBearing(A, th(az), B, th(az2)));
    if (how === 'distances') return many(distanceDistance(A, d, B, d2));
    if (how === 'direction-distance') return many(bearingDistance(A, th(az), B, d2));
    if (how === 'station') return many(stationOffsetPoint(alignmentOf(road), sta, off));
    if (how === 'along') return many(atInterval(alignmentOf(road), sta, to, step, off));
    return many(between(A, B, { count, spacing }));
  },
  bearing({ text }) { const th = parseBearing(text); return th === null || th === undefined ? null : 90 - th / D2R; },
  /** A surface through scattered points by a method, as a grid of triangles. */
  gridded({ points, opts }) { const r = gridSurface(points.map(P3), opts); return r.error ? { ok: false, error: r.error } : { ok: true, pts: r.pts.map((p) => (Array.isArray(p) ? p : [p.x, p.y, p.z])), tris: r.faces, residuals: r.residuals, step: r.step, notes: r.notes }; },
  /** Contour lines as curves that never cross, on the ground: { level (the number of the line), pts }. */
  contoursOf({ pts, tris, step, base, smooth }) {
    const s = faces(pts, tris);
    return smoothContours(s, step, { level: smooth, base }).map((c) => ({ level: Math.round((c.z - base) / step), pts: [...c.pts, ...(c.closed ? [c.pts[0]] : [])].map((p) => [p.x, p.y, s.elevationAt(p.x, p.y, 1e-4) ?? c.z]) }));
  },
  /** What a deed says of a parcel. */
  deed({ name, pts, pob = null }) { return legalDescription({ name, pts: pts.map((p) => ({ x: p[0], y: p[1], ...(p[2] ? { b: p[2] } : {}) })) }, { units: U, pob }); },
  levelsOf({ texts }) { return texts.map((s) => levelFromText(s, {})); },
};
