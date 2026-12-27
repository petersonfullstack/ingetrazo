// SPDX-License-Identifier: Apache-2.0
// The calls core/civil.py makes: JSON in, JSON out. Lengths in metres, slopes
// as horizontal to vertical, grades as rise over run.
import * as i18n from 'app/i18n.js';
import * as tin from 'app/tin.js';
import { buildProfile, sampleSurface } from 'app/profile.js';
import { corridorPatch, defaultAssembly, courseQuantities } from 'app/corridor.js';
import { nominalWidths, findJunctions, padEnds, bodyOf, roadZAt, padZAt } from 'app/junction.js';
import { junctionCorners, laneZ, cornerPiece, turnWidenings } from 'app/junction-corner.js';
import { padPatch } from 'app/grading.js';
import { wallQuantities } from 'app/sides.js';
import { compareSurfaces } from 'app/surface-volume.js';
import { cellsInside, balanceLevel, planeOf } from 'app/earthwork.js';
import { buildSections, sampleStations, sampleLine, surfaceSection, cutFill } from 'app/sections.js';
import { massHaul } from 'app/masshaul.js';
import { planProfileSheets } from 'app/pp-sheets.js';
import { sectionSheets } from 'app/section-sheets.js';
import { alignmentFromPath, segmentsFromPoints } from 'app/alignment-from-line.js';
import { courses, parcelArea, perimeter, rightOfWay } from 'app/parcels.js';
import { readLandXml, scaleImport, writeLandXml } from 'app/landxml.js';
import { groundFromContours } from 'app/ground-surface.js';
import { U, xyz, P3, faces, grounds, alignmentOf } from './ground.js';
import road from './host-road.js';
import water from './host-water.js';
import survey from './host-survey.js';
import urban from './host-urban.js';
import other from './host-other.js';
import more from './host-more.js';

const EPS = 0.003;
let count = 0;

/** Several surfaces read as one: the last that has the place answers. */
class Laid {
  constructor(base) { this.base = base; this.over = []; }
  get bounds() { return this.base.bounds; }
  elevationAt(x, y, tol) {
    for (let i = this.over.length - 1; i >= 0; i--) {
      const o = this.over[i];
      if (x < o.x0 || x > o.x1 || y < o.y0 || y > o.y1) continue;
      const z = o.surface.elevationAt(x, y, tol);
      if (z !== null && tin.pointInPoly(x, y, o.region)) return z;
    }
    return this.base.elevationAt(x, y, tol);
  }
  lay(...given) { const o = this.made(...given); if (o) this.over.push(o); }
  made(region, points, breaklines, name = '') {
    const r = tin.buildSurface({ points, breaklines });
    if (!r.surface || !region || region.length < 3) return null;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const p of region) { x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y); }
    return { name, region, surface: r.surface, x0, y0, x1, y1 };
  }
}

/** The bands of a corridor between each two of its lines, with the kind of part each is. */
function bandsOf(info) {
  const kind = (code) => { const c = code.replace(/\d+$/, ''); return { LANE: 'lane', EOP: 'lane', SH: 'shoulder', FL: 'gutter', TOC: 'curb', BOC: 'curb', BC: 'curb', STRIP: 'strip', WALK: 'walk' }[c] || null; };
  const out = [];
  for (const side of ['L', 'R']) {
    const n = Math.min(...info.sections.map((s) => s.det[side].length)) - 1;   // without the daylight
    for (let k = 1; k < n; k++) {
      const rows = info.sections.map((s) => [s.det[side][k - 1], s.det[side][k]]);
      const part = kind(rows[0][1].code || '');
      if (part) out.push({ side, part, code: rows[0][1].code, inner: rows.map((r) => xyz(r[0])), outer: rows.map((r) => xyz(r[1])), open: rows.map((r) => !!r[1].open) });
    }
  }
  return out;
}

