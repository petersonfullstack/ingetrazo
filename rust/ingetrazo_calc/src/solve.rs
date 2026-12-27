// SPDX-License-Identifier: GPL-3.0-or-later
//! The structure put together, solved and read back.
//!
//! Every point has six movements; what a support, a rigid floor, a rigid end
//! or a resting edge says about them is written as rows of a table that turns
//! the free movements into all of them, so nothing is held by penalties.

use crate::element::{Axes, Bar, M12, Tri, V12, axes, release, to_global, to_local};
use crate::mesh::{Mesh, NEAR, build};
use crate::model::{Analysis, Load, Model, Refusal, Second, Set, V3, add, cross, dot, mul, norm, refuse, sub};
use faer::linalg::solvers::Solve;
use faer::sparse::linalg::solvers::Llt;
use faer::sparse::{SparseColMat, Triplet};
use faer::{Mat, Side};
use rayon::prelude::*;
use std::collections::HashMap;

const G: f64 = 9.806_65;
type Row = Vec<(usize, f64)>;

/// A stretch of a bar between two points of the mesh.
struct Stretch {
    member: usize,
    nodes: [usize; 2],
    /// From each point to the axis, global.
    arms: [V3; 2],
    /// Where it starts, m from the start of the bar's axis.
    from: f64,
    l: f64,
    release: [Option<f64>; 12],
}

struct Loads {
    /// On the points, global, 6 each.
    nodes: Vec<f64>,
    /// On each stretch, local, as the ends held would feel them.
    bars: Vec<V12>,
    /// The same loads, to follow the forces between the ends.
    lines: Vec<Vec<(f64, f64, V3, V3)>>,
    points: Vec<Vec<(f64, [f64; 6])>>,
    strains: Vec<[f64; 3]>,
    /// All that was put on: forces, and moments about the origin.
    total: [f64; 6],
    settle: Vec<f64>,
}

pub struct Frame {
    pub model: Model,
    pub mesh: Mesh,
    stretches: Vec<Stretch>,
    turn: Vec<Axes>,
    rows: Vec<Row>,
    free: usize,
    index: HashMap<String, usize>,
    masters: Vec<(usize, V3)>,
    cases: Vec<Loads>,
}

pub struct Solved {
    pub id: String,
    /// Movements of every point, 6 each.
    pub u: Vec<f64>,
    /// Forces at the ends of each stretch, local.
    pub ends: Vec<V12>,
    pub applied: [f64; 6],
    /// Support by support, 6 each.
    pub reactions: Vec<[f64; 6]>,
    pub turns: usize,
}

#[derive(Debug, Clone, Default)]
pub struct Station {
    pub x: f64,
    /// N, Vy, Vz, T, My, Mz: tension positive; My positive with the bottom
    /// (the side away from local z) pulled; V the slope of M.
    pub f: [f64; 6],
    /// Movement of the axis, local.
    pub u: V3,
}

fn moment(at: V3, f: V3) -> V3 {
    cross(at, f)
}

