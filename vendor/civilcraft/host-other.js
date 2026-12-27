// SPDX-License-Identifier: Apache-2.0
// Railways, power lines, buried services, radio, solar fields, open pits and soils.
import { buildProfile } from 'app/profile.js';
import { corridorPatch } from 'app/corridor.js';
import { railDefaults, cleanRail, cantPlan, cantAt, trackQuantities, baseOf, RAIL_PROFILES } from 'app/rail.js';
import { trackChecks, curvatureAt } from 'app/rail-checks.js';
import { sweep, envelopeEdges, check as clearanceCheck } from 'app/rail-clearance.js';
import { placeTurnout } from 'app/rail-turnouts.js';
import { solveSection, stringingTable, conductorLoad } from 'app/powerline/sag.js';
import { exampleRules } from 'app/powerline/model.js';
import { starterLibrary } from 'app/powerline/library.js';
import { crossings, trench, runLength } from 'app/utilnet.js';
import { losProfile, linkBudget, mastHeightFor, availability, fibreRoute, fibreBudget, coverage } from 'app/telecom.js';
import { planGround } from 'app/solar.js';
import { rampRoute, slopeWithRamp } from 'app/pit-geom.js';
import { bishop, sectionProfile, cleanBoring, settlement, elasticCentre, timeCurve } from 'app/geotech.js';
import { U, xy, xyz, grounds, alignmentOf } from './ground.js';

const P2 = (p) => [p.x, p.y];
const railOf = (road, given) => cleanRail({ ...railDefaults(U), ...given, on: true }, U);

