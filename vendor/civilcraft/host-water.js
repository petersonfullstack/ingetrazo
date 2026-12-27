// SPDX-License-Identifier: Apache-2.0
// Water: storm drains and sewers by gravity, mains under pressure, a basin that holds a storm back, rain on the ground and rivers.
import { t } from 'app/i18n.js';
import { analyzeNetwork, autoInverts, flowOrder } from 'app/pipes.js';
import { rationalFlows, sizePipes, hydraulicGrade, manningFull, partFull, idf as idfOf, PIPE_SIZES, HYDRO_DEFAULTS } from 'app/hydro.js';
import { route as routeStorm } from 'app/storm-route.js';
import { sewerFlows, sizeSewers, SEWER_DEFAULTS, SEWER_SIZES } from 'app/sewer.js';
import { solve as solveWater, extended, fireFlow, writeInp, readInp, cleanWater } from 'app/water.js';
import { scsHydrograph, rationalHydrograph, stageStorage, routePond, sizeOrifice, checkPond } from 'app/detention.js';
import { demFromSurface, findDepressions, alternatingBlock } from 'app/rain.js';
import { newRiver, sectionsAlong, setReachLengths, cleanStructures, ordered } from 'app/river.js';
import { solveStructures } from 'app/river-structures.js';
import { solve as solveRiver } from 'app/river-solve.js';
import { floodExtent } from 'app/river-extent.js';
import { unsteady } from 'app/river-unsteady.js';
import { U, xy, grounds, listed } from './ground.js';

const says = (prefix, list, vars = (p) => p) => list.map((p) => t(prefix + p.code, vars(p)));
const round = (v, n) => (Number.isFinite(v) ? Number(v.toFixed(n)) : '–');