impl Frame {
    pub fn new(model: Model) -> Result<Frame, Refusal> {
        model.check()?;
        let mesh = build(&model)?;
        let index: HashMap<String, usize> =
            model.nodes.iter().enumerate().map(|(i, n)| (n.id.clone(), i)).collect();
        let points = mesh.at.len();

        // What each point follows.
        let mut follow: Vec<Option<(usize, V3)>> = vec![None; points];
        let mut stretches = Vec::new();
        let mut turn = Vec::new();
        for (k, m) in model.members.iter().enumerate() {
            let on = &mesh.along[k];
            let (a, b) = (mesh.at[on[0].1], mesh.at[on[on.len() - 1].1]);
            let whole = norm(sub(b, a));
            let start = add(a, m.offset[0]);
            let end = add(b, m.offset[1]);
            turn.push(axes(start, end, m.up));
            let l = norm(sub(end, start));
            // Points within the rigid ends move with the node there.
            let mut kept: Vec<(f64, usize)> = Vec::new();
            let last = on.len() - 1;
            for (q, &(t, n)) in on.iter().enumerate() {
                let t = t / whole * l;
                if q == 0 || q == last {
                    kept.push((t, n));
                } else if t < m.rigid[0] + NEAR || t > l - m.rigid[1] - NEAR {
                    let to = if t < m.rigid[0] + NEAR { on[0].1 } else { on[last].1 };
                    let to = follow[to].map_or(to, |(root, _)| root);
                    if follow[n].is_none() && to != n {
                        for q in follow.iter_mut().flatten().filter(|q| q.0 == n) {
                            *q = (to, add(q.1, sub(mesh.at[n], mesh.at[to])));
                        }
                        follow[n] = Some((to, sub(mesh.at[n], mesh.at[to])));
                    }
                } else {
                    kept.push((t, n));
                }
            }
            let x = turn[k][0];
            for w in kept.windows(2) {
                let first = w[0].1 == on[0].1;
                let end = w[1].1 == on[last].1;
                let p = if first { m.rigid[0] } else { w[0].0 };
                let q = if end { l - m.rigid[1] } else { w[1].0 };
                let arm = |s: f64, n: usize| sub(add(start, mul(x, s)), mesh.at[n]);
                let mut r = [None; 12];
                if first {
                    r[..6].copy_from_slice(&m.release[0]);
                }
                if end {
                    r[6..].copy_from_slice(&m.release[1]);
                }
                stretches.push(Stretch {
                    member: k,
                    nodes: [w[0].1, w[1].1],
                    arms: [arm(p, w[0].1), arm(q, w[1].1)],
                    from: p,
                    l: q - p,
                    release: r,
                });
            }
        }

        let mut held = vec![[false; 6]; points];
        for s in &model.supports {
            if follow[index[&s.node]].is_some() {
                return refuse("support-inside", &s.node);
            }
            for d in 0..6 {
                held[index[&s.node]][d] |= s.fix[d];
            }
        }

        // The free movements: those of the points, then those of the floors.
        let mut rows: Vec<Row> = vec![Vec::new(); 6 * points];
        let mut free = 0;
        let mut masters = Vec::new();
        let mut floor_of: Vec<Option<usize>> = vec![None; points];
        for (k, f) in model.floors.iter().enumerate() {
            let named: Vec<usize> = f.nodes.iter().map(|n| index[n]).collect();
            let mut mid = [0.0, 0.0, f.z];
            let mut count = 0.0;
            for n in 0..points {
                let of = if named.is_empty() { (mesh.at[n][2] - f.z).abs() < NEAR } else { named.contains(&n) };
                if of && follow[n].is_none() && !(held[n][0] || held[n][1] || held[n][5]) {
                    if let Some(other) = floor_of[n].replace(k) {
                        return refuse("floor-shared", format!("{} {}", model.floors[other].id, f.id));
                    }
                    mid[0] += mesh.at[n][0];
                    mid[1] += mesh.at[n][1];
                    count += 1.0;
                }
            }
            if count == 0.0 {
                return refuse("floor-empty", &f.id);
            }
            mid[0] /= count;
            mid[1] /= count;
            masters.push((free, mid));
            free += 3;
        }
        for &(under, own) in &mesh.resting {
            follow[own] = Some((under, [f64::NAN; 3]));
        }
        for n in 0..points {
            if follow[n].is_some() {
                continue;
            }
            for d in 0..6 {
                rows[6 * n + d] = match (held[n][d], floor_of[n], d) {
                    (true, ..) => Vec::new(),
                    (_, Some(k), 0) => {
                        vec![(masters[k].0, 1.0), (masters[k].0 + 2, masters[k].1[1] - mesh.at[n][1])]
                    }
                    (_, Some(k), 1) => {
                        vec![(masters[k].0 + 1, 1.0), (masters[k].0 + 2, mesh.at[n][0] - masters[k].1[0])]
                    }
                    (_, Some(k), 5) => vec![(masters[k].0 + 2, 1.0)],
                    _ => {
                        free += 1;
                        vec![(free - 1, 1.0)]
                    }
                };
            }
        }
        // The rigid ends first: a resting edge may lie on one.
        for resting in [false, true] {
            for n in 0..points {
                let Some((to, arm)) = follow[n] else { continue };
                if arm[0].is_nan() != resting {
                    continue;
                }
                for d in 0..6 {
                    let mut row = rows[6 * to + d].clone();
                    if resting && d > 2 {
                        free += 1;
                        row = vec![(free - 1, 1.0)];
                    } else if !resting && d < 3 {
                        // u + θ × arm
                        let (p, q) = ((d + 1) % 3, (d + 2) % 3);
                        row.extend(rows[6 * to + 3 + p].iter().map(|(c, v)| (*c, v * arm[q])));
                        row.extend(rows[6 * to + 3 + q].iter().map(|(c, v)| (*c, -v * arm[p])));
                    }
                    rows[6 * n + d] = row;
                }
            }
        }

        let mut frame =
            Frame { model, mesh, stretches, turn, rows, free, index, masters, cases: Vec::new() };
        frame.cases = (0..frame.model.cases.len()).map(|c| frame.loads(c)).collect::<Result<_, _>>()?;
        Ok(frame)
    }

    pub fn unknowns(&self) -> usize {
        self.free
    }

    fn triangle(&self, k: usize) -> (Tri, &Axes) {
        let piece = &self.mesh.triangles[k];
        let r = &self.mesh.axes[piece.slab];
        let p = piece.nodes.map(|n| {
            let v = to_local(r, sub(self.mesh.at[n], self.mesh.at[piece.nodes[0]]));
            [v[0], v[1]]
        });
        (Tri { p }, r)
    }

    fn put(&self, out: &mut Loads, node: usize, at: V3, f: V3, m: V3) {
        // Moved to the point, and summed about the origin.
        let turned = add(m, moment(sub(at, self.mesh.at[node]), f));
        for d in 0..3 {
            out.nodes[6 * node + d] += f[d];
            out.nodes[6 * node + 3 + d] += turned[d];
        }
        self.tally(out, at, f, m);
    }

    fn tally(&self, out: &mut Loads, at: V3, f: V3, m: V3) {
        let about = add(m, moment(at, f));
        for d in 0..3 {
            out.total[d] += f[d];
            out.total[3 + d] += about[d];
        }
    }

    fn line(&self, out: &mut Loads, member: usize, dir: V3, q: [f64; 2], from: f64, to: f64) {
        let m = &self.model.members[member];
        let start = add(self.model.nodes[self.index[&m.i]].at, m.offset[0]);
        let end = add(self.model.nodes[self.index[&m.j]].at, m.offset[1]);
        let whole = norm(sub(end, start));
        let x = self.turn[member][0];
        let to = to.min(whole);
        if to <= from {
            return;
        }
        let q_at = |s: f64| q[0] + (q[1] - q[0]) * (s - from) / (to - from);
        let inside = |a: f64, b: f64| (a.max(from), b.min(to));
        for (k, s) in self.stretches.iter().enumerate().filter(|(_, s)| s.member == member) {
            let (a, b) = inside(s.from, s.from + s.l);
            if b - a > 1e-12 {
                let (qa, qb) = (
                    to_local(&self.turn[member], mul(dir, q_at(a))),
                    to_local(&self.turn[member], mul(dir, q_at(b))),
                );
                out.lines[k].push((a - s.from, b - s.from, qa, qb));
                let bar = self.bar(k, None);
                let f = bar.spread(a - s.from, b - s.from, qa, qb);
                for (v, w) in out.bars[k].iter_mut().zip(f) {
                    *v += w;
                }
                let (f1, f2) = (q_at(a) * (b - a) / 2.0, q_at(b) * (b - a) / 2.0);
                for (f, t) in [(f1, a + (b - a) / 3.0), (f2, b - (b - a) / 3.0)] {
                    self.tally(out, add(start, mul(x, t)), mul(dir, f), [0.0; 3]);
                }
            }
        }
        // What falls on the rigid ends goes straight to the node.
        for (a, b, node) in [(0.0, m.rigid[0], &m.i), (whole - m.rigid[1], whole, &m.j)] {
            let (a, b) = inside(a, b);
            if b - a > 1e-12 {
                for (f, t) in
                    [(q_at(a) * (b - a) / 2.0, a + (b - a) / 3.0), (q_at(b) * (b - a) / 2.0, b - (b - a) / 3.0)]
                {
                    self.put(out, self.index[node], add(start, mul(x, t)), mul(dir, f), [0.0; 3]);
                }
            }
        }
    }

