// SPDX-License-Identifier: Apache-2.0
// What is asked after the works are drawn: a road against a standard, a slope from a line, points on a line or an arc, ore in the ground.
import { t } from 'app/i18n.js';
import { buildProfile } from 'app/profile.js';
import { STANDARDS, standardById, checkAlignment } from 'app/roadstd/roadstd.js';
import { elementRows } from 'app/alignment-table.js';
import { slopeToSurface, slopePolygon, longOffset, planLength } from 'app/feature-grade.js';
import { fitLine, fitCircle, arcAlignment } from 'app/survey-tools.js';
import { makeModel, idw, blockValues, ultimatePit, gradeTonnage, benchReport, schedule } from 'app/mining.js';
import { figures, figureLine, cleanLineCodes } from 'app/desckeys.js';
import { designStrings } from 'app/pv/pv-string.js';
import { U, xy, xyz, P3, grounds, alignmentOf } from './ground.js';

export default {
  standards() { return STANDARDS.filter((s) => s.status === 'entered').map((s) => ({ id: s.id, code: s.code, title: s.title, edition: s.edition, categories: s.categories.map((c) => ({ id: c.id, label: c.label })) })); },
  /** The parts of a road one after the other, and what a standard finds in it. */
  roadCheck({ road, standard, category }) {
    const al = alignmentOf(road), pr = (road.pvis || []).length > 1 ? buildProfile(road.pvis) : null;
    if (!al.ok) return { ok: false, problems: al.errors };
    const found = checkAlignment({ std: standardById(standard), cat: category, elements: al.elements, curves: pr ? pr.curves : [], grades: pr ? pr.grades : [], toM: 1 });
    return { ok: true, elements: elementRows(al).map((r, i) => ({ ...r, turn: al.elements[i].type === 'line' ? 0 : al.elements[i].ccw ? 1 : -1, into: al.elements[i].io || null })), grades: pr ? pr.grades.map((g) => [g.from, g.to, g.g]) : [],
      curves: pr ? pr.curves.map((c) => ({ kind: c.kind, L: c.L, K: c.K, g1: c.g1, g2: c.g2, sta: c.pvi?.sta ?? c.pvc ?? null })) : [],
      found: found.map((f) => { const s = f.at?.sta ?? 0, p = al.pointAt ? al.pointAt(s) : null; return { text: t(f.msg.key, { ...f.msg.vars, cite: f.cite }), sta: s, at: p ? [p.x, p.y] : null, severity: f.severity }; }) };
  },

  /** From a line with its levels: a berm beside it, and from there a slope until it meets the ground. */
  lineSlope({ key, line, side, width = 0, fall = 0, slope0, slope1 }) {
    const f = { pts: line.map(P3) }, s = grounds.get(key), step = Math.max(0.5, planLength(f) / 80);
    let edge = f;
    if (width > 0) { const o = longOffset(f, { side, off0: width, mode: 'slope', s0: -fall, spacing: step }); if (o.problem) return { ok: false, problem: o.problem }; edge = { pts: o.pts }; }
    const r = slopeToSurface(edge, s, { side, slope0, slope1, spacing: step });
    return { ok: !r.problem, problem: r.problem, edge: edge.pts.map(xyz), base: r.base.map(xyz), toe: r.pts.map(xyz), missed: r.missed, kinds: r.rays.map((q) => q.kind), whole: !!slopePolygon(r) };
  },

  /** The straight line or the arc nearest to points. */
  fit({ points, shape }) {
    const P = points.map((p) => ({ x: p[0], y: p[1] })), r = shape === 'arc' ? fitCircle(P) : fitLine(P);
    return r.ok && shape === 'arc' ? { ...r, pis: arcAlignment(r) } : r;
  },

  /** The lines a surveyor walked: points of one code joined, a new one at B, ended at E, closed at C; PC to PT a bend. */
  codedLines({ rows }) {
    const lc = { ...cleanLineCodes(null), pc: ['PC'], pt: ['PT'] };
    return figures(rows.map((r, i) => ({ n: i + 1, x: r[1], y: r[2], z: r[3], d: r[4] })), { lineCodes: lc }).map((f) => { const L = figureLine(f).map(xyz); return { code: f.code, pts: f.closed ? [...L, L[0]] : L, closed: f.closed, coded: f.coded }; });
  },
  /** How many panels in series and how many rows of them on each inverter. */
  strings(args) { return designStrings(args); },

  /** Ore between samples, in blocks, and the pit that pays most. */
  ore({ key, samples, origin, n, size, density, price, recovery, process, mining, slope, phases, plant, fleet, discount, inside }) {
    const [nx, ny, nz] = n, m = makeModel({ nx, ny, nz, size, origin, density }), s = grounds.get(key), air = new Uint8Array(nx * ny * nz);
    idw(m, samples.map((q) => ({ x: q[0], y: q[1], z: q[2], grade: q[3] })));
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const c = m.centre(i, j, 0), g = s.elevationAt(c[0], c[1], 1e-6);
      for (let k = 0; k < nz; k++) { const b = m.index(i, j, k); if (!Number.isFinite(g) || m.centre(i, j, k)[2] > g) { air[b] = 1; m.density[b] = 0; m.grade[b] = 0; } }
    }
    const money = { price, recovery, processCost: process, miningCost: mining }, factors = Array.from({ length: phases }, (_, i) => (phases === 1 ? 1 : 0.4 + (0.6 * i) / (phases - 1)));
    // (outside the lot asked nothing is worth digging, and what stands over a cone there holds it back)
    const out = inside ? inside.map((v) => !v) : null;
    const shut = (v) => { if (out) for (let k = 0; k < nz; k++) out.forEach((o, c) => { const b = c + nx * ny * k; if (o && !air[b]) v[b] = -1e15; }); return v; };
    const values = shut(blockValues(m, money));
    const pits = factors.map((factor) => ({ factor, result: ultimatePit(m, shut(blockValues(m, { ...money, price: price * factor })), { slope }) }));
    const last = pits[pits.length - 1].result, plan = plant > 0 || fleet > 0 ? schedule(m, pits, values, { oreCapacity: plant > 0 ? plant : Infinity, moveCapacity: fleet > 0 ? fleet : Infinity, discount }) : null;
    const top = Math.max(...m.grade), most = Array.from({ length: nx * ny }, () => -1);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) for (let k = 0; k < nz; k++) if (last.mined[m.index(i, j, k)] && !air[m.index(i, j, k)]) { most[i + nx * j] = k; break; }
    return { grade: Array.from(m.grade, (v) => Number(v.toPrecision(5))), air: Array.from(air), worth: Array.from(values, (v) => (v > 0 ? 1 : 0)), floor: most, value: last.value, ore: last.ore, waste: last.waste,
      tonnage: gradeTonnage(m, [0, 0.1, 0.25, 0.5, 0.75].map((f) => f * top), last.mined), benches: benchReport(m, last.mined, values).map((b) => ({ ...b, strip: Number.isFinite(b.strip) ? b.strip : null })),
      phases: pits.map((p) => ({ factor: p.factor, ore: p.result.ore, waste: p.result.waste, value: p.result.value })), plan: plan && { rows: plan.periods, npv: plan.npv, left: plan.unscheduled } };
  },
};