export default {
  /** A railway on its line: what is laid in the ground, its rails and sleepers, its cant and what is wrong with it. */
  railway({ key, road, rail: given, speed, slow = null, cut, fill, turnouts = [], obstacles = [], clearance = null }) {
    const s = grounds.get(key), al = alignmentOf(road), pr = buildProfile(road.pvis || []), rail = railOf(road, given);
    if (!al.ok) return { ok: false, problems: al.errors };
    const t = corridorPatch(s, al, pr, { cut, fill, step: 5, rail: { ...rail, speed, minSpeed: slow, id: 'a1', name: '' } }, { units: U }), S = t.info.sections, W = (q, o, z) => [q.track.p.x + q.track.r.x * o, q.track.p.y + q.track.r.y * o, q.track.z0 + z];
    if (!S.length) return { ok: false, problems: t.problems };
    const plan = cantPlan(al, rail, { speed, minSpeed: slow, units: U, id: 'a1', name: '' }), checks = trackChecks(al, pr, rail, { speed, units: U, id: 'a1', name: '', plan });
    const n = S[0].track.shape.tracks.length, bed = [];
    for (const q of S) bed.push([...q.track.shape.top.L.slice().reverse(), ...q.track.shape.top.R.slice(1)].map((p) => [...W(q, p.o, p.z), p.code]));
    const Q = trackQuantities(S, rail, U), at = (sta) => { let k = 1; while (k < S.length - 1 && S[k].sta < sta) k++; const a = S[k - 1], b = S[k], f = Math.min(1, Math.max(0, (sta - a.sta) / Math.max(b.sta - a.sta, 1e-9))); return { a, b, f }; };
    const sleepers = [];
    for (let k = 0; k < n; k++) for (let sta = S[0].sta + rail.sleeper.spacing / 2; sta < S[S.length - 1].sta; sta += rail.sleeper.spacing) {
      const { a, b, f } = at(sta), p = (i) => { const u = a.track.shape.tracks[k].sleeper[i], v = b.track.shape.tracks[k].sleeper[i], x = W(a, u.o, u.z), y = W(b, v.o, v.z); return x.map((c, j) => c + (y[j] - c) * f); };
      sleepers.push([p(0), p(1)]);
    }
    const zAt = (sta) => pr.elevationAt(Math.min(pr.end, Math.max(pr.start, sta)));
    const placed = turnouts.map((q, i) => placeTurnout(al, { id: 't' + i, name: q.name, n: q.n, gauge: rail.gauge / 1000, side: q.side, switchLength: q.length ?? 11, switchAngle: q.angle ?? 0.0163, station: q.station, spacing: q.spacing || 0 }, { units: U, rail })).map((q) => (q.ok ? { ok: true, rails: q.rails.map((r) => r.map((p, i) => [p.x, p.y, zAt(q.stas[Math.min(i, q.stas.length - 1)])])), toe: q.toeSta, end: q.endSta, speed: q.speed, R: q.R } : { ok: false }));
    let clear = null;
    if (clearance) { const cl = { outline: clearance.outline, length: 20, bogie: 14, step: 0, platform: { side: '' } }, rows = sweep(al, { ...cl, points: [], on: true }, { units: U, base: baseOf(rail), cantAt: (sta) => cantAt(plan, sta), curvatureAt: (sta) => curvatureAt(al, sta), tracks: S[0].track.shape.tracks.map((q) => q.c), step: 5 }), e = envelopeEdges(rows), c = clearanceCheck(al, rows, { obstacles: obstacles.map((o) => ({ ...o, pts: o.pts.map((p) => ({ x: p[0], y: p[1], z: p[2] ?? null })) })), zAt, centres: n > 1 ? rail.centres : 0, units: U }); clear = { left: e.left.map(P2), right: e.right.map(P2), top: Math.max(...rows.map((r) => r.top)), warnings: c.warnings.map((w) => w.text.replace(/^: /, '')) }; }
    return { ok: true, problems: t.problems, region: t.region.map(xyz), points: t.points.map(xyz), breaklines: t.breaklines.filter((b) => !/^DL/.test(b.name)).map((b) => b.pts.map(xyz)), stations: S.map((q) => q.sta), bed,
      rails: Array.from({ length: n }, (_, k) => [0, 1].map((j) => S.map((q) => W(q, q.track.shape.tracks[k].rails[j].o, q.track.shape.tracks[k].rails[j].z)))).flat(), sleepers, head: RAIL_PROFILES[rail.rail], quantities: Q,
      cant: S.map((q) => [q.sta, q.track.E]), curves: plan.curves.map((c) => ({ i: c.i, R: c.R, cant: c.cant, eq: c.eq, deficiency: c.deficiency })), warnings: [...new Set([...plan.warnings, ...checks.warnings].map((w) => w.text.replace(/^: /, '')))], turnouts: placed, clear };
  },

  conductors() { return starterLibrary().filter((i) => i.kind === 'conductor'); },
  /** The wires of a power line, dead end to dead end: tension and sag in the everyday, wind and hot cases. */
  wires({ conductor, spans, rules = 'mild', hot = null, wind = null, pct = null, temps = [0, 10, 20, 30, 40, 50] }) {
    const R = exampleRules(rules), cases = R.cases.map((c) => ({ ...c, temp: c.id === 'hot' && hot !== null ? hot : c.temp, wind_Pa: c.id === 'wind' && wind !== null ? wind : c.wind_Pa })), limits = R.limits.map((l) => (l.caseId === 'ed' && pct ? { ...l, pct } : l));
    const r = solveSection(conductor, spans, cases, limits);
    if (!r.ok) return { ok: false };
    const one = (c) => ({ H: c.H, w: c.w, wh: c.wh, wv: c.wv, Tmax: c.Tmax, pct: c.pctRts, spans: c.spans.map((q, i) => ({ sag: q.sag, length: q.length, line: Array.from({ length: 25 }, (_, k) => { const x = (spans[i].L * k) / 24; return [x, q.yAt(x)]; }) })) });
    return { ok: true, Lr: r.Lr, governing: cases.find((c) => c.id === r.governing)?.name || r.governing, cases: Object.fromEntries(cases.map((c) => [c.id, { name: c.name, ...one(r.cases[c.id]) }])), stringing: stringingTable(conductor, spans, r.ref, temps).map((q) => ({ temp: q.temp, H: q.H, sags: q.spans.map((p) => p.sag) })), load: conductorLoad(conductor, cases[1]) };
  },

  /** A buried pipe or cable: its trench, and what it crosses. */
  service({ key, run, others = [], clear = 0.3, bedding = 0.1, room = 0.15, slope = 0 }) {
    const s = grounds.get(key), R = { ...run, id: 'ur1', pts: run.pts.map(xy) }, all = [R, ...others.map((o, i) => ({ ...o, id: 'ur' + (i + 2), pts: o.pts.map(xy) }))], z = (x, y) => s.elevationAt(x, y, 1e-6);
    return { length: runLength(R), trench: trench(R, U, { bedding, clearance: room, slope }), crossings: crossings(all, U, { zAt: z, minClear: clear }).filter((c) => c.a === 'ur1' || c.b === 'ur1').map((c) => ({ other: Number((c.a === 'ur1' ? c.b : c.a).slice(2)) - 2, x: c.x, y: c.y, clear: c.clear, flag: c.flag || null })) };
  },
  fibre({ pts, alpha, budget }) { const r = fibreRoute(pts.map(xy), {}); return { ...r, ...fibreBudget({ lengthKm: r.cable / 1000, alpha, splices: r.splices, budget }) }; },

  /** A radio link between two masts over the ground. */
  link({ line, hA, hB, f, clutter = 0, power, gain, sensitivity }) {
    const T = line.map((p) => ({ d: p[0] / 1000, z: p[1] })), r = losProfile(T, { hA, hB, f, clutter }), b = linkBudget({ pt: power, gt: gain, gr: gain, lossCableA: 1, lossCableB: 1, dKm: r.length, fMHz: f * 1000, sensitivity });
    return { clear: r.clear, min: r.min, samples: r.samples.map((q) => [q.d * 1000, q.line, q.obstruction, q.F1]), budget: b, need: mastHeightFor(T, { hB, f, clutter }), outage: availability({ dKm: r.length, fGHz: f, fadeMargin: b.margin }) };
  },
  /** What a mast covers, as the power received over a grid. */
  covered({ key, at, height, f, power, gain, sensitivity, radius, step }) {
    const s = grounds.get(key), r = coverage((x, y) => s.elevationAt(x, y, 1e-6) ?? NaN, { x: at[0], y: at[1], h: height }, { f, pt: power, gt: gain, gr: 0, sensitivity, radius, step, samples: 16 });
    return { nx: r.nx, ny: r.ny, x0: r.x0, y0: r.y0, step: r.step, power: Array.from(r.pr, (v) => (Number.isNaN(v) ? null : Number(v.toFixed(1)))), covered: r.covered };
  },

  /** Tables of solar modules over a field, each row as near to the last as its winter shadow lets it. */
  solar({ key, pts, site, opts }) {
    const r = planGround({ ground: grounds.get(key), polygon: pts.map(xy), units: U, site, ...opts });
    return r.ok ? { ok: true, tables: r.tables.map((t) => ({ corners: t.corners, pile: t.pileMax, slope: t.slopeDeg })), modules: r.modules, kwp: r.kwp, pitch: r.pitch, flat: r.flatPitch, skipped: r.skipped, azimuth: r.azimuth, wp: r.module.wp } : { ok: false };
  },

  /** The road down the walls of a pit whose benches are given as outlines, from the top. */
  haulRoad({ benches, height, grade, width, floor, cell }) {
    const all = benches.flat(), x0 = Math.min(...all.map((p) => p[0])) - cell, y0 = Math.min(...all.map((p) => p[1])) - cell, nx = Math.ceil((Math.max(...all.map((p) => p[0])) - x0) / cell) + 1, ny = Math.ceil((Math.max(...all.map((p) => p[1])) - y0) / cell) + 1, nz = benches.length;
    const model = { nx, ny, nz, size: [cell, cell, height], origin: [x0, y0, floor], index: (i, j, k) => i + nx * (j + ny * k) }, mined = new Uint8Array(nx * ny * nz);
    const inside = (x, y, P) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if (P[i][1] > y !== P[j][1] > y && x < ((P[j][0] - P[i][0]) * (y - P[i][1])) / (P[j][1] - P[i][1]) + P[i][0]) c = !c; return c; };
    benches.forEach((P, b) => { const k = nz - 1 - b; for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) if (inside(x0 + (i + 0.5) * cell, y0 + (j + 0.5) * cell, P)) mined[model.index(i, j, k)] = 1; });
    const r = rampRoute(model, mined, { grade, width });
    return { pts: r.pts, length: r.length, drop: r.drop, flags: r.flags };
  },
  wallWithRoad({ slope, height, width }) { return slopeWithRamp(slope, height, width); },

  /** How safe a slope is against sliding on one circle, by two methods. */
  slip({ ground, layers, water = null, kh = 0, floor, circle }) {
    const geom = { ground: ground.map((p) => ({ x: p[0], z: p[1] })), layers, floor, ...(water ? { water: water.map((p) => ({ x: p[0], z: p[1] })) } : {}) }, c = { xc: circle[0], zc: circle[1], R: circle[2] };
    const r = bishop(geom, c, { slices: 80, kh }), plain = bishop(geom, c, { method: 'ordinary', slices: 80, kh });
    return { ok: r.ok, fs: r.fs, ordinary: plain.ok ? plain.fs : null, xl: r.xl, xr: r.xr };
  },
  /** The soils between borings along a line. */
  strata({ borings, line, width }) {
    const B = borings.map((b, i) => cleanBoring({ id: 'b' + (i + 1), ...b }, U)).filter(Boolean), r = sectionProfile(B, line.map(xy), { width });
    return { length: r.length, borings: r.borings, strata: r.strata.map((s) => ({ unit: s.unit, polygons: s.polygons.map((p) => p.map((q) => [q.sta, q.z])) })), ground: r.ground.map((q) => [q.sta, q.z]), water: (r.water || []).map((q) => [q.sta, q.z]) };
  },
  /** How much a loaded rectangle goes down, at once and with the years. */
  sinks({ layers, load, water, ground, drain = null, cv = null, years = 10 }) {
    const r = settlement({ layers, load, water, ground, step: 0.25 }), t = cv && drain ? timeCurve(r.consolidation ?? r.sc ?? 0, drain, cv, years) : null;
    return { ...r, curve: t };
  },
  elastic({ q, B, L, E, nu }) { return elasticCentre(q, B, L, E, nu); },
};