    fn loads(&self, case: usize) -> Result<Loads, Refusal> {
        let n = self.stretches.len();
        let mut out = Loads {
            nodes: vec![0.0; 6 * self.mesh.at.len()],
            bars: vec![[0.0; 12]; n],
            lines: vec![Vec::new(); n],
            points: vec![Vec::new(); n],
            strains: vec![[0.0; 3]; n],
            total: [0.0; 6],
            settle: vec![0.0; 6 * self.mesh.at.len()],
        };
        let member = |id: &str| self.model.members.iter().position(|m| m.id == id).unwrap_or(0);
        for load in &self.model.cases[case].loads {
            match load {
                Load::Node { node, f } => {
                    let k = self.index[node];
                    self.put(&mut out, k, self.mesh.at[k], [f[0], f[1], f[2]], [f[3], f[4], f[5]]);
                }
                Load::Line { member: id, dir, q, from, to } => {
                    self.line(&mut out, member(id), *dir, *q, from.unwrap_or(0.0), to.unwrap_or(f64::MAX));
                }
                Load::Point { member: id, at, f } => {
                    let k = member(id);
                    let m = &self.model.members[k];
                    let start = add(self.model.nodes[self.index[&m.i]].at, m.offset[0]);
                    let place = add(start, mul(self.turn[k][0], *at));
                    let (force, couple) = ([f[0], f[1], f[2]], [f[3], f[4], f[5]]);
                    let on = self
                        .stretches
                        .iter()
                        .enumerate()
                        .find(|(_, s)| s.member == k && *at >= s.from - 1e-9 && *at <= s.from + s.l + 1e-9);
                    match on {
                        Some((e, s)) => {
                            let (p, q) = (to_local(&self.turn[k], force), to_local(&self.turn[k], couple));
                            let p = [p[0], p[1], p[2], q[0], q[1], q[2]];
                            let x = (*at - s.from).clamp(0.0, s.l);
                            out.points[e].push((x, p));
                            let f = self.bar(e, None).point(x, p);
                            for (v, w) in out.bars[e].iter_mut().zip(f) {
                                *v += w;
                            }
                            self.tally(&mut out, place, force, couple);
                        }
                        None => {
                            let node = if *at < m.rigid[0] { &m.i } else { &m.j };
                            self.put(&mut out, self.index[node], place, force, couple);
                        }
                    }
                }
                Load::Area { slab, q } => {
                    let of = self.model.slabs.iter().position(|s| &s.id == slab);
                    self.area(&mut out, |s| Some(s) == of, |_| *q);
                }
                Load::Weight { factor } => {
                    for (k, m) in self.model.members.iter().enumerate().filter(|(_, m)| m.weight > 0.0) {
                        let q = m.weight * m.a * factor;
                        self.line(&mut out, k, [0.0, 0.0, -1.0], [q, q], 0.0, f64::MAX);
                    }
                    self.area(&mut out, |_| true, |s| {
                        let s = &self.model.slabs[s];
                        [0.0, 0.0, -s.weight * s.t * factor]
                    });
                }
                Load::Floor { floor, f, at } => {
                    let k = self.model.floors.iter().position(|x| &x.id == floor).unwrap_or(0);
                    // On the floor itself: spread over its points as forces
                    // that add up to the same three.
                    let (first, mid) = self.masters[k];
                    let turned = f[2] + (at[0] - mid[0]) * f[1] - (at[1] - mid[1]) * f[0];
                    let points: Vec<usize> = (0..self.mesh.at.len())
                        .filter(|n| self.rows[6 * n + 5].first() == Some(&(first + 2, 1.0)))
                        .collect();
                    let share = 1.0 / points.len() as f64;
                    let about: f64 = points
                        .iter()
                        .map(|n| (self.mesh.at[*n][0] - mid[0]).powi(2) + (self.mesh.at[*n][1] - mid[1]).powi(2))
                        .sum();
                    for n in points {
                        let p = self.mesh.at[n];
                        let c = if about > 1e-9 { turned / about } else { 0.0 };
                        let force = [f[0] * share - c * (p[1] - mid[1]), f[1] * share + c * (p[0] - mid[0]), 0.0];
                        let couple = [0.0, 0.0, if about > 1e-9 { 0.0 } else { turned * share }];
                        self.put(&mut out, n, p, force, couple);
                    }
                }
                Load::Strain { member: id, axial, ky, kz } => {
                    let k = member(id);
                    for e in 0..n {
                        if self.stretches[e].member == k {
                            for (v, w) in out.strains[e].iter_mut().zip([*axial, *ky, *kz]) {
                                *v += w;
                            }
                        }
                    }
                }
                Load::Settle { node, u } => {
                    let k = self.index[node];
                    for d in 0..6 {
                        if u[d] != 0.0 && !self.rows[6 * k + d].is_empty() {
                            return refuse("settle-free", node);
                        }
                        out.settle[6 * k + d] += u[d];
                    }
                }
            }
        }
        Ok(out)
    }

    fn area(&self, out: &mut Loads, of: impl Fn(usize) -> bool, q: impl Fn(usize) -> V3) {
        for (k, piece) in self.mesh.triangles.iter().enumerate().filter(|(_, t)| of(t.slab)) {
            let share = mul(q(piece.slab), self.triangle(k).0.area() / 3.0);
            for n in piece.nodes {
                self.put(out, n, self.mesh.at[n], share, [0.0; 3]);
            }
        }
    }