/** A corridor whose section is another from some stations on: each stretch by itself, one after the other. */
function patchOf(surf, al, pr, r, opts) {
  const base = { ...defaultAssembly(U), ...r.corridor, ...opts.extra }, spans = r.spans || [];
  if (!spans.length) return corridorPatch(surf, al, pr, base, opts);
  const first = Math.max(al.start, pr.start), end = Math.min(al.end, pr.end), cuts = spans.filter((s) => s.from > first + 1 && s.from < end - 1).sort((a, b) => a.from - b.from);
  const whole = [];
  for (let i = 0; i <= cuts.length; i++) {
    const asm = { ...base, ...(i ? { parts: cuts[i - 1].parts } : {}), from: i ? cuts[i - 1].from : first, to: i < cuts.length ? cuts[i].from - 0.02 : end };
    whole.push(corridorPatch(surf, al, pr, asm, { ...opts, ties: opts.ties.filter((q) => (q.end === 'start' ? !i : q.end === 'end' ? i === cuts.length : true)) }));
  }
  const good = whole.filter((t) => t.info.sections.length && t.region);
  if (good.length < whole.length) return whole.find((t) => !t.region) || whole[0];
  const half = (t, k) => { const n = t.region.length / 2; return k ? t.region.slice(n) : t.region.slice(0, n); };
  return { problems: [...new Set(whole.flatMap((t) => t.problems))], region: [...whole.flatMap((t) => half(t, 0)), ...whole.slice().reverse().flatMap((t) => half(t, 1))],
    points: whole.flatMap((t) => t.points), breaklines: whole.flatMap((t) => t.breaklines),
    info: { ...whole[0].info, sections: whole.flatMap((t) => t.info.sections), ties: whole.flatMap((t) => t.info.ties || []), courses: whole.flatMap((t) => t.info.courses || []), pieces: whole.map((t) => t.info) } };
}

/** The roads, where they meet, and the order they are laid in: each after those it joins. */
function network(roads) {
  const recs = [], byKey = new Map();
  for (const r of roads) {
    const al = alignmentOf(r);
    byKey.set(r.id, { r, al, pr: buildProfile(r.pvis || []) });
    if (al.ok && r.corridor.join !== false) recs.push({ key: r.id, alId: r.id, al, from: al.start, to: al.end, w: nominalWidths({ ...defaultAssembly(U), ...r.corridor }, U) });
  }
  const jn = findJunctions(recs, { units: U }), order = [], mark = new Map();
  const visit = (id) => {
    if (mark.has(id)) return;
    mark.set(id, 1);
    for (const j of jn) if (j.minor === id && mark.get(j.major) !== 1) visit(j.major);
    mark.set(id, 2); order.push(id);
  };
  for (const r of roads) visit(r.id);
  return { recs, byKey, jn, order };
}

/** The level of a road at a place on it. Where its edge runs askew between two sections the place may be past the end of one of them: there, that of its edge. */
function levelOf(info, al) {
  const exact = roadZAt(info, al), secs = info.sections;
  const across = (s, off) => {
    const a = s.det[off >= 0 ? 'R' : 'L'].slice(0, -1), o = Math.abs(off), far = a.map((q) => Math.hypot(q.x - a[0].x, q.y - a[0].y));
    for (let k = 1; k < a.length; k++) if (o <= far[k]) return a[k - 1].z + ((a[k].z - a[k - 1].z) * (o - far[k - 1])) / Math.max(far[k] - far[k - 1], 1e-9);
    return a[a.length - 1].z;
  };
  return (x, y) => {
    const z = exact(x, y), q = z === null ? al.stationOffset(x, y) : null;
    if (!q || q.outside) return z;
    const hi = Math.max(1, secs.findIndex((s) => s.sta >= q.sta)), a = secs[hi - 1], b = secs[hi];
    return across(a, q.off) + ((across(b, q.off) - across(a, q.off)) * Math.min(1, Math.max(0, (q.sta - a.sta) / Math.max(b.sta - a.sta, 1e-9))));
  };
}

/** Roads worked out before: a change to one leaves the others as they are. */
const roadsDone = new Map();
function remembered(k, make) {
  if (roadsDone.has(k)) { const v = roadsDone.get(k); roadsDone.delete(k); roadsDone.set(k, v); return v; }
  const v = make();
  roadsDone.set(k, v);
  if (roadsDone.size > 160) roadsDone.delete(roadsDone.keys().next().value);
  return v;
}