export default {
  /** A network by gravity: its pipes sized, laid no shallower and no flatter than asked, and its water. */
  gravity({ key, net, kind, sizes = null, least = null, lasts = null }) {
    const s = grounds.get(key), storm = kind === 'storm', list = (sizes || (storm ? PIPE_SIZES : SEWER_SIZES).m).filter((d) => !least || d >= least);
    let N = { ...net, pipes: net.pipes.map((p) => ({ ...p, dia: p.fixed || list[0] })) }, flows = null;
    if (!flowOrder(N)) return { ok: false, problems: [t('pipes.loop.inv')] };
    const lay = () => { N = { ...N, pipes: autoInverts(N, s, U).pipes }; flows = storm ? rationalFlows(N, U) : sewerFlows(N, U); };
    lay();
    for (let k = 0; k < 6; k++) {   // a larger pipe lies deeper and may fall less: again until none changes
      const want = new Map((storm ? sizePipes(N, flows, U, { sizes: list }) : sizeSewers(N, flows, U, { sizes: list })).map((q) => [q.id, q.dia]));
      let same = true;
      N = { ...N, pipes: N.pipes.map((p) => { const d = p.fixed || Math.max(want.get(p.id) || p.dia, p.dia); if (d !== p.dia) same = false; return { ...p, dia: d }; }) };
      // (what comes out of a pipe goes on in one no smaller)
      for (const p of flowOrder(N)) { const up = Math.max(0, ...N.pipes.filter((q) => q.to === p.from).map((q) => q.dia)); if (!p.fixed && up > p.dia) { N.pipes.find((q) => q.id === p.id).dia = up; same = false; } }
      if (same) break;
      lay();
    }
    const an = analyzeNetwork(N, s, U), hg = storm ? hydraulicGrade(N, flows, U, s) : null, said = [...an.problems, ...flows.problems, ...(hg ? hg.problems : [])];
    const pipes = N.pipes.map((p) => {
      const a = an.pipes.get(p.id), f = flows.pipes.get(p.id) || {}, h = hg && hg.pipes.get(p.id), D = p.dia / 1000, full = manningFull(D, Math.max(a.slope || 0, 1e-9), (N.hydro || N.sewer || {}).n || 0.013, U);
      const yn = h ? h.yn : f.yn;
      return { id: p.id, from: p.from, to: p.to, dia: p.dia, invUp: p.invUp, invDn: p.invDn, len: a.len, slope: a.slope, cover: a.cover, Q: f.Q ?? null, cap: full.Q, V: h ? h.V : f.V ?? null, part: Number.isFinite(yn) ? yn / D : null, full: !!h?.full,
        tc: f.tc ?? null, area: f.CA ?? f.area ?? null, pop: f.P ?? null, hglUp: h?.hglUp ?? null, hglDn: h?.hglDn ?? null, ground: a.ground.map((q) => [q.t, q.g]) };
    });
    return { ok: true, pipes, structs: N.structures.map((q) => { const a = an.structs.get(q.id), h = hg && hg.structs.get(q.id); return { id: q.id, rim: a.rim, sump: a.sump, hgl: h ? h.hgl : null }; }),
      inlets: flows.inlets ? listed(flows.inlets) : {}, storm: storm ? this.stormOver(N, lasts) : null, problems: [...new Set(said.map((p) => p.msg || String(p)))] };
  },
  /** The same storm hour by hour, going down the pipes. */
  stormOver(net, lasts) {
    const r = routeStorm(net, U, lasts ? { duration: lasts } : {}), every = Math.max(1, Math.ceil(r.steps / 200));
    return { duration: r.duration, rain: r.rain, pipes: listed(r.pipes), outlets: r.outlets.map((o) => ({ id: o.id, peak: o.peak, at: o.tPeak, volume: o.q.reduce((a, b) => a + b, 0) * r.dt * 60, line: o.q.map((q, k) => [r.t[k], q * 1000]).filter((_, k) => k % every === 0) })) };
  },
  hydroDefaults() { return { storm: HYDRO_DEFAULTS(U), sewer: SEWER_DEFAULTS(U) }; },

  /** Mains under pressure: heads, pressures (kPa), flows (L/s), and the hours of a day. */
  mains({ water, hours = 0, sizes = null, vMax = 1.5, hydrant = null, hydrantFlow = 10 }) {
    const held = new Set(water.pipes.filter((p) => p.set).map((p) => p.id));
    let W = cleanWater(water, U), r = solveWater(W, U, {});
    for (let k = 0; sizes && k < 12; k++) {   // each pipe as small as its speed allows
      let same = true;
      W = { ...W, pipes: W.pipes.map((p) => {
        if (p.kind !== 'pipe' || held.has(p.id)) return p;
        const q = Math.abs(r.pipes.get(p.id).q) / 1000, d = sizes.find((s) => q / ((Math.PI * (s / 1000) ** 2) / 4) <= vMax) || sizes[sizes.length - 1];
        if (d !== p.d) same = false;
        return { ...p, d };
      }) };
      r = solveWater(W, U, {});
      if (same) break;
    }
    const name = (id) => W.nodes.find((n) => n.id === id)?.name || W.pipes.find((p) => p.id === id)?.name || id;
    const words = (list, u) => list.map((p) => t('wm.issue.' + p.code, { id: name(p.id), value: round(p.value, 1), limit: round(p.limit, 1), n: p.iterations ?? round((p.t || 0) / 3600, 0), u: p.code === 'fast' ? 'm/s' : 'kPa' }));
    const day = hours ? extended(W, U, { hours }) : null;
    return { ok: r.ok, nodes: listed(r.nodes), pipes: Object.fromEntries([...r.pipes].map(([id, p]) => [id, { ...p, d: W.pipes.find((q) => q.id === id).d }])), totals: r.totals, problems: [...words(r.problems), ...(day ? words(day.problems) : [])],
      day: day && day.steps.map((s) => ({ t: s.t / 3600, mult: s.mult, tanks: s.tanks, low: Math.min(...[...s.nodes.values()].map((n) => n.pressure).filter((p) => p !== null && p !== undefined)) })),
      fire: hydrant ? fireFlow(W, U, hydrant, { flow: hydrantFlow }) : null, inp: writeInp(W, U) };
  },
  readInp({ text }) { return readInp(text, U); },

  /** A basin that holds a storm back: its inflow, how much it holds by level, its outlets, and the storm through it. */
  basin({ inflow, storage, devices, target = null, top = null, size = false }) {
    const hy = inflow.method === 'scs' ? scsHydrograph(inflow) : rationalHydrograph(inflow), rows = stageStorage(storage), base = rows[0].z;
    let D = devices, sized = null;
    if (size && target) { sized = sizeOrifice(hy.q, hy.dt, rows, { target, base, devices: devices.filter((d) => d.kind !== 'orifice') }); D = [...devices.filter((d) => d.kind !== 'orifice'), { kind: 'orifice', invert: base, diameter: sized.diameter }]; }
    const still = Array(Math.ceil((72 * 60) / hy.dt)).fill(0), r = routePond([...hy.q, ...still], hy.dt, rows, D);   // (and on until it is empty)
    let n = r.q.length;
    while (n > hy.q.length && r.q[n - 1] < Math.max(1e-4, r.peakOut * 0.01)) n--;
    const checks = checkPond(r, { top, target }).map((c) => t('eg.prob.pond.' + c.code, { name: '', z: round(c.zMax, 2), by: round(c.by, 2), q: round((c.peakOut || 0) * 1000, 1), tg: round((c.target || 0) * 1000, 1), u: 'm', fu: 'L/s', h: c.drawdown ? round(c.drawdown / 60, 0) : '–', max: round((c.max || 0) / 60, 0), a: round((c.attenuation || 0) * 100, 0) }).replace(/^: /, ''));
    return { ok: true, dt: hy.dt, inflow: Array.from({ length: n }, (_, i) => [i * hy.dt, hy.q[i] || 0]), out: r.q.slice(0, n).map((q, i) => [i * hy.dt, q]), z: r.z.slice(0, n).map((z, i) => [i * hy.dt, z]), rows, sized, peakIn: r.peakIn, peakOut: r.peakOut, tPeak: r.tPeak, zMax: r.zMax, sMax: r.sMax, attenuation: r.attenuation, drawdown: r.drawdown, volume: r.volumeIn, checks };
  },

  /** The ground as a grid of heights, and its low places, that fill before the water runs on. */
  grid({ key, cell }) {
    const dem = demFromSurface(grounds.get(key), { cell, units: U, maxCells: 40000 });
    if (!dem) return { ok: false };
    const f = findDepressions(dem, { minDepth: 0.02 }), known = (v) => (Number.isNaN(v) ? null : Number(v.toFixed(4)));
    return { ok: true, nx: dem.nx, ny: dem.ny, cell: dem.cell, x0: dem.x0, y0: dem.y0, z: Array.from(dem.z, known), filled: Array.from(f.filled, known), label: Array.from(f.label),
      ponds: f.ponds.map((q) => ({ x: q.x, y: q.y, area: q.area, volume: q.volume, maxDepth: q.maxDepth, sill: q.sill })) };
  },
  /** A storm by blocks from the rain of a place: a / (t + b)^c. */
  storm({ idf, duration, step }) { return alternatingBlock((m) => idfOf(m, { idf }), duration, step).map((q) => [q.t, q.i]); },

  /** The water of a river at a flow, section by section, with a culvert or a bridge in it, and the flood on the ground. */
  river({ key, line, q, slope, regime = 'sub', opts, structures = [], flood = null }) {
    const s = grounds.get(key), centre = line.map(xy), model = newRiver({ units: U, centreline: centre });
    model.sections = sectionsAlong(s, centre, opts);
    if (model.sections.length < 2) return { ok: false, problems: [t('sx.su957.issue.fewsections')] };
    setReachLengths(model);
    model.regime = regime;
    // (one right at a section would be left out: it stands a hand past it)
    model.structures = cleanStructures(structures, U).map((g) => (model.sections.some((c) => Math.abs(c.rs - g.rs) < 0.05) ? { ...g, rs: g.rs + 0.1 } : g));
    model.profiles = [{ name: 'Q', q, changes: [], down: { type: 'normal', slope }, up: { type: 'normal', slope } }];
    const r = model.structures.length ? solveStructures(model) : solveRiver(model);
    if (!r.profiles.length) return { ok: false, problems: says('sx.su957.issue.', r.issues) };
    const P = r.profiles[0], rows = P.rows, ext = floodExtent(s, model, rows), secs = ordered(model);
    let wave = null;
    if (flood) {
      let u = null;   // (a step that does not come out is tried shorter, and other weights of the time before and after)
      for (const [part, theta] of [[1, 0.6], [4, 0.6], [2, 0.8], [6, 1], [20, 1]]) { u = unsteady({ ...model, structures: [] }, { inflow: flood.inflow, down: { type: 'normal', slope }, duration: flood.duration, dt: flood.dt / part, theta, every: flood.duration / 60 }); if (!u.flags?.noconv) break; }
      wave = { peaks: u.peaks, problems: [...says('river.un.issue.', u.issues), ...Object.keys(u.flags || {}).filter((k) => u.flags[k]).map((k) => t('river.un.flag.' + k))], frames: u.frames.map((f) => [f.t, f.q[0], f.q[f.q.length - 1]]) }; }
    const notes = {};
    for (const w of rows) for (const c of w.flags || []) notes[c] = (notes[c] || 0) + 1;
    return { ok: true, rows: rows.map((w) => ({ rs: w.rs, q: w.q, wse: w.wse, crit: w.crit, egl: w.egl, minZ: w.minZ, depth: w.depth, area: w.area, top: w.top, v: w.v, froude: w.froude })), sections: secs.map((c) => ({ rs: c.rs, line: c.line ? c.line.map((p) => [p.x, p.y]) : [], at0: c.lineAt0 || 0, pts: c.pts ? c.pts.map((p) => [p.o, p.z]) : c.points.map((p) => [p.o, p.z]) })),
      wet: ext.wet.map((w) => w.map((p) => [p.x, p.y])), area: ext.area, maxDepth: ext.maxDepth, structures: (P.structures || []).map((g) => ({ rs: g.rs, kind: g.kind, tw: g.tw, hw: g.hwWse, control: g.control, q: g.q, over: g.qRoad || 0, notes: (g.flags || []).map((c) => t('river.st.flag.' + c)) })), notes: [...says('sx.su957.issue.', r.issues), ...Object.entries(notes).map(([c, n]) => t('sx.su957.flag.' + c, { n }))], wave };
  },
  partFull({ y, D }) { return partFull(y, D); },
};