    /// A stretch with the stiffness of an analysis; its own when there is none.
    fn bar(&self, k: usize, how: Option<&Analysis>) -> Bar {
        let s = &self.stretches[k];
        let m = &self.model.members[s.member];
        let of = |t: fn(&Analysis) -> &std::collections::BTreeMap<String, f64>| {
            how.and_then(|a| t(a).get(&m.kind)).copied().unwrap_or(1.0)
        };
        let (b, t) = (of(|a| &a.bending), of(|a| &a.torsion));
        let shear = |a: f64| if a > 0.0 { m.g * a } else { f64::INFINITY };
        Bar {
            l: s.l,
            ea: m.e * m.a,
            eiy: m.e * m.iy * b,
            eiz: m.e * m.iz * b,
            git: m.g * m.it * t,
            gay: shear(m.ay),
            gaz: shear(m.az),
        }
    }

    /// Local movements of the ends of a stretch as rows of the point's own:
    /// `out[r][c]` over the 12 movements of its two points.
    fn reach(&self, k: usize) -> M12 {
        let s = &self.stretches[k];
        let r = &self.turn[s.member];
        let mut t = [[0.0; 12]; 12];
        for e in 0..2 {
            for a in 0..3 {
                for c in 0..3 {
                    t[6 * e + a][6 * e + c] = r[a][c];
                    t[6 * e + 3 + a][6 * e + 3 + c] = r[a][c];
                }
                // r · (θ × arm) = θ · (arm × r)
                let turn = cross(s.arms[e], r[a]);
                for c in 0..3 {
                    t[6 * e + a][6 * e + 3 + c] = turn[c];
                }
            }
        }
        t
    }

    /// The stiffness of a stretch and its loads, its ends let go.
    fn stretch(&self, k: usize, how: &Analysis, n: f64, loads: &mut [V12]) -> Result<M12, Refusal> {
        let bar = self.bar(k, Some(how));
        let mut m = bar.stiffness();
        if n != 0.0 {
            let g = bar.geometric(n, how.second == Second::Full);
            for a in 0..12 {
                for b in 0..12 {
                    m[a][b] += g[a][b];
                }
            }
        }
        if self.stretches[k].release.iter().any(Option::is_some) && !release(&mut m, loads, &self.stretches[k].release)
        {
            return refuse("member-loose", &self.model.members[self.stretches[k].member].id);
        }
        Ok(m)
    }

    fn scatter(&self, nodes: &[usize], k: &dyn Fn(usize, usize) -> f64, out: &mut Vec<Triplet<usize, usize, f64>>) {
        let size = 6 * nodes.len();
        for p in 0..size {
            let rp = &self.rows[6 * nodes[p / 6] + p % 6];
            if rp.is_empty() {
                continue;
            }
            for q in 0..size {
                let v = k(p, q);
                if v == 0.0 {
                    continue;
                }
                for &(c, x) in &self.rows[6 * nodes[q / 6] + q % 6] {
                    for &(r, y) in rp {
                        if r >= c {
                            out.push(Triplet::new(r, c, x * y * v));
                        }
                    }
                }
            }
        }
    }

    /// The slabs, which no axial force changes.
    fn slabs(&self, how: &Analysis) -> Vec<Triplet<usize, usize, f64>> {
        let f = how.bending.get("slab").copied().unwrap_or(1.0);
        (0..self.mesh.triangles.len())
            .into_par_iter()
            .fold(Vec::new, |mut out, k| {
                let (nodes, g) = self.plate(k, f);
                self.scatter(&nodes, &|p, q| g[p][q], &mut out);
                out
            })
            .reduce(Vec::new, |mut a, mut b| {
                a.append(&mut b);
                a
            })
    }

    /// A triangle's stiffness over the global movements of its points.
    fn plate(&self, k: usize, factor: f64) -> ([usize; 3], Vec<[f64; 18]>) {
        let piece = &self.mesh.triangles[k];
        let s = &self.model.slabs[piece.slab];
        let (tri, r) = self.triangle(k);
        let c = s.e * s.t / (1.0 - s.nu * s.nu);
        let (nodes, tri) = if tri.area() < 0.0 {
            let n = piece.nodes;
            ([n[0], n[2], n[1]], Tri { p: [tri.p[0], tri.p[2], tri.p[1]] })
        } else {
            (piece.nodes, tri)
        };
        let k = tri.stiffness(c * s.t * s.t / 12.0 * factor, c, s.nu);
        let mut half = vec![[0.0; 18]; 18];
        let mut out = vec![[0.0; 18]; 18];
        for p in 0..18 {
            for b in 0..6 {
                for c in 0..3 {
                    half[p][3 * b + c] = (0..3).map(|a| k[p][3 * b + a] * r[a][c]).sum();
                }
            }
        }
        for b in 0..6 {
            for c in 0..3 {
                for q in 0..18 {
                    out[3 * b + c][q] = (0..3).map(|a| r[a][c] * half[3 * b + a][q]).sum();
                }
            }
        }
        (nodes, out)
    }

    fn factor(&self, triplets: &[Triplet<usize, usize, f64>]) -> Option<Llt<usize, f64>> {
        // Held at every point, a bar still bends between them.
        if self.free == 0 {
            let one = SparseColMat::try_new_from_triplets(1, 1, &[Triplet::new(0, 0, 1.0)]).ok()?;
            return one.sp_cholesky(Side::Lower).ok();
        }
        let k = SparseColMat::try_new_from_triplets(self.free, self.free, triplets).ok()?;
        k.sp_cholesky(Side::Lower).ok()
    }