const API = {
  words({ locale, strings }) { i18n.init({ locale, strings }); return true; },

  ground({ key, pts, tris }) {
    if (grounds.size > 6) grounds.delete(grounds.keys().next().value);
    const s = pts.length ? faces(pts, tris) : null;
    if (s) grounds.set(key, s);
    return !!s;
  },
  knows({ key }) { return grounds.has(key); },

  heights({ key, at }) { const s = grounds.get(key); return at.map((p) => s.elevationAt(p[0], p[1], 1e-6)); },

  /** An alignment as a line with stations, its curves, its ticks. */
  alignment({ road, step = 20, seg = 2 }) {
    const al = alignmentOf(road);
    if (!al.ok) return { ok: false, problems: al.errors };
    const poly = al.polyline(seg);
    return { ok: true, length: al.length, start: al.start, end: al.end, line: poly.map((p) => [p.x, p.y, p.sta]),
      ticks: al.ticks(step).map((q) => ({ sta: q.sta, x: q.x, y: q.y, dir: q.dir })),
      curves: (al.curves || []).filter(Boolean).map((c) => ({ pi: c.pi, r: c.r, T: c.T, L: c.L, pc: c.pc ?? c.ts, pt: c.pt ?? c.st, delta: c.delta })),
      keys: al.keyStations().map((k) => ({ sta: k.sta, kind: k.kind || k.type || k.label || '' })) };
  },
  stationOf({ road, at }) { const al = alignmentOf(road); return al.ok ? at.map((p) => { const q = al.stationOffset(p[0], p[1]); return q ? { sta: q.sta, off: q.off, outside: !!q.outside } : null; }) : null; },
  pointAt({ road, stas }) { const al = alignmentOf(road); return al.ok ? stas.map((s) => { const p = al.pointAt(s); return [p.x, p.y, p.dir]; }) : null; },
  fromLine({ pts }) {
    const r = alignmentFromPath(segmentsFromPoints(pts.map((p) => ({ x: p[0], y: p[1] }))));
    return r.pis ? { ok: true, pis: r.pis.map((p) => ({ x: p.x, y: p.y, r: Number(p.r) || 0 })) } : { ok: false, problems: r.problems || r.errors || [] };
  },

  /** The ground under an alignment and its design profile. */
  profile({ key, road, step }) {
    const al = alignmentOf(road), s = grounds.get(key);
    if (!al.ok) return { ok: false, problems: al.errors };
    const pr = buildProfile(road.pvis || []);
    return { ok: true, start: al.start, end: al.end, ground: s ? sampleSurface(s, al, { step }).map((q) => [q.sta, q.z]) : [],
      design: pr.pvis.length >= 2 ? pr.sample(al.length / 200).map((q) => [q.sta, q.z]) : [], grades: pr.grades,
      curves: pr.curves.map((c) => ({ i: c.i, bvc: c.bvc, evc: c.evc, L: c.L, K: c.K, kind: c.kind, high: c.high || null, low: c.low || null })), problems: pr.errors,
      keys: al.keyStations().map((k) => k.sta) };
  },
  /** The ground along any line. */
  along({ key, line }) {
    const s = grounds.get(key), out = [];
    let d = 0;
    for (let i = 1; i < line.length; i++) {
      const a = { x: line[i - 1][0], y: line[i - 1][1] }, b = { x: line[i][0], y: line[i][1] }, L = Math.hypot(b.x - a.x, b.y - a.y);
      for (const run of surfaceSection(s, a, b, d, d + L)) out.push(run.map((q) => [q.o, q.z]));
      d += L;
    }
    return { length: d, runs: out };
  },

  /** The levels of each road where it meets one laid before it: there it is at the other's. { road: [[station, level, curve, the other or null]] } */
  levels({ roads }) {
    const { byKey, jn, order } = network(roads), done = new Map(), out = {};
    for (const id of order) {
      const { r, al } = byKey.get(id), P = (r.pvis || []).map((p) => [p.sta, p.z, p.L || 0, null]), last = P.length - 1;
      if (al.ok && P.length > 1) {
        for (const j of jn) {
          const other = j.minor === id && done.get(j.major), z = other ? other.elevationAt(j.staMajor) : null;
          if (z === null) continue;
          const sta = Math.min(Math.max(j.staMinor, P[0][0]), P[last][0] > P[0][0] ? P[P.length - 1][0] : j.staMinor);
          const near = P.findIndex((p) => Math.abs(p[0] - sta) < 4);
          if (near === 0 || near === P.length - 1) { P[near][1] = z; P[near][3] = j.major; } else if (near > 0) P[near] = [sta, z, 0, j.major];
          else { P.push([sta, z, 0, j.major]); P.sort((a, b) => a[0] - b[0]); }
        }
      }
      out[id] = P;
      done.set(id, buildProfile(P.map((p) => ({ sta: p[0], z: p[1], L: p[2] }))));
    }
    return out;
  },

  /** Every road and pad worked out on the ground, in the order they are laid: what each covers, its points and its lines. */
  site({ key, stamp = '', roads = [], pads = [] }) {
    const surf = new Laid(grounds.get(key)), out = [];
    const { recs, byKey, jn, order } = network(roads), done = new Map();
    const padHits = recs.flatMap((q) => padEnds(q, pads.filter((p) => p.pts.length >= 3), { units: U }).map((h) => ({ road: q.key, ...h })));
    for (const p of pads) {
      const t = padPatch(surf, { ...p, pts: p.pts.map((q) => ({ ...q })) });
      out.push({ id: p.id, kind: 'pad', problems: t.problems, region: t.region && t.region.map(xyz), points: [], breaklines: t.breaklines.map((b) => b.pts.map(xyz)),
        walls: t.info?.walls?.length ? { runs: t.info.walls.map((w) => ({ closed: !!w.closed, pts: w.pts.map((q) => [q.x, q.y, q.ox, q.oy, q.zPad, q.zGround]) })), q: wallQuantities(t.info.walls) } : null });
      if (t.region && !t.problems.length) surf.lay(t.region, t.points, t.breaklines, JSON.stringify(p));
    }
    for (const id of order) {
      const { r, al, pr } = byKey.get(id), c = r.corridor;
      const widenOf = (k) => { const q = recs.find((x) => x.key === k), x = byKey.get(k); return q && x ? turnWidenings(x.r.corridor, jn, k, { units: U, from: q.from, to: q.to }) : []; };
      const mine = widenOf(id), ties = [];
      for (const j of jn) {
        if (j.minor !== id) continue;
        const info = done.get(j.major), body = info && bodyOf(info);
        if (body) ties.push({ kind: 'road', id: j.major, name: '', end: j.end, inside: (x, y) => tin.pointInPoly(x, y, body.poly), zAt: levelOf(info, byKey.get(j.major).al), lines: body.lines });
      }
      for (const h of padHits) {
        if (h.road !== id) continue;
        const pad = pads.find((p) => p.id === h.pad);
        ties.push({ kind: 'pad', id: pad.id, name: '', end: h.end, inside: (x, y) => tin.pointInPoly(x, y, pad.pts), zAt: padZAt(pad), lines: [[...pad.pts, pad.pts[0]]] });
      }
      // a bend is laid in short stretches, so that it reads as a curve
      const extraStations = (al.curves || []).flatMap((q) => { const n = Math.ceil((q.st - q.ts) / Math.max(1, q.r * 0.1)); return Array.from({ length: Math.max(n - 1, 0) }, (_, i) => q.ts + ((q.st - q.ts) * (i + 1)) / n); });
      const openings = jn.filter((j) => j.major === id).flatMap((j) => j.openings), xs = r.pis.map((p) => p.x), ys = r.pis.map((p) => p.y);
      const under = surf.over.filter((o) => o.x1 > Math.min(...xs) - 60 && o.x0 < Math.max(...xs) + 60 && o.y1 > Math.min(...ys) - 60 && o.y0 < Math.max(...ys) + 60).map((o) => o.name);
      const name = remembered('name' + JSON.stringify([stamp, r, openings, ties.map((q) => [q.kind, q.id, q.end]), under]), () => 'r' + (count += 1));
      const wide = (r.widths || []).map((w) => ({ side: w.side, knots: [[w.from - Math.max(w.taper, 1e-3), 0], [w.from, w.extra], [w.to, w.extra], [w.to + Math.max(w.taper, 1e-3), 0]] }));
      const t = remembered(name, () => patchOf(surf, al, pr, r, { units: U, ties, openings, extra: { extraStations },
        widen: [...mine.map((w) => ({ side: w.side, knots: w.knots, jid: w.jid, approach: w.approach, turn: w.turn })), ...wide] }));
      const soft = new Set((t.info.pieces || [t.info]).flatMap((q) => q.super?.problems || []));   // a bend tilted too fast is worth saying, and is laid
      const wrong = t.problems.filter((q) => !soft.has(q)), item = { id, kind: 'road', problems: wrong, notes: (t.info.pieces || [t.info])[0].super?.problems || [], region: null };
      out.push(item);
      if (!t.info.sections.length) continue;
      done.set(id, t.info);
      const S = t.info.sections, last = S.length - 1, more = [], junctions = [];
      for (const j of jn) {
        if (j.minor !== id || !done.has(j.major) || wrong.length) continue;
        const set = c.returns?.[j.id] || {}, radius = Number.isFinite(set.r) ? set.r : Number.isFinite(c.radius) ? c.radius : 9;
        const cr = junctionCorners(j, recs.find((q) => q.key === j.major), recs.find((q) => q.key === id), { radius, radii: set.c || null,
          extra: (k, side, leg) => widenOf(k).find((w) => w.jid === j.id && w.approach === (leg === 'b' ? 'before' : 'after') && w.side === side)?.w || 0 });
        const zMinor = laneZ(t.info, al), zMajor = laneZ(done.get(j.major), byKey.get(j.major).al);
        for (const k of cr.corners) {
          const piece = k.radius > 0 ? cornerPiece(k, zMinor, zMajor, { inset: 0.03 }) : null;
          if (piece) more.push({ region: piece.region.map(xyz), points: piece.points.map(xyz), breaklines: piece.breaklines.map((b) => b.pts.map(xyz)), arc: piece.breaklines[0].pts.map(xyz), centre: [k.centre.x, k.centre.y], radius: k.radius,
            major: j.major, stations: [j.staMinor, j.staMajor], sides: [k.sideMinor, k.sideMajor], corner: [k.C.x, k.C.y] });
        }
        junctions.push({ id: j.id, major: j.major, at: [j.at.x, j.at.y], angle: j.angle, radius, problems: cr.problems.map((q) => q.code || String(q)) });
      }
      const body = bodyOf(t.info), dir = (i) => { const p = al.pointAt(S[i].sta), k = i ? 1 : -1; return [Math.cos(p.dir) * EPS * k, Math.sin(p.dir) * EPS * k]; };
      Object.assign(item, { region: t.region && t.region.map(xyz), ends: [dir(0), dir(last)], points: t.points.map(xyz),
        breaklines: t.breaklines.filter((b) => !/^DL_/.test(b.name)).map((b) => b.pts.map(xyz)), body: body.poly.map((p) => [p.x, p.y]), bands: (t.info.pieces || [t.info]).flatMap(bandsOf),
        more, junctions, stations: S.map((s) => s.sta), majors: jn.filter((j) => j.minor === id && done.has(j.major)).map((j) => j.major),
        pads: padHits.filter((h) => h.road === id).map((h) => h.pad), ties: (t.info.ties || []).map((q) => ({ kind: q.kind, id: q.id, from: q.from, to: q.to, dz: q.dz, len: q.len })),
        courses: courseQuantities(t.info).map((q) => ({ side: q.side, part: q.part, name: q.name, t: q.t, area: q.area, volume: q.volume })) });
      if (!wrong.length && order.indexOf(id) < order.length - 1) { const o = remembered('laid' + name, () => surf.made(t.region, t.points, t.breaklines, name)); if (o) surf.over.push(o); }
    }
    return { items: out, meets: jn.map((j) => ({ id: j.id, minor: j.minor, major: j.major, staMinor: j.staMinor, staMajor: j.staMajor, end: j.end })) };
  },

  /** The triangles over points and lines that may not be crossed. */
  mesh({ points = [], lines = [] }) {
    const r = tin.buildSurface({ points: points.map(P3), breaklines: lines.map((pts) => ({ pts: pts.map(P3) })) });
    if (!r.surface) return { pts: [], tris: [], problems: r.report.errors };
    const f = r.surface.toFaces();
    return { pts: f.pts.map(xyz), tris: f.faces, problems: [] };
  },

  /** Cut and fill between the ground and what is built over it, exact, triangle by triangle. */
  volume({ key, pts, tris }) {
    const top = pts.length ? faces(pts, tris) : null, s = grounds.get(key);
    const r = top && s ? compareSurfaces(s, top, { keep: false }) : { ok: false };
    return r.ok ? { cut: r.cut, fill: r.fill, area: r.area, maxCut: r.maxCut, maxFill: r.maxFill } : { cut: 0, fill: 0, area: 0, maxCut: 0, maxFill: 0 };
  },

  /** The level of a pad, tilted (gx, gy round cx, cy) or not, at which the cut, less what it loses, makes the fill: its own and that of its slopes. */
  balance({ key, pad, gx = 0, gy = 0, cx = 0, cy = 0, factor = 1 }) {
    const s = grounds.get(key), P = pad.pts, plan = planeOf({ cx, cy, gx, gy }), whole = Math.abs(tin.polyArea(P));
    const cells = cellsInside(s, P, { cell: Math.sqrt(whole / 1200) });
    if (!cells.length) return { ok: false };
    const first = balanceLevel([...cells], plan, { area: whole / cells.length, factor });
    const net = (z) => {
      const q = { ...pad, z, pts: P.map((p) => ({ ...p, z: plan(p.x, p.y, z) })) }, t = padPatch(s, q);
      if (t.problems.length) return null;
      const m = tin.buildSurface({ points: [], breaklines: t.breaklines });
      if (!m.surface) return null;
      const r = compareSurfaces(s, m.surface, { keep: false, region: [t.region.map((o) => ({ x: o.x, y: o.y }))] });
      return r.ok ? { z, d: r.cut * factor - r.fill, cut: r.cut, fill: r.fill } : null;
    };
    let a = net(first.z0);
    if (!a) return { ok: true, z: first.z0 };
    let best = a, b = null;
    for (let step = 0.25; step < 40 && !b; step *= 2) {   // spare earth: the pad may stand higher
      const q = net(a.z + (a.d > 0 ? step : -step));
      if (!q) break;
      if (Math.abs(q.d) < Math.abs(best.d)) best = q;
      if ((q.d > 0) !== (a.d > 0)) b = q; else a = q;
    }
    for (let i = 0; b && i < 9 && Math.abs(best.d) > Math.max(0.05, 0.002 * best.cut); i++) {
      const u = Math.min(0.9, Math.max(0.1, a.d / (a.d - b.d))), q = net(a.z + (b.z - a.z) * u);
      if (!q) break;
      if (Math.abs(q.d) < Math.abs(best.d)) best = q;
      if ((q.d > 0) === (a.d > 0)) a = q; else b = q;
    }
    return { ok: true, ...best };
  },

  /** Cross sections of the ground and of what is built, square to the alignment. */
  sections({ key, built, road, step = 20, left = 10, right = 10, factor = 1, extra = [] }) {
    const al = alignmentOf(road), eg = grounds.get(key), fg = grounds.get(built);
    if (!al.ok || !eg) return { ok: false };
    const set = buildSections({ alignment: al, ground: eg, design: fg || eg, sampling: { step, left, right, extra } });
    const rows = set.sections.map((s, i) => ({ sta: s.sta, a: [s.a.x, s.a.y], b: [s.b.x, s.b.y], ground: s.ground.map((r) => r.map((q) => [q.o, q.z])), design: s.design.map((r) => r.map((q) => [q.o, q.z])),
      cut: s.cut, fill: s.fill, cutVol: set.rows[i].cutVol, fillVol: set.rows[i].fillVol }));
    let haul = null;
    try { haul = massHaul(set.rows, { factor }); } catch (e) { haul = null; }
    return { ok: true, rows, haul: haul && { points: haul.points.map((q) => [q.sta, q.m]), balance: haul.balance, totals: haul.totals, spans: haul.spans } };
  },
  /** The sheets of a road: its plan over its profile, and its cross sections, as strokes, fills and texts in millimetres of paper. */
  sheets({ key, built, road, items, paper, scale, vex = 10, title, name, step = 20, half = 10, sections = true }) {
    const al = alignmentOf(road), pr = buildProfile(road.pvis || []), eg = grounds.get(key), sc = { mmPerUnit: 1000 / scale, label: '1:' + scale };
    if (!al.ok) return { sheets: [], notes: al.errors };
    const a = planProfileSheets({ layers: [], items }, { alignment: al, eg: sampleSurface(eg, al, {}), profile: pr, paper, scale: sc, vex, units: U, title, name });
    const set = sections ? buildSections({ alignment: al, ground: eg, design: grounds.get(built), sampling: { step, left: half, right: half, extra: [] } }) : null;
    const b = set ? sectionSheets(set, { paper, scale: { mmPerUnit: 1000 / Math.min(scale, 200), label: '1:' + Math.min(scale, 200) }, vex: 2, units: U, title, name }) : { sheets: [], notes: [] };
    return { sheets: [...a.sheets, ...b.sheets].map((s) => ({ w: s.w, h: s.h, views: s.views, chrome: s.chrome, chromeTexts: s.chromeTexts })), notes: [...a.notes, ...b.notes] };
  },
  /** One free section through the ground and what is built. */
  cross({ key, built, a, b }) {
    const A = { x: a[0], y: a[1] }, B = { x: b[0], y: b[1] }, L = Math.hypot(B.x - A.x, B.y - A.y);
    const g = surfaceSection(grounds.get(key), A, B, 0, L), d = surfaceSection(grounds.get(built), A, B, 0, L), c = cutFill(g, d);
    return { length: L, ground: g.map((r) => r.map((q) => [q.o, q.z])), design: d.map((r) => r.map((q) => [q.o, q.z])), cut: c.cut, fill: c.fill };
  },

  parcel({ pts }) { const P = pts.map((p) => ({ x: p[0], y: p[1], ...(p[2] ? { b: p[2] } : {}) })); return { area: parcelArea(P), perimeter: perimeter(P), courses: courses(P).map((c) => ({ kind: c.kind, length: c.kind === 'line' ? c.dist : c.L, dir: c.dir ?? c.chordDir ?? 0, R: c.R || 0 })) }; },
  wayOf({ road, left, right }) { const r = rightOfWay(alignmentOf(road), { left, right }); return r.ok ? { ok: true, pts: r.pts.map((p) => [p.x, p.y, p.b || 0]), area: r.area } : { ok: false, code: r.code }; },

  /** A LandXML file, in metres. */
  readXml({ text }) {
    const d = readLandXml(text), per = { foot: 0.3048, ussurveyfoot: 1200 / 3937, inch: 0.0254, millimeter: 0.001, centimeter: 0.01, kilometer: 1000, mile: 1609.344 };
    return scaleImport(d, per[String(d.linearUnit || 'meter').toLowerCase()] || 1);
  },
  writeXml({ name, surfaces, roads, date }) {
    return writeLandXml({ name, units: U, surfaces: surfaces.map((s) => ({ name: s.name, surface: tin.surfaceFromFaces(s).surface })), date: new Date(date),
      alignments: roads.map((r) => ({ name: r.id, alignment: alignmentOf(r), profile: { name: r.id, profile: buildProfile(r.pvis) } })).filter((a) => a.alignment.ok) });
  },
  contours({ lines, opts }) { const r = groundFromContours(lines.map((l) => ({ pts: l.map(P3) })), opts || {}); const f = r.surface && r.surface.toFaces(); return { pts: f ? f.pts.map(xyz) : [], tris: f ? f.faces : [], issues: r.issues }; },
};

Object.assign(API, road, water, survey, urban, other, more);

export function call(name, args) { return JSON.stringify(API[name](JSON.parse(args))); }
