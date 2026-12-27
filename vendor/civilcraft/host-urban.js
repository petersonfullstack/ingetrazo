// SPDX-License-Identifier: Apache-2.0
// A site laid out: parking lots, fences, walls, paths and steps, planting, watering, erosion control, what a lot allows and the sun on it.
import * as tin from 'app/tin.js';
import { layout, defaults as parkingDefaults, pickDrains, dishGrade } from 'app/parking.js';
import { streetAccess } from 'app/landscape/street.js';
import { build as buildFence, parts as fenceParts, schedule as fenceSchedule, clean as cleanFence, defaults as fenceDefaults } from 'app/fence/index.js';
import { hardDefaults, cleanHardscape, hardElements, patternLines, pathStrip, wallLayout, rampLayout, stepsLayout, pavingSurface, wallPatch } from 'app/landscape/hardscape.js';
import { swalePatch, gradeItems, slopeClasses, flowArrows } from 'app/landscape/grade.js';
import { bedFill, hedgeFill } from 'app/landscape/planting.js';
import { analyse, coverage, cleanIrrigation, GENERIC_HEADS, PIPE_SIZES } from 'app/landscape/irrigation.js';
import { drapedLength, planLength, planArea } from 'app/erosion.js';
import { envelope, allowedHeight, checkMasses, cleanZone } from 'app/zoning.js';
import { cleanMass, measureMass, levels as massLevels } from 'app/massing.js';
import { sunHours, facadeSummary, utcOffsetFor } from 'app/sunhours.js';
import { U, xy, xyz, grounds } from './ground.js';

const P2 = (p) => [p.x, p.y];
/** One thing of the site as solids: outlines in plan with the levels they go between. */
const solidsOf = (els) => els.flatMap((e) => (e.body.kind === 'prisms' ? e.body.list : [e.body]).map((b) => ({ pts: b.pts.map((q) => [q.x + e.at.x, q.y + e.at.y]), z0: b.z0 + e.at.z, z1: b.z1 + e.at.z })));
const patch = (r) => ({ problems: r.problems || [], region: r.region ? r.region.map((p) => [p.x, p.y]) : null, points: (r.points || []).map(xyz), breaklines: (r.breaklines || []).map((b) => b.pts.map(xyz)) });