    /// The point that moves when nothing should: what is loose.
    fn loose(&self, triplets: &[Triplet<usize, usize, f64>]) -> Option<Refusal> {
        let mut diagonal = vec![0.0; self.free];
        for t in triplets.iter().filter(|t| t.row == t.col) {
            diagonal[t.row] += t.val;
        }
        let small = diagonal.iter().copied().fold(0.0, f64::max) * 1e-13;
        let scaled: Vec<_> = {
            let s: Vec<f64> = diagonal.iter().map(|d| 1.0 / d.max(small).sqrt()).collect();
            let mut t: Vec<_> = triplets.iter().map(|t| Triplet::new(t.row, t.col, t.val * s[t.row] * s[t.col])).collect();
            t.extend((0..self.free).map(|i| Triplet::new(i, i, 1e-9)));
            t
        };
        let l = self.factor(&scaled)?;
        let mut v = Mat::from_fn(self.free, 1, |i, _| 1.0 + ((i * 7919) % 101) as f64 / 101.0);
        let mut size = 0.0;
        for _ in 0..4 {
            let n = v.norm_l2();
            v = l.solve(&v * faer::Scale(1.0 / n));
            size = v.norm_l2();
        }
        // 1 / size is the smallest stiffness left, the 1e-9 put in included.
        if 1.0 / size > 3e-9 {
            return None;
        }
        let s: Vec<f64> = (0..self.free).map(|i| v[(i, 0)] / diagonal[i].max(small).sqrt()).collect();
        let most = (0..6 * self.model.nodes.len())
            .map(|d| (self.rows[d].iter().map(|(c, x)| x * s[*c]).sum::<f64>().abs(), d))
            .fold((0.0, 0), |a, b| if b.0 > a.0 { b } else { a });
        let words = ["ux", "uy", "uz", "rx", "ry", "rz"];
        Some(Refusal { code: "loose", about: format!("{} {}", self.model.nodes[most.1 / 6].id, words[most.1 % 6]) })
    }

    fn supports(&self, out: &mut Vec<Triplet<usize, usize, f64>>) {
        for s in &self.model.supports {
            let n = self.index[&s.node];
            self.scatter(&[n], &|p, q| if p == q && !s.fix[p] { s.spring[p] } else { 0.0 }, out);
        }
    }

    fn gather(&self, u: &[f64], nodes: [usize; 2]) -> V12 {
        let mut v = [0.0; 12];
        v[..6].copy_from_slice(&u[6 * nodes[0]..6 * nodes[0] + 6]);
        v[6..].copy_from_slice(&u[6 * nodes[1]..6 * nodes[1] + 6]);
        v
    }

    /// Everything an analysis asks for; `done` is told of each set.
    pub fn run(&self, how: &Analysis, done: &(dyn Fn(&str) + Sync)) -> Result<Vec<Solved>, Refusal> {
        let mut still = self.slabs(how);
        self.supports(&mut still);
        let bars = |axial: Option<&[f64]>| -> Result<Vec<Triplet<usize, usize, f64>>, Refusal> {
            let mut out = Vec::new();
            for k in 0..self.stretches.len() {
                let m = self.stretch(k, how, axial.map_or(0.0, |n| n[k]), &mut [])?;
                let t = self.reach(k);
                let mut half = [[0.0; 12]; 12];
                for a in 0..12 {
                    for b in 0..12 {
                        half[a][b] = (0..12).map(|c| m[a][c] * t[c][b]).sum();
                    }
                }
                self.scatter(
                    &self.stretches[k].nodes,
                    &|p, q| (0..12).map(|c| t[c][p] * half[c][q]).sum(),
                    &mut out,
                );
            }
            Ok(out)
        };
        let mut first = still.clone();
        first.extend(bars(None)?);
        if self.free > 0
            && let Some(loose) = self.loose(&first)
        {
            return Err(loose);
        }
        let Some(first) = self.factor(&first) else { return refuse("loose", "") };
        how.sets
            .par_iter()
            .map(|set| {
                let loads = self.sum(set);
                let mut solved = self.solve(how, set, &loads, &first, None)?;
                if how.second != Second::No {
                    let axial = |s: &Solved| s.ends.iter().map(|f| 0.5 * (f[6] - f[0])).collect::<Vec<_>>();
                    let mut n = axial(&solved);
                    let mut turns = 0;
                    loop {
                        turns += 1;
                        let mut t = still.clone();
                        t.extend(bars(Some(&n))?);
                        let Some(l) = self.factor(&t) else { return refuse("unstable", &set.id) };
                        let next = self.solve(how, set, &loads, &l, Some(&n))?;
                        let size = next.u.iter().fold(0.0_f64, |a, v| a.max(v.abs()));
                        let gap = next.u.iter().zip(&solved.u).fold(0.0_f64, |a, (p, q)| a.max((p - q).abs()));
                        solved = next;
                        n = axial(&solved);
                        if gap <= 1e-7 * size {
                            break;
                        }
                        if turns == 40 {
                            return refuse("unstable", &set.id);
                        }
                    }
                    solved.turns = turns;
                }
                done(&set.id);
                Ok(solved)
            })
            .collect()
    }

    fn sum(&self, set: &Set) -> Loads {
        let n = self.stretches.len();
        let mut out = Loads {
            nodes: vec![0.0; 6 * self.mesh.at.len()],
            bars: vec![[0.0; 12]; n],
            lines: vec![Vec::new(); n],
            points: vec![Vec::new(); n],
            strains: vec![[0.0; 3]; n],
            total: [0.0; 6],
            settle: vec![0.0; 6 * self.mesh.at.len()],
        };
        for (c, l) in self.model.cases.iter().zip(&self.cases) {
            let f = set.factors.get(&c.id).copied().unwrap_or(0.0);
            if f == 0.0 {
                continue;
            }
            let into = |a: &mut [f64], b: &[f64]| a.iter_mut().zip(b).for_each(|(x, y)| *x += f * y);
            into(&mut out.nodes, &l.nodes);
            into(&mut out.settle, &l.settle);
            into(&mut out.total, &l.total);
            for k in 0..n {
                into(&mut out.bars[k], &l.bars[k]);
                into(&mut out.strains[k], &l.strains[k]);
                out.lines[k].extend(l.lines[k].iter().map(|(a, b, p, q)| (*a, *b, mul(*p, f), mul(*q, f))));
                out.points[k].extend(l.points[k].iter().map(|(x, p)| (*x, p.map(|v| v * f))));
            }
        }
        out
    }

