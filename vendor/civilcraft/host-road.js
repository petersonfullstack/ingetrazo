// SPDX-License-Identifier: Apache-2.0
// The studies along a road: what a vehicle sweeps, lines beside it, stakes, the way between two places.
import { VEHICLES, cleanVehicle, simulate, envelope, alignmentPath, bodyOutline } from 'app/swept.js';
import { buildOffsetAlignment } from 'app/offset-alignment.js';
import { buildProfile } from 'app/profile.js';
import { stakeStations, stakeRows, pointRows } from 'app/staking.js';
import { findRoute, routeProfile } from 'app/route.js';
import { superPlan, slopesAt } from 'app/superelev.js';
import { U, xy, alignmentOf, grounds } from './ground.js';

export default {
  vehicles() { return VEHICLES(U); },
  /** The way of a vehicle along a road or a line. */
  swept({ vehicle, road = null, line = [], mode = 'forward', bodies = 12 }) {
    const v = cleanVehicle(vehicle, U), path = road ? alignmentPath(alignmentOf(road)) : line.map(xy);
    if (!v) return { ok: false };
    const step = Math.min(v.wheelbase, ...v.trailers.map((t) => t.wheelbase)) / 16;
    const sim = simulate(v, path, { mode, step }), env = envelope(sim, v, { tol: 0.1 }), n = 1 + v.trailers.length, every = Math.max(1, Math.floor(sim.frames.length / Math.max(1, bodies)));
    return { ok: sim.frames.length > 0, length: sim.length, area: env.area, loops: env.loops.map((l) => l.map((p) => [p.x, p.y])), wheels: sim.wheels.map((w) => w.map((p) => [p.x, p.y])),
      maxSteer: sim.maxSteer, maxArt: sim.maxArt, problems: sim.problems.map((p) => ({ kind: p.kind, s: p.s, value: p.value, limit: p.limit })),
      bodies: sim.frames.filter((f, i) => i % every === 0).map((f) => Array.from({ length: n }, (_, i) => bodyOutline(v, f, i).map((p) => [p.x, p.y]))) };
  },
  /** A line beside a road, by a table of stations and distances (right +), with its own fall from the road's level. */
  offset({ road, hz, vt = [], from = null, to = null, step = 2 }) {
    const al = alignmentOf(road), pr = buildProfile(road.pvis || []);
    const oa = buildOffsetAlignment({ id: 'oa1', name: '', parent: 'a1', hz, ...(vt.length ? { vt } : {}), ...(from !== null ? { from } : {}), ...(to !== null ? { to } : {}) }, al, pr);
    if (!oa.ok) return { ok: false, problems: oa.errors };
    const n = Math.max(1, Math.ceil((oa.S1 - oa.S0) / step)), pts = [];
    for (let i = 0; i <= n; i++) { const q = oa.atParentStation(oa.S0 + ((oa.S1 - oa.S0) * i) / n); if (q) pts.push([q.x, q.y, Number.isFinite(q.z) ? q.z : null, q.psta, q.off]); }
    return { ok: true, length: oa.length, pts };
  },
  /** The stakes of a road: every so many metres and at its curves, at the distances given. */
  stakes({ key, built, road, step = 20, offsets = [0], first = 1, prefix = '' }) {
    const al = alignmentOf(road), eg = grounds.get(key), fg = grounds.get(built);
    if (!al.ok) return { ok: false, problems: al.errors };
    return { ok: true, rows: stakeRows(al, { stations: stakeStations(al, { step }), offsets, first, prefix, design: (s, o, x, y) => fg.elevationAt(x, y, 1e-6), ground: (x, y) => eg.elevationAt(x, y, 1e-6) }) };
  },
  /** Where points measured are along a road. */
  pointsAlong({ built, road, points }) {
    const fg = grounds.get(built);
    return pointRows(alignmentOf(road), points.map((p) => ({ n: p[0], x: p[1], y: p[2], z: p[3] })), { design: (s, o, x, y) => fg.elevationAt(x, y, 1e-6) });
  },
  /** The cheapest way over the ground between two places, no steeper than asked. */
  route({ key, from, to, opts }) {
    const r = findRoute(grounds.get(key), xy(from), xy(to), { ...opts, forbid: (opts.forbid || []).map((p) => p.map(xy)), avoid: (opts.avoid || []).map((a) => ({ poly: a.pts.map(xy), factor: a.factor })) });
    return r.found ? { ...r, path: r.path.map((p) => [p.x, p.y, p.z]), profile: routeProfile(r.path).map((q) => [q.d, q.z]) } : { found: false, reason: r.reason };
  },
  /** How the lanes of a road turn through its curves. */
  superelevation({ road, step = 5 }) {
    const al = alignmentOf(road), c = road.corridor, lane = c.parts.L[0], plan = superPlan(al, { super: { ...c.super, on: true }, nc: lane.slope, lane: lane.w }), rows = [];
    const at = new Set([al.start, al.end]);
    for (let s = al.start; s < al.end; s += step) at.add(s);
    for (const q of plan.curves) for (const s of Object.values(q.stations)) if (s > al.start && s < al.end) at.add(s);
    for (const s of [...at].sort((a, b) => a - b)) { const q = slopesAt(plan, s, lane.slope); rows.push([s, q.L, q.R]); }
    return { rows, curves: plan.curves, problems: plan.problems };
  },
};