export default {
  /** The stalls and the aisles that fit an outline. */
  parking({ key, pts, opts, streets = [], holes = [], drains = 0, fall = 1.5 }) {
    const B = pts.map(xy), r = layout(B, { ...parkingDefaults(U, { angle: opts.angle, traffic: opts.traffic }), ...opts, region: 'custom', holes: holes.map((h) => h.map(xy)), units: U }), at = r.stalls.length && streets.length ? streetAccess(r, streets.map((s) => s.map(xy))) : null;
    let dish = null, spots = [];
    if (drains > 0) { const s = grounds.get(key); spots = pickDrains(r, B, drains); dish = dishGrade(B, spots, { zAt: (x, y) => s.elevationAt(x, y, 1e-6), fallPct: fall, units: U }); }
    return { stalls: r.stalls.map((s) => ({ kind: s.kind, poly: s.poly.map(P2) })), aisles: r.aisles.map((a) => a.poly.map(P2)), access: r.accessAisles.map((a) => a.poly.map(P2)), islands: r.islands.map((a) => a.poly.map(P2)), counts: r.counts, area: r.area,
      unreached: at ? at.unreachableStalls.length ?? at.unreachableStalls : null, drains: spots.map(P2), dish: dish && { spots: dish.spots.map(xyz), cut: dish.cut, fill: dish.fill } };
  },
  parkingDefaults({ angle, traffic }) { return parkingDefaults(U, { angle, traffic }); },
  /** A fence along a line, piece by piece. */
  fence({ key, rec }) {
    const s = grounds.get(key), d = cleanFence({ ...fenceDefaults(U), ...rec, id: 'fc1', name: '', pts: rec.pts.map(xy) }, U);
    if (!d) return { ok: false };
    const L = buildFence(d, { zAt: (x, y) => s.elevationAt(x, y, 1e-6), units: U });
    return { ok: true, parts: fenceParts(L, { ...d, units: U }), stats: L.stats, problems: L.problems.map((p) => p.code), schedule: fenceSchedule(L, U).rows, panelThk: d.panelThk };
  },
  /** Paving, a path, a wall, a curb, a ramp or steps on the ground. */
  hard({ key, item }) {
    const s = grounds.get(key), base = hardDefaults(U)[item.kind], h = cleanHardscape([{ id: 'l1', name: '', ...base, ...item, pts: item.pts.map(xy) }], U)[0];
    if (!h) return { ok: false };
    const out = { ok: true, solids: solidsOf(hardElements({ hardscape: [h] }, s, U)) };
    if (h.kind === 'paving') Object.assign(out, { joints: patternLines(h, { max: 6000 }).map((l) => l.map(P2)), z0: pavingSurface(h, s).z0 });
    if (h.kind === 'path') { const p = pathStrip(h, s); Object.assign(out, { left: p.left.map(xyz), right: p.right.map(xyz), length: p.length, steepest: p.steepest, steep: p.steep.length }); }
    if (h.kind === 'wall') { const w = wallLayout(h, s, U); Object.assign(out, { length: w.length, maxHeight: w.maxHeight, faceArea: w.faceArea, volume: w.volume, engineer: !!w.engineer, steps: w.steps, stations: w.stations.map((q) => [q.s, q.ground, q.top, q.footing]) }); }
    if (h.kind === 'ramp') { const r = rampLayout(h, s, U); Object.assign(out, { rise: r.rise, length: r.length, grade: r.grade, landings: r.landings, need: r.need, good: r.ok, zs: r.zs, ze: r.ze }); }
    if (h.kind === 'steps') { const q = stepsLayout(h, s, U); Object.assign(out, { risers: q.n, riser: q.riser, going: q.going, rise: q.H, run: q.run, fits: q.fits, flights: q.flights }); }
    return out;
  },
  /** A mound, a ditch or the strip a retaining wall holds, as what is laid in the ground. */
  shaped({ key, item }) {
    const s = grounds.get(key), g = { id: 'l1', name: '', ...item, pts: item.pts.map(xy) };
    if (g.kind === 'swale') return patch(swalePatch(s, { fall: null, ...g }, U));
    if (g.kind === 'wall') return patch(wallPatch(cleanHardscape([{ ...hardDefaults(U).wall, ...g }], U)[0], s, U));
    return patch(gradeItems({ grading: [g] }, U)[0].patch(s));
  },
  slopes({ key, limits, spacing }) {
    const s = grounds.get(key), c = slopeClasses(s, limits);
    return { counts: c.counts, tris: c.tris.map((q) => ({ cls: q.cls, pts: q.pts.map((p) => [p.x, p.y, p.z ?? null]) })), arrows: flowArrows(s, spacing).map((a) => [a.x, a.y, a.ux, a.uy, a.slope]) };
  },
  /** Plants over an area or along a line. */
  plants({ pts, line = false, mix, spacing = null, pattern = 'triangular', angle = 0, rows = 1, gap = 0.5, species }) {
    const index = new Map(species.map((s) => [s.key, s])), P = pts.map(xy);
    const r = line ? hedgeFill({ id: 'h', name: '', pts: P, key: mix[0].key, spacing, rows, rowGap: gap }, index, U) : bedFill({ id: 'b', name: '', pts: P, mix, spacing, pattern, angle, seed: 1 }, index, U);
    return { pts: r.pts.map((p) => [p.x, p.y, p.key]), spacing: r.spacing, capped: !!r.capped };
  },
  heads() { return { heads: GENERIC_HEADS, sizes: PIPE_SIZES.filter((s) => s.system === 'm') }; },
  /** The watering of a garden: pressure, flow and minutes of each zone, and what gets wet. */
  watering({ key, irr, area }) {
    const s = grounds.get(key), I = cleanIrrigation(irr), a = analyse(I, U, (x, y) => s.elevationAt(x, y, 1e-6)), c = coverage(I, U, area.map(xy), {});
    return { zones: a.zones.map((z) => ({ id: z.id, name: z.name, heads: z.heads.length, flow: z.flow, need: z.atSupply ?? z.pressureNeed, pr: z.pr, minutes: z.minutes, problems: z.problems.map((p) => p.key) })), problems: a.problems.map((p) => p.key), bom: a.bom, covered: c.covered, double: c.double, dry: c.dry };
  },
  measured({ key, pts, closed }) { const s = grounds.get(key), P = pts.map(P2S), z = (x, y) => s.elevationAt(x, y, 1e-6); return { length: drapedLength(P, closed, z, 0.25) ?? planLength(P, closed), area: closed ? planArea(P) : 0 }; },
  /** What a lot allows, and the buildings on it against that. */
  zoning({ lot, zone, masses = [] }) {
    const parcel = { id: 'r1', name: '', pts: lot.map(xy) }, z = cleanZone({ parcel: 'r1', ...zone }, U), e = envelope(parcel, z), M = masses.map((m) => cleanMass({ ...m, pts: m.pts.map(xy) }, U)).filter(Boolean);
    const got = checkMasses(parcel, z, M);
    return { poly: e.poly ? e.poly.map(P2) : null, problem: e.problem, lotArea: e.lotArea, area: e.area, distances: e.distances, heights: e.poly ? e.poly.map((p) => { const h = allowedHeight(parcel, z, [p]); return Number.isFinite(h.height) ? h.height : null; }) : [],
      coverage: got.coverage, far: got.far, items: got.items.map((i) => ({ key: i.key, ok: i.ok, limit: i.limit, value: i.value, mass: i.mass || null })) };
  },
  mass({ key, mass }) {
    const s = grounds.get(key), m = cleanMass({ id: 'm1', name: '', ...mass, pts: mass.pts.map(xy) }, U);
    if (!m) return { ok: false };
    const r = measureMass(m, (x, y) => s.elevationAt(x, y, 1e-6));
    return r.ground ? { ok: true, z0: r.z0, zBottom: r.zBottom, fill: r.fill, cut: r.cut, levels: massLevels(m, r.z0) } : { ok: false };
  },
  /** Hours of sun on the ground round some buildings, and on their walls. */
  sun({ key, masses, lat, lon, days, zone, step = 30, cell = null, margin = null }) {
    const s = grounds.get(key), r = sunHours({ masses: masses.map((m) => ({ ...m, pts: m.pts.map(xy) })), terrain: null, lat, lon, days: days.map((date) => ({ date, utcOffset: typeof zone === 'number' ? zone : utcOffsetFor(date, zone) ?? 0 })), stepMin: step, ...(cell ? { cell } : {}), ...(margin ? { margin } : {}) }), g = r.ground;
    void s;
    return { daylight: r.daylight, x0: g.x0, y0: g.y0, cell: g.cell, nx: g.nx, ny: g.ny, hours: Array.from(g.hours, (v) => Number(v.toFixed(2))), walls: facadeSummary(r), facades: r.facades.map((f) => ({ mass: f.mass, name: f.name, normal: f.normal, length: f.length, mean: f.mean, floors: f.floors })) };
  },
  inside({ pts, at }) { const P = pts.map(xy); return at.map((p) => tin.pointInPoly(p[0], p[1], P)); },
};
const P2S = (p) => ({ x: p[0], y: p[1] });