    fn solve(
        &self,
        how: &Analysis,
        set: &Set,
        loads: &Loads,
        l: &Llt<usize, f64>,
        axial: Option<&[f64]>,
    ) -> Result<Solved, Refusal> {
        // Each stretch with its loads, its ends let go.
        let mut bars = Vec::with_capacity(self.stretches.len());
        for k in 0..self.stretches.len() {
            let mut f = loads.bars[k];
            let e = loads.strains[k];
            if e != [0.0; 3] {
                for (v, w) in f.iter_mut().zip(self.bar(k, Some(how)).strain(e[0], e[1], e[2])) {
                    *v += w;
                }
            }
            let mut f = [f];
            let m = self.stretch(k, how, axial.map_or(0.0, |n| n[k]), &mut f)?;
            bars.push((m, f[0], self.reach(k)));
        }
        let settled = loads.settle.iter().any(|v| *v != 0.0);
        let mut all = loads.nodes.clone();
        for (k, (m, f, t)) in bars.iter().enumerate() {
            let s = &self.stretches[k];
            let mut end = *f;
            if settled {
                let v = self.gather(&loads.settle, s.nodes);
                let v: V12 = std::array::from_fn(|a| (0..12).map(|b| t[a][b] * v[b]).sum());
                for a in 0..12 {
                    end[a] -= (0..12).map(|b| m[a][b] * v[b]).sum::<f64>();
                }
            }
            for b in 0..12 {
                all[6 * s.nodes[b / 6] + b % 6] += (0..12).map(|a| t[a][b] * end[a]).sum::<f64>();
            }
        }
        if settled {
            let f = how.bending.get("slab").copied().unwrap_or(1.0);
            for k in 0..self.mesh.triangles.len() {
                let (nodes, g) = self.plate(k, f);
                for p in 0..18 {
                    all[6 * nodes[p / 6] + p % 6] -=
                        (0..18).map(|q| g[p][q] * loads.settle[6 * nodes[q / 6] + q % 6]).sum::<f64>();
                }
            }
        }
        let mut b = Mat::<f64>::zeros(self.free.max(1), 1);
        for (row, v) in self.rows.iter().zip(&all) {
            for (c, x) in row {
                b[(*c, 0)] += x * v;
            }
        }
        let x = l.solve(&b);
        let u: Vec<f64> = self
            .rows
            .iter()
            .zip(&loads.settle)
            .map(|(row, s)| s + row.iter().map(|(c, k)| k * x[(*c, 0)]).sum::<f64>())
            .collect();
        if u.iter().any(|v| !v.is_finite()) {
            return refuse("unstable", &set.id);
        }

        // Forces at the ends, and what the supports hold.
        let mut ends = Vec::with_capacity(bars.len());
        let mut held = vec![0.0; u.len()];
        for (v, f) in held.iter_mut().zip(&loads.nodes) {
            *v = -f;
        }
        for (k, (m, f, t)) in bars.iter().enumerate() {
            let s = &self.stretches[k];
            let v = self.gather(&u, s.nodes);
            let v: V12 = std::array::from_fn(|a| (0..12).map(|b| t[a][b] * v[b]).sum());
            let end: V12 = std::array::from_fn(|a| (0..12).map(|b| m[a][b] * v[b]).sum::<f64>() - f[a]);
            for b in 0..12 {
                held[6 * s.nodes[b / 6] + b % 6] += (0..12).map(|a| t[a][b] * end[a]).sum::<f64>();
            }
            ends.push(end);
        }
        if !self.mesh.triangles.is_empty() {
            let f = how.bending.get("slab").copied().unwrap_or(1.0);
            let supported: std::collections::HashSet<usize> =
                self.model.supports.iter().map(|s| self.index[&s.node]).collect();
            for k in 0..self.mesh.triangles.len() {
                let own = self.mesh.triangles[k].nodes;
                let under = own.map(|n| self.mesh.resting.iter().find(|(_, o)| *o == n).map_or(n, |(u, _)| *u));
                if !under.iter().any(|n| supported.contains(n)) {
                    continue;
                }
                let (nodes, g) = self.plate(k, f);
                for p in 0..18 {
                    let n = nodes[p / 6];
                    let to = own.iter().position(|o| *o == n).map_or(n, |i| under[i]);
                    if p % 6 < 3 || to == n {
                        held[6 * to + p % 6] +=
                            (0..18).map(|q| g[p][q] * u[6 * nodes[q / 6] + q % 6]).sum::<f64>();
                    }
                }
            }
            for (under, own) in &self.mesh.resting {
                for d in 0..3 {
                    held[6 * under + d] -= loads.nodes[6 * own + d];
                }
            }
        }
        let reactions = self
            .model
            .supports
            .iter()
            .map(|s| {
                let n = self.index[&s.node];
                std::array::from_fn(|d| {
                    if s.fix[d] { held[6 * n + d] } else { -s.spring[d] * u[6 * n + d] }
                })
            })
            .collect();
        Ok(Solved { id: set.id.clone(), u, ends, applied: loads.total, reactions, turns: 0 })
    }

    /// Reactions summed: forces, and moments about the origin.
    pub fn reacted(&self, s: &Solved) -> [f64; 6] {
        let mut out = [0.0; 6];
        for (at, r) in self.model.supports.iter().zip(&s.reactions) {
            let p = self.mesh.at[self.index[&at.node]];
            let f = [r[0], r[1], r[2]];
            let m = add([r[3], r[4], r[5]], moment(p, f));
            for d in 0..3 {
                out[d] += f[d];
                out[3 + d] += m[d];
            }
        }
        out
    }

    /// The forces and the movement along a bar, at about `count` places and
    /// on both sides of every point load.
    pub fn stations(&self, how: &Analysis, s: &Solved, member: usize, count: usize) -> Vec<Station> {
        let set = how.sets.iter().find(|x| x.id == s.id).cloned();
        let Some(set) = set else { return Vec::new() };
        let of: Vec<usize> = (0..self.stretches.len()).filter(|k| self.stretches[*k].member == member).collect();
        let whole: f64 = of.iter().map(|k| self.stretches[*k].l).sum();
        let mut out = Vec::new();
        for k in of {
            let e = &self.stretches[k];
            let bar = self.bar(k, Some(how));
            let (mut lines, mut points, mut strain) = (Vec::new(), Vec::new(), [0.0; 3]);
            for (c, l) in self.model.cases.iter().zip(&self.cases) {
                let f = set.factors.get(&c.id).copied().unwrap_or(0.0);
                if f != 0.0 {
                    lines.extend(l.lines[k].iter().map(|(a, b, p, q)| (*a, *b, mul(*p, f), mul(*q, f))));
                    points.extend(l.points[k].iter().map(|(x, p)| (*x, p.map(|v| v * f))));
                    for d in 0..3 {
                        strain[d] += f * l.strains[k][d];
                    }
                }
            }
            let v = self.gather(&s.u, e.nodes);
            let t = self.reach(k);
            let v: V12 = std::array::from_fn(|a| (0..12).map(|b| t[a][b] * v[b]).sum());
            let end = &s.ends[k];
            // Forces just after `x` (`past`) or just before it.
            let at = |x: f64, past: bool| -> [f64; 6] {
                let mut p = [end[0], end[1], end[2]];
                let mut m = [end[3], end[4], end[5]];
                // Moments of what lies before the section, about it.
                m = add(m, cross([-x, 0.0, 0.0], p));
                for (a, b, qa, qb) in &lines {
                    let to = b.min(x);
                    if to > *a {
                        let cut = add(*qa, mul(sub(*qb, *qa), (to - a) / (b - a)));
                        for (q, c) in [(qa, a + (to - a) / 3.0), (&cut, to - (to - a) / 3.0)] {
                            let f = mul(*q, 0.5 * (to - a));
                            p = add(p, f);
                            m = add(m, cross([c - x, 0.0, 0.0], f));
                        }
                    }
                }
                for (a, f) in &points {
                    if *a < x - 1e-9 || (past && *a <= x + 1e-9) {
                        let force = [f[0], f[1], f[2]];
                        p = add(p, force);
                        m = add(add(m, [f[3], f[4], f[5]]), cross([a - x, 0.0, 0.0], force));
                    }
                }
                // The part before the section is held by the part after it.
                // With My the bottom is pulled when it is positive, as with
                // Mz the side away from local y is.
                [-p[0], p[1], p[2], -m[0], m[1], -m[2]]
            };
            // The axial force on the drift of the bar, in a second order.
            let drift = if how.second == Second::No { 0.0 } else { 0.5 * (end[6] - end[0]) };
            const FINE: usize = 24;
            let step = e.l / FINE as f64;
            let chord = |d: usize, x: f64| (v[6 + d] - v[d]) * x / e.l;
            let slope = |f: &[f64; 6], x: f64| {
                [
                    (f[5] + drift * chord(1, x)) / bar.eiz + strain[2],
                    (f[4] + drift * chord(2, x)) / bar.eiy - strain[1],
                ]
            };
            // Deflection by adding up the curvature twice, then turned to fit
            // the ends.
            let mut deep = vec![[0.0; 2]; FINE + 1];
            let mut turn = [0.0; 2];
            for i in 0..FINE {
                let (x0, x1) = (i as f64 * step, (i + 1) as f64 * step);
                let (f0, fm, f1) = (at(x0, true), at(0.5 * (x0 + x1), true), at(x1, false));
                let (c0, cm, c1) = (slope(&f0, x0), slope(&fm, 0.5 * (x0 + x1)), slope(&f1, x1));
                for d in 0..2 {
                    let shear = [f0[1 + d] / [bar.gay, bar.gaz][d], f1[1 + d] / [bar.gay, bar.gaz][d]];
                    deep[i + 1][d] = deep[i][d] + turn[d] * step + step * step * (c0[d] + 2.0 * cm[d]) / 6.0
                        - 0.5 * step * (shear[0] + shear[1]);
                    turn[d] += step * (c0[d] + 4.0 * cm[d] + c1[d]) / 6.0;
                }
            }
            let last = deep[FINE];
            let place = |x: f64| -> V3 {
                let i = ((x / step) as usize).min(FINE - 1);
                let t = x / step - i as f64;
                let d = |c: usize| {
                    let raw = deep[i][c] + (deep[i + 1][c] - deep[i][c]) * t;
                    v[1 + c] + (v[7 + c] - v[1 + c] - last[c]) * x / e.l + raw
                };
                [v[0] + (v[6] - v[0]) * x / e.l, d(0), d(1)]
            };
            let n = ((count as f64 * e.l / whole).ceil() as usize).max(2);
            let mut places: Vec<(f64, bool)> =
                (0..=n).map(|i| (e.l * i as f64 / n as f64, i < n)).collect();
            for (a, _) in &points {
                places.push((*a, false));
                places.push((*a, true));
            }
            places.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
            places.dedup();
            for (x, past) in places {
                if (x <= 0.0 && !past) || (x >= e.l && past) {
                    continue;
                }
                let mut f = at(x, past);
                let u = place(x);
                if drift != 0.0 {
                    // N times what the axis left the line it started on by.
                    for (d, m) in [(1, 5), (2, 4)] {
                        let gone = if how.second == Second::Global { chord(d, x) } else { u[d] - v[d] };
                        f[m] += drift * gone;
                    }
                }
                out.push(Station { x: e.from + x, f, u });
            }
        }
        out
    }

    /// Bending moments (mx, my, mxy; positive with the bottom pulled) and
    /// shears (qx, qy) of the slabs: at every point, the mean of the pieces
    /// of one slab around it. One row per (slab, point), in order.
    pub fn moments(&self, how: &Analysis, s: &Solved) -> Vec<(usize, usize, [f64; 5])> {
        let f = how.bending.get("slab").copied().unwrap_or(1.0);
        let mut sums: std::collections::BTreeMap<(usize, usize), ([f64; 5], f64)> = Default::default();
        for (k, piece) in self.mesh.triangles.iter().enumerate() {
            let slab = &self.model.slabs[piece.slab];
            let (mut tri, r) = self.triangle(k);
            let mut nodes = piece.nodes;
            if tri.area() < 0.0 {
                nodes.swap(1, 2);
                tri.p.swap(1, 2);
            }
            let mut w = [0.0; 9];
            for (i, n) in nodes.iter().enumerate() {
                let d = &s.u[6 * n..6 * n + 6];
                w[3 * i] = dot(r[2], [d[0], d[1], d[2]]);
                w[3 * i + 1] = dot(r[0], [d[3], d[4], d[5]]);
                w[3 * i + 2] = dot(r[1], [d[3], d[4], d[5]]);
            }
            let d = slab.e * slab.t.powi(3) / (12.0 * (1.0 - slab.nu * slab.nu)) * f;
            let corner: [V3; 3] = std::array::from_fn(|i| {
                let mut at = [0.0; 3];
                at[i] = 1.0;
                let b = tri.curvature(at);
                let c: V3 = std::array::from_fn(|q| (0..9).map(|p| b[q][p] * w[p]).sum());
                // κ is of the slope of the normal: the bottom pulled is β' < 0
                // for a slab that sags, whose w is negative.
                [
                    -d * (c[0] + slab.nu * c[1]),
                    -d * (c[1] + slab.nu * c[0]),
                    -d * 0.5 * (1.0 - slab.nu) * c[2],
                ]
            });
            let area = tri.area();
            let p = tri.p;
            let slope = |m: usize, axis: usize| -> f64 {
                (0..3)
                    .map(|i| {
                        let (j, l) = ((i + 1) % 3, (i + 2) % 3);
                        let g = if axis == 0 { p[j][1] - p[l][1] } else { p[l][0] - p[j][0] };
                        corner[i][m] * g / (2.0 * area)
                    })
                    .sum()
            };
            let q = [slope(0, 0) + slope(2, 1), slope(2, 0) + slope(1, 1)];
            for (i, n) in nodes.iter().enumerate() {
                let e = sums.entry((piece.slab, *n)).or_insert(([0.0; 5], 0.0));
                for (v, m) in e.0.iter_mut().zip([corner[i][0], corner[i][1], corner[i][2], q[0], q[1]]) {
                    *v += m * area;
                }
                e.1 += area;
            }
        }
        sums.into_iter().map(|((slab, n), (v, a))| (slab, n, v.map(|x| x / a))).collect()
    }

    /// The longest periods of vibration, s, and the masses they move, t.
    pub fn periods(&self, how: &Analysis, set: &Set, count: usize) -> Result<Vec<f64>, Refusal> {
        let loads = self.sum(set);
        let mut down = vec![0.0; self.mesh.at.len()];
        for (n, m) in down.iter_mut().enumerate() {
            *m = -loads.nodes[6 * n + 2];
        }
        for (k, f) in loads.bars.iter().enumerate() {
            let s = &self.stretches[k];
            for e in 0..2 {
                down[s.nodes[e]] -= to_global(&self.turn[s.member], [f[6 * e], f[6 * e + 1], f[6 * e + 2]])[2];
            }
        }
        let mut k = self.slabs(how);
        self.supports(&mut k);
        for e in 0..self.stretches.len() {
            let m = self.stretch(e, how, 0.0, &mut [])?;
            let t = self.reach(e);
            self.scatter(
                &self.stretches[e].nodes,
                &|p, q| (0..12).map(|a| (0..12).map(|b| t[a][p] * m[a][b] * t[b][q]).sum::<f64>()).sum(),
                &mut k,
            );
        }
        let Some(l) = self.factor(&k) else { return refuse("loose", "") };
        let mass = |v: &Mat<f64>| -> Mat<f64> {
            let mut out = Mat::<f64>::zeros(self.free, v.ncols());
            for (n, m) in down.iter().enumerate().filter(|(_, m)| **m > 0.0) {
                for d in 0..3 {
                    let row = &self.rows[6 * n + d];
                    for c in 0..v.ncols() {
                        let a: f64 = row.iter().map(|(r, x)| x * v[(*r, c)]).sum();
                        for (r, x) in row {
                            out[(*r, c)] += x * a * m / G;
                        }
                    }
                }
            }
            out
        };
        let size = (2 * count + 4).min(self.free);
        let mut v = Mat::from_fn(self.free, size, |i, j| (((i + 1) * (j + 3) * 7919) % 1013) as f64 / 1013.0 - 0.5);
        let mut last = vec![0.0; count];
        for _ in 0..60 {
            let x = l.solve(&mass(&v));
            // The small problem in the space the shapes span: M y = λ K y.
            let kx = mass(&v);
            let a = x.transpose() * &kx; // xᵀ K x
            let b = x.transpose() * mass(&x); // xᵀ M x
            // Shapes that carry no mass of their own fall out.
            let Ok(e) = a.self_adjoint_eigen(Side::Lower) else { break };
            let own = e.S().column_vector();
            let kept: Vec<usize> = (0..own.nrows()).filter(|i| own[*i] > 1e-12 * own[own.nrows() - 1]).collect();
            if kept.is_empty() {
                break;
            }
            let t = Mat::from_fn(own.nrows(), kept.len(), |i, j| e.U()[(i, kept[j])] / own[kept[j]].sqrt());
            let Ok(e) = (t.transpose() * &b * &t).self_adjoint_eigen(Side::Lower) else { break };
            let last_one = kept.len() - 1;
            let mut now: Vec<f64> =
                (0..count.min(kept.len())).map(|i| e.S().column_vector()[last_one - i]).collect();
            now.resize(count, 0.0);
            v = &x * (&t * e.U());
            for c in 0..v.ncols() {
                let n = v.col(c).norm_l2();
                if n > 0.0 {
                    for r in 0..self.free {
                        v[(r, c)] /= n;
                    }
                }
            }
            let same = now.iter().zip(&last).all(|(a, b)| (a - b).abs() <= 1e-9 * a.abs());
            last = now;
            if same {
                break;
            }
        }
        Ok(last.iter().map(|w| std::f64::consts::TAU * w.max(0.0).sqrt()).collect())
    }
}
