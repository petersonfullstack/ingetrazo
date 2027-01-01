// SPDX-License-Identifier: GPL-3.0-or-later
//! The structure put together, solved and read back.
//!
//! Every point has six movements; what a support, a rigid floor, a rigid end
//! or a resting edge says about them is written as rows of a table that turns
//! the free movements into all of them, so nothing is held by penalties.

use crate::element::{Axes, Bar, M12, Tri, V12, axes, release, to_global, to_local};
use crate::mesh::{Mesh, NEAR, build};
use crate::model::{
    Analysis, Load, Model, Refusal, Second, Set, Slab, V3, add, cross, dot, mul, norm, refuse, sub,
};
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

pub struct Loads {
    /// On the points, global, 6 each.
    nodes: Vec<f64>,
    /// On each stretch, local: from, to and the two values; and points.
    lines: Vec<Vec<(f64, f64, V3, V3)>>,
    points: Vec<Vec<(f64, [f64; 6])>>,
    strains: Vec<[f64; 3]>,
    /// Free strain of each slab.
    swell: Vec<f64>,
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
    /// What a point follows: a node and the arm from it (rigid ends), or the
    /// point under a resting edge (no arm: its turns are its own).
    follow: Vec<Option<(usize, Option<V3>)>>,
    floors: Vec<Level>,
    /// Points of the slabs that a single bar goes on past: what the slab
    /// hands over there is spread along it.
    handed: Vec<bool>,
    cases: Vec<Loads>,
}

/// A rigid floor: the point its movements are of, its points, and those of
/// their movements in its plane a support holds.
struct Level {
    mid: V3,
    points: Vec<usize>,
    holds: Vec<(usize, usize)>,
}

impl Level {
    /// The movement `d` (0 x, 1 y, 5 turn) of a point, over the floor's own.
    fn row(&self, at: V3, d: usize) -> V3 {
        match d {
            0 => [1.0, 0.0, self.mid[1] - at[1]],
            1 => [0.0, 1.0, at[0] - self.mid[0]],
            _ => [0.0, 0.0, 1.0],
        }
    }
}

/// A mode of vibration: its period, s, and the parts of the mass that go
/// along x, y and z with it.
#[derive(Debug, Clone, Copy)]
pub struct Mode {
    pub period: f64,
    pub mass: V3,
}

/// Pieces a compressed bar is cut in for its own bending under load.
const PIECES: f64 = 8.0;

pub struct Solved {
    pub id: String,
    /// Movements of every point, 6 each; of a staged set, since it was built.
    pub u: Vec<f64>,
    /// Of a staged set, the movements since each stage was built: what the
    /// pieces of that stage feel.
    since: Vec<(u32, Vec<f64>)>,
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

impl Solved {
    /// The movements that a piece of a stage feels.
    fn felt(&self, stage: u32) -> &[f64] {
        self.since
            .iter()
            .find(|(k, _)| *k == stage)
            .map_or(&self.u, |(_, u)| u)
    }

    /// One more stage on what stands by then.
    fn grown(mut self, next: Solved) -> Solved {
        let add = |a: &mut [f64], b: &[f64]| a.iter_mut().zip(b).for_each(|(x, y)| *x += y);
        for (_, u) in &mut self.since {
            add(u, &next.u);
        }
        self.since.extend(next.since);
        let ends = self.ends.iter_mut().zip(&next.ends);
        ends.for_each(|(a, b)| add(a, b));
        let held = self.reactions.iter_mut().zip(&next.reactions);
        held.for_each(|(a, b)| add(a, b));
        add(&mut self.applied, &next.applied);
        self
    }
}

impl Frame {
    pub fn new(model: Model) -> Result<Frame, Refusal> {
        model.check()?;
        let mut mesh = build(&model)?;
        // What a floor may hold: a bar is not held where it is cut for its
        // own bending, nor a resting edge twice.
        let drawn = mesh.at.len() - mesh.resting.len();
        if model.analyses.iter().any(|a| a.second == Second::Full) {
            finer(&model, &mut mesh);
        }
        let index: HashMap<String, usize> = model
            .nodes
            .iter()
            .enumerate()
            .map(|(i, n)| (n.id.clone(), i))
            .collect();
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
                    let to = if t < m.rigid[0] + NEAR {
                        on[0].1
                    } else {
                        on[last].1
                    };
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

        // The free movements: those of the floors, then those of the points.
        let mut rows: Vec<Row> = vec![Vec::new(); 6 * points];
        let mut free = 0;
        let mut floors = Vec::new();
        let mut on_floor = vec![false; points];
        for f in &model.floors {
            let named: Vec<usize> = f.nodes.iter().map(|n| index[n]).collect();
            let of = |n: &usize| match named.is_empty() {
                true => (mesh.at[*n][2] - f.z).abs() < NEAR,
                false => named.contains(n),
            };
            let own: Vec<usize> = (0..drawn)
                .filter(|n| follow[*n].is_none() && of(n))
                .collect();
            if own.is_empty() {
                return refuse("floor-empty", &f.id);
            }
            if own
                .iter()
                .any(|n| std::mem::replace(&mut on_floor[*n], true))
            {
                return refuse("floor-shared", &f.id);
            }
            let mean =
                |d: usize| own.iter().map(|n| mesh.at[*n][d]).sum::<f64>() / own.len() as f64;
            let mut level = Level {
                mid: [mean(0), mean(1), f.z],
                points: own,
                holds: Vec::new(),
            };
            for &n in &level.points {
                level.holds.extend(
                    [0, 1, 5]
                        .into_iter()
                        .filter(|d| held[n][*d])
                        .map(|d| (n, d)),
                );
            }
            let master = own_rows(&level, &mesh, &mut free);
            for &n in &level.points {
                for d in [0, 1, 5] {
                    if !held[n][d] {
                        let c = level.row(mesh.at[n], d);
                        rows[6 * n + d] = joined(
                            (0..3).flat_map(|m| master[m].iter().map(move |(q, v)| (*q, v * c[m]))),
                        );
                    }
                }
            }
            floors.push(level);
        }
        for &(under, own) in &mesh.resting {
            follow[own] = Some((under, [f64::NAN; 3]));
        }
        for n in 0..points {
            for d in 0..6 {
                if follow[n].is_none() && !held[n][d] && !(on_floor[n] && matches!(d, 0 | 1 | 5)) {
                    rows[6 * n + d] = vec![(free, 1.0)];
                    free += 1;
                }
            }
        }
        let follow: Vec<Option<(usize, Option<V3>)>> = follow
            .into_iter()
            .map(|f| f.map(|(to, arm)| (to, (!arm[0].is_nan()).then_some(arm))))
            .collect();
        // The rigid ends first: a resting edge may lie on one.
        for resting in [false, true] {
            for n in 0..points {
                let Some((to, arm)) = follow[n] else { continue };
                if arm.is_none() != resting {
                    continue;
                }
                for d in 0..6 {
                    let row = rows[6 * to + d].clone();
                    rows[6 * n + d] = match arm {
                        // u + θ × arm
                        Some(arm) if d < 3 => {
                            let (p, q) = ((d + 1) % 3, (d + 2) % 3);
                            let turn = |d: usize, k: f64| {
                                rows[6 * to + 3 + d].iter().map(move |(c, v)| (*c, v * k))
                            };
                            joined(
                                row.into_iter()
                                    .chain(turn(p, arm[q]))
                                    .chain(turn(q, -arm[p])),
                            )
                        }
                        None if d > 2 => {
                            free += 1;
                            vec![(free - 1, 1.0)]
                        }
                        _ => row,
                    };
                }
            }
        }

        let mut of_slab = vec![false; points];
        for n in mesh.triangles.iter().flat_map(|t| t.nodes) {
            of_slab[n] = true;
        }
        for (under, _) in &mesh.resting {
            of_slab[*under] = true;
        }
        let mut touch = vec![0; points];
        for n in stretches.iter().flat_map(|s| s.nodes) {
            touch[n] += 1;
        }
        let handed = (0..points)
            .map(|n| n >= model.nodes.len() && of_slab[n] && touch[n] == 2)
            .collect();

        let mut frame = Frame {
            model,
            mesh,
            stretches,
            turn,
            rows,
            free,
            index,
            follow,
            floors,
            handed,
            cases: Vec::new(),
        };
        frame.cases = (0..frame.model.cases.len())
            .map(|c| frame.loads(c, None))
            .collect::<Result<_, _>>()?;
        Ok(frame)
    }

    pub fn unknowns(&self) -> usize {
        self.free
    }

    /// What was solved and may not be what was meant: bars that miss a slab
    /// or one another by little, factors for a kind no bar is of.
    pub fn warnings(&self) -> Vec<Refusal> {
        let mut out = self.mesh.warnings.clone();
        for a in &self.model.analyses {
            for kind in a.bending.keys().chain(a.torsion.keys()) {
                if kind != "slab" && !self.model.members.iter().any(|m| &m.kind == kind) {
                    out.push(Refusal {
                        code: "kind-unknown",
                        about: format!("{}: {kind}", a.id),
                    });
                }
            }
        }
        out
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
        let turned = add(m, cross(sub(at, self.mesh.at[node]), f));
        for d in 0..3 {
            out.nodes[6 * node + d] += f[d];
            out.nodes[6 * node + 3 + d] += turned[d];
        }
        self.tally(out, at, f, m);
    }

    fn tally(&self, out: &mut Loads, at: V3, f: V3, m: V3) {
        let about = add(m, cross(at, f));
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
        for (k, s) in self
            .stretches
            .iter()
            .enumerate()
            .filter(|(_, s)| s.member == member)
        {
            let (a, b) = inside(s.from, s.from + s.l);
            if b - a > 1e-12 {
                let (qa, qb) = (
                    to_local(&self.turn[member], mul(dir, q_at(a))),
                    to_local(&self.turn[member], mul(dir, q_at(b))),
                );
                out.lines[k].push((a - s.from, b - s.from, qa, qb));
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
                for (f, t) in [
                    (q_at(a) * (b - a) / 2.0, a + (b - a) / 3.0),
                    (q_at(b) * (b - a) / 2.0, b - (b - a) / 3.0),
                ] {
                    self.put(
                        out,
                        self.index[node],
                        add(start, mul(x, t)),
                        mul(dir, f),
                        [0.0; 3],
                    );
                }
            }
        }
    }

    /// When each point is built: with the first piece it is of.
    fn built(&self) -> Vec<u32> {
        let mut out = vec![u32::MAX; self.mesh.at.len()];
        let mut put = |n: usize, k: u32| out[n] = out[n].min(k);
        for (m, on) in self.model.members.iter().zip(&self.mesh.along) {
            on.iter().for_each(|(_, n)| put(*n, m.stage));
        }
        for t in &self.mesh.triangles {
            let k = self.model.slabs[t.slab].stage;
            t.nodes.iter().for_each(|n| put(*n, k));
        }
        out
    }

    /// The loads of a case: all, or those on the pieces of one stage.
    fn loads(&self, case: usize, stage: Option<u32>) -> Result<Loads, Refusal> {
        let n = self.stretches.len();
        let built = stage.map(|_| self.built());
        let now = |k: u32| stage.is_none_or(|s| s == k);
        let mut out = Loads {
            nodes: vec![0.0; 6 * self.mesh.at.len()],
            lines: vec![Vec::new(); n],
            points: vec![Vec::new(); n],
            strains: vec![[0.0; 3]; n],
            swell: vec![0.0; self.model.slabs.len()],
            total: [0.0; 6],
            settle: vec![0.0; 6 * self.mesh.at.len()],
        };
        let member = |id: &str| {
            self.model
                .members
                .iter()
                .position(|m| m.id == id)
                .unwrap_or(0)
        };
        let slab = |id: &String| self.model.slabs.iter().find(|s| &s.id == id);
        for load in &self.model.cases[case].loads {
            let here = match load {
                Load::Node { node, .. } => built.as_ref().is_none_or(|b| now(b[self.index[node]])),
                Load::Line { member: id, .. } | Load::Point { member: id, .. } => {
                    now(self.model.members[member(id)].stage)
                }
                Load::Area { slab: id, .. } | Load::Push { slab: id, .. } => {
                    slab(id).is_some_and(|s| now(s.stage))
                }
                // Over slabs of one floor.
                Load::Strip { slabs, .. }
                | Load::Patch { slabs, .. }
                | Load::Spot { slabs, .. } => {
                    slabs.first().and_then(slab).is_some_and(|s| now(s.stage))
                }
                _ => true,
            };
            if !here {
                continue;
            }
            match load {
                Load::Node { node, f } => {
                    let k = self.index[node];
                    self.put(
                        &mut out,
                        k,
                        self.mesh.at[k],
                        [f[0], f[1], f[2]],
                        [f[3], f[4], f[5]],
                    );
                }
                Load::Line {
                    member: id,
                    dir,
                    q,
                    from,
                    to,
                } => {
                    self.line(
                        &mut out,
                        member(id),
                        *dir,
                        *q,
                        from.unwrap_or(0.0),
                        to.unwrap_or(f64::MAX),
                    );
                }
                Load::Point { member: id, at, f } => {
                    let k = member(id);
                    let m = &self.model.members[k];
                    let start = add(self.model.nodes[self.index[&m.i]].at, m.offset[0]);
                    let place = add(start, mul(self.turn[k][0], *at));
                    let (force, couple) = ([f[0], f[1], f[2]], [f[3], f[4], f[5]]);
                    let on = self.stretches.iter().enumerate().find(|(_, s)| {
                        s.member == k && *at >= s.from - 1e-9 && *at <= s.from + s.l + 1e-9
                    });
                    match on {
                        Some((e, s)) => {
                            let (p, q) = (
                                to_local(&self.turn[k], force),
                                to_local(&self.turn[k], couple),
                            );
                            let p = [p[0], p[1], p[2], q[0], q[1], q[2]];
                            let x = (*at - s.from).clamp(0.0, s.l);
                            out.points[e].push((x, p));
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
                Load::Push {
                    slab,
                    dir,
                    top,
                    q,
                    more,
                } => {
                    let of = self.model.slabs.iter().position(|s| &s.id == slab);
                    for (k, piece) in self.mesh.triangles.iter().enumerate() {
                        if Some(piece.slab) != of {
                            continue;
                        }
                        // By the middles of its sides: exact for what grows
                        // evenly.
                        let area = self.triangle(k).0.area() / 6.0;
                        let middle = piece.nodes.map(|n| self.mesh.at[n][2] / 3.0);
                        let under = middle.iter().sum::<f64>() < *top;
                        for e in 0..3 {
                            let ends = [piece.nodes[e], piece.nodes[(e + 1) % 3]];
                            let deep =
                                top - 0.5 * (self.mesh.at[ends[0]][2] + self.mesh.at[ends[1]][2]);
                            if deep > NEAR || deep > -NEAR && under {
                                let f = mul(*dir, area * (q + more * deep));
                                for n in ends {
                                    self.put(&mut out, n, self.mesh.at[n], f, [0.0; 3]);
                                }
                            }
                        }
                    }
                }
                Load::Strip { slabs, from, to, f } => {
                    self.strip(&mut out, &self.over(slabs), *from, *to, f)?;
                }
                Load::Patch { slabs, outline, q } => {
                    self.patch(&mut out, &self.over(slabs), outline, *q)?;
                }
                Load::Spot { slabs, at, f } => {
                    let of = self.over(slabs);
                    let Some((n, p)) = of.iter().find(|(_, p)| weights(p, *at).is_some()) else {
                        return refuse("load-off-slab", slabs.join(" "));
                    };
                    self.share(&mut out, n, p, *at, f);
                }
                Load::Weight { factor } => {
                    for (k, m) in self
                        .model
                        .members
                        .iter()
                        .enumerate()
                        .filter(|(_, m)| m.weight > 0.0 && now(m.stage))
                    {
                        let q = m.weight * m.a * factor;
                        self.line(&mut out, k, [0.0, 0.0, -1.0], [q, q], 0.0, f64::MAX);
                    }
                    self.area(
                        &mut out,
                        |s| now(self.model.slabs[s].stage),
                        |s| {
                            let s = &self.model.slabs[s];
                            [0.0, 0.0, -s.weight * s.t * factor]
                        },
                    );
                }
                Load::Floor { floor, f, at } => {
                    let k = self
                        .model
                        .floors
                        .iter()
                        .position(|x| &x.id == floor)
                        .unwrap_or(0);
                    // On the floor itself: spread over its points as forces
                    // that add up to the same three.
                    let Level { mid, points, .. } = &self.floors[k];
                    let turned = f[2] + (at[0] - mid[0]) * f[1] - (at[1] - mid[1]) * f[0];
                    let share = 1.0 / points.len() as f64;
                    let about: f64 = points
                        .iter()
                        .map(|n| {
                            (self.mesh.at[*n][0] - mid[0]).powi(2)
                                + (self.mesh.at[*n][1] - mid[1]).powi(2)
                        })
                        .sum();
                    for &n in points {
                        let p = self.mesh.at[n];
                        let c = if about > 1e-9 { turned / about } else { 0.0 };
                        let force = [
                            f[0] * share - c * (p[1] - mid[1]),
                            f[1] * share + c * (p[0] - mid[0]),
                            0.0,
                        ];
                        let couple = [0.0, 0.0, if about > 1e-9 { 0.0 } else { turned * share }];
                        self.put(&mut out, n, p, force, couple);
                    }
                }
                Load::Strain {
                    member: id,
                    axial,
                    ky,
                    kz,
                } => {
                    let k = member(id);
                    for e in 0..n {
                        if self.stretches[e].member == k {
                            for (v, w) in out.strains[e].iter_mut().zip([*axial, *ky, *kz]) {
                                *v += w;
                            }
                        }
                    }
                }
                Load::Swell { slab: id, strain } => {
                    let of = self.model.slabs.iter().position(|s| &s.id == id);
                    out.swell[of.unwrap_or(0)] += strain;
                }
                Load::Settle { node, u } => {
                    let k = self.index[node];
                    for d in 0..6 {
                        let held = self.rows[6 * k + d].is_empty();
                        let floor = self.floors.iter().any(|f| f.holds.contains(&(k, d)));
                        if u[d] != 0.0 && (!held || floor) {
                            return refuse("settle-free", node);
                        }
                        out.settle[6 * k + d] += u[d];
                    }
                }
            }
        }
        // What follows a node that moved moves with it.
        if out.settle.iter().any(|v| *v != 0.0) {
            for resting in [false, true] {
                for (n, f) in self.follow.iter().enumerate() {
                    let Some((to, arm)) = f else { continue };
                    if arm.is_none() != resting {
                        continue;
                    }
                    let u: [f64; 6] = std::array::from_fn(|d| out.settle[6 * to + d]);
                    let turned = arm.map_or([0.0; 3], |a| cross([u[3], u[4], u[5]], a));
                    for d in 0..3 {
                        out.settle[6 * n + d] = u[d] + turned[d];
                        out.settle[6 * n + 3 + d] = if resting { 0.0 } else { u[3 + d] };
                    }
                }
            }
        }
        Ok(out)
    }

    /// The loads on a stretch as its held ends would feel them, local.
    fn fixed(&self, k: usize, how: &Analysis, loads: &Loads) -> V12 {
        let bar = self.bar(k, Some(how));
        let mut out = [0.0; 12];
        let mut put = |f: V12| out.iter_mut().zip(f).for_each(|(a, b)| *a += b);
        for (a, b, qa, qb) in &loads.lines[k] {
            put(bar.spread(*a, *b, *qa, *qb));
        }
        for (x, p) in &loads.points[k] {
            put(bar.point(*x, *p));
        }
        let e = loads.strains[k];
        if e != [0.0; 3] {
            put(bar.strain(e[0], e[1], e[2]));
        }
        out
    }

    /// What the axial force of a stretch adds at an end that does not bend:
    /// its arm turns under it. Over the turns of the point, global.
    fn arm(&self, k: usize, e: usize, n: f64) -> [V3; 3] {
        let s = &self.stretches[k];
        let a = s.arms[e];
        let f = mul(self.turn[s.member][0], if e == 0 { -n } else { n });
        let own = dot(f, a);
        std::array::from_fn(|p| {
            std::array::from_fn(|q| {
                0.5 * (f[p] * a[q] + a[p] * f[q]) - if p == q { own } else { 0.0 }
            })
        })
    }

    fn area(&self, out: &mut Loads, of: impl Fn(usize) -> bool, q: impl Fn(usize) -> V3) {
        for (k, piece) in self
            .mesh
            .triangles
            .iter()
            .enumerate()
            .filter(|(_, t)| of(t.slab))
        {
            let share = mul(q(piece.slab), self.triangle(k).0.area() / 3.0);
            for n in piece.nodes {
                self.put(out, n, self.mesh.at[n], share, [0.0; 3]);
            }
        }
    }

    /// The triangles of the slabs named: their points, and where they are in
    /// plan.
    fn over(&self, slabs: &[String]) -> Vec<([usize; 3], Plan)> {
        let of = |k: usize| slabs.contains(&self.model.slabs[k].id);
        self.mesh
            .triangles
            .iter()
            .filter(|t| of(t.slab))
            .map(|t| {
                let p = t.nodes.map(|n| [self.mesh.at[n][0], self.mesh.at[n][1]]);
                (t.nodes, p)
            })
            .filter(|(_, p)| turned(p).abs() > 1e-9)
            .collect()
    }

    /// A force and a couple at a point of a triangle, on its three points as
    /// near as each is.
    fn share(&self, out: &mut Loads, nodes: &[usize; 3], p: &Plan, at: [f64; 2], f: &[f64; 6]) {
        for (n, w) in nodes.iter().zip(places(p, at)) {
            let (force, couple) = ([f[0], f[1], f[2]], [f[3], f[4], f[5]]);
            self.put(out, *n, self.mesh.at[*n], mul(force, w), mul(couple, w));
        }
    }

    fn strip(
        &self,
        out: &mut Loads,
        of: &[([usize; 3], Plan)],
        a: [f64; 2],
        b: [f64; 2],
        f: &[[f64; 6]; 2],
    ) -> Result<(), Refusal> {
        let along = |t: f64| [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
        let whole = (b[0] - a[0]).hypot(b[1] - a[1]);
        // Where it goes from one triangle to the next.
        let mut cuts = vec![0.0, 1.0];
        for (_, p) in of {
            for k in 0..3 {
                let (c, d) = (p[k], p[(k + 1) % 3]);
                let (s, r) = ([d[0] - c[0], d[1] - c[1]], [b[0] - a[0], b[1] - a[1]]);
                let den = r[0] * s[1] - r[1] * s[0];
                if den.abs() < 1e-9 * whole * s[0].hypot(s[1]) {
                    continue;
                }
                let g = [c[0] - a[0], c[1] - a[1]];
                let t = (g[0] * s[1] - g[1] * s[0]) / den;
                let u = (g[0] * r[1] - g[1] * r[0]) / den;
                if t > 0.0 && t < 1.0 && (-1e-9..=1.0 + 1e-9).contains(&u) {
                    cuts.push(t);
                }
            }
        }
        cuts.sort_by(f64::total_cmp);
        let mut found = 0.0;
        for c in cuts.windows(2) {
            let (mid, half) = (0.5 * (c[0] + c[1]), 0.5 * (c[1] - c[0]));
            if half < 1e-12 {
                continue;
            }
            let Some((n, p)) = of.iter().find(|(_, p)| weights(p, along(mid)).is_some()) else {
                continue;
            };
            found += 2.0 * half * whole;
            for g in [-1.0, 1.0] {
                let t = mid + g * half / 3.0_f64.sqrt();
                let here: [f64; 6] =
                    std::array::from_fn(|d| (f[0][d] + (f[1][d] - f[0][d]) * t) * half * whole);
                self.share(out, n, p, along(t), &here);
            }
        }
        if whole - found > 0.01 {
            return refuse("load-off-slab", format!("{:.3} {:.3}", a[0], a[1]));
        }
        Ok(())
    }

    fn patch(
        &self,
        out: &mut Loads,
        of: &[([usize; 3], Plan)],
        outline: &[[f64; 2]],
        q: V3,
    ) -> Result<(), Refusal> {
        let whole = ring_area(outline);
        let mut found = 0.0;
        for (n, p) in of {
            let cut = clipped(outline, p);
            for k in 1..cut.len().saturating_sub(1) {
                let part = [cut[0], cut[k], cut[k + 1]];
                // Drawn either way round, it weighs the same.
                let area = 0.5 * turned(&part) * whole.signum();
                let mid = [0, 1].map(|d| (part[0][d] + part[1][d] + part[2][d]) / 3.0);
                found += area;
                let f = mul(q, area);
                self.share(out, n, p, mid, &[f[0], f[1], f[2], 0.0, 0.0, 0.0]);
            }
        }
        if (whole.abs() - found).abs() > 1e-3 * whole.abs() + 1e-6 {
            let at = outline.first().copied().unwrap_or_default();
            return refuse("load-off-slab", format!("{:.3} {:.3}", at[0], at[1]));
        }
        Ok(())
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
        if self.stretches[k].release.iter().any(Option::is_some)
            && !release(&mut m, loads, &self.stretches[k].release)
        {
            return refuse(
                "member-loose",
                &self.model.members[self.stretches[k].member].id,
            );
        }
        Ok(m)
    }

    fn scatter(
        &self,
        nodes: &[usize],
        k: &dyn Fn(usize, usize) -> f64,
        out: &mut Vec<Triplet<usize, usize, f64>>,
    ) {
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
    fn slabs(&self, how: &Analysis, by: u32) -> Vec<Triplet<usize, usize, f64>> {
        (0..self.mesh.triangles.len())
            .into_par_iter()
            .filter(|k| self.model.slabs[self.mesh.triangles[*k].slab].stage <= by)
            .fold(Vec::new, |mut out, k| {
                let (nodes, g) = self.plate(k, how);
                self.scatter(&nodes, &|p, q| g[p][q], &mut out);
                out
            })
            .reduce(Vec::new, |mut a, mut b| {
                a.append(&mut b);
                a
            })
    }

    /// What the ground gives at each corner of a triangle, kN a metre.
    fn bed(&self, k: usize) -> f64 {
        let slab = &self.model.slabs[self.mesh.triangles[k].slab];
        match slab.bed > 0.0 {
            true => slab.bed * self.triangle(k).0.area().abs() / 3.0,
            false => 0.0,
        }
    }

    /// A triangle's stiffness over the global movements of its points, with
    /// that of the ground under it.
    fn plate(&self, k: usize, how: &Analysis) -> ([usize; 3], Vec<[f64; 18]>) {
        let piece = &self.mesh.triangles[k];
        let s = &self.model.slabs[piece.slab];
        let (tri, r) = self.triangle(k);
        let ground = self.bed(k);
        let [bends, whole] = soft(how, s);
        let c = s.e * s.t / (1.0 - s.nu * s.nu);
        let (nodes, tri) = if tri.area() < 0.0 {
            let n = piece.nodes;
            (
                [n[0], n[2], n[1]],
                Tri {
                    p: [tri.p[0], tri.p[2], tri.p[1]],
                },
            )
        } else {
            (piece.nodes, tri)
        };
        let k = tri.stiffness(c * s.t * s.t / 12.0 * bends, c * whole, s.nu);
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
        for corner in 0..3 {
            out[6 * corner + 2][6 * corner + 2] += ground;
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

    /// What moves when nothing should: a node or the bar or slab it is of,
    /// and which way.
    fn loose(&self, triplets: &[Triplet<usize, usize, f64>]) -> Option<Refusal> {
        let mut diagonal = vec![0.0; self.free];
        for t in triplets.iter().filter(|t| t.row == t.col) {
            diagonal[t.row] += t.val;
        }
        let small = diagonal.iter().copied().fold(0.0, f64::max) * 1e-13;
        let s: Vec<f64> = diagonal.iter().map(|d| 1.0 / d.max(small).sqrt()).collect();
        let mut scaled: Vec<_> = triplets
            .iter()
            .map(|t| Triplet::new(t.row, t.col, t.val * s[t.row] * s[t.col]))
            .collect();
        scaled.extend((0..self.free).map(|i| Triplet::new(i, i, 1e-12)));
        // The softest way it moves, and the stiffness against it, summed over
        // the pieces: next to nothing for what is loose, however small it is
        // for a slender or finely cut one.
        let mut v = Mat::from_fn(self.free, 1, |i, _| 1.0 + ((i * 7919) % 101) as f64 / 101.0);
        if let Some(l) = self.factor(&scaled) {
            for _ in 0..6 {
                let n = v.norm_l2();
                v = l.solve(&v * faer::Scale(1.0 / n));
            }
        } else {
            return Some(Refusal {
                code: "loose",
                about: String::new(),
            });
        }
        let n = v.norm_l2();
        v = &v * faer::Scale(1.0 / n);
        let stiff: f64 = scaled[..triplets.len()]
            .iter()
            .map(|t| t.val * v[(t.row, 0)] * v[(t.col, 0)] * if t.row == t.col { 1.0 } else { 2.0 })
            .sum();
        if stiff > 3e-14 {
            return None;
        }
        let u = |d: usize| {
            self.rows[d]
                .iter()
                .map(|(c, x)| x * v[(*c, 0)] * s[*c])
                .sum::<f64>()
                .abs()
        };
        // The movements first; turns only when nothing else moves.
        let most = |of: std::ops::Range<usize>| {
            (0..self.mesh.at.len())
                .flat_map(|n| of.clone().map(move |d| 6 * n + d))
                .map(|d| (u(d), d))
                .fold(
                    (0.0, 0),
                    |a, b| if b.0 > a.0 * (1.0 + 1e-9) { b } else { a },
                )
        };
        let (move_, turn) = (most(0..3), most(3..6));
        let (_, d) = if move_.0 > 1e-6 * turn.0 { move_ } else { turn };
        let words = ["ux", "uy", "uz", "rx", "ry", "rz"];
        let id = match self.model.nodes.get(d / 6) {
            Some(n) => &n.id,
            None => match self
                .mesh
                .triangles
                .iter()
                .find(|t| t.nodes.contains(&(d / 6)))
            {
                Some(t) => &self.model.slabs[t.slab].id,
                // Along a bar, or under the resting edge of a slab.
                None => match self.stretches.iter().find(|s| s.nodes.contains(&(d / 6))) {
                    Some(s) => &self.model.members[s.member].id,
                    None => {
                        let edge = self.mesh.resting.iter().find(|r| r.0 == d / 6);
                        let of =
                            |t: &&crate::mesh::Piece| edge.is_some_and(|r| t.nodes.contains(&r.1));
                        let slab = self.mesh.triangles.iter().find(of).map_or(0, |t| t.slab);
                        &self.model.slabs[slab].id
                    }
                },
            },
        };
        Some(Refusal {
            code: "loose",
            about: format!("{id} {}", words[d % 6]),
        })
    }

    fn supports(&self, out: &mut Vec<Triplet<usize, usize, f64>>) {
        for s in &self.model.supports {
            let n = self.index[&s.node];
            self.scatter(
                &[n],
                &|p, q| {
                    if p == q && !s.fix[p] {
                        s.spring[p]
                    } else {
                        0.0
                    }
                },
                out,
            );
        }
    }

    fn gather(&self, u: &[f64], nodes: [usize; 2]) -> V12 {
        let mut v = [0.0; 12];
        v[..6].copy_from_slice(&u[6 * nodes[0]..6 * nodes[0] + 6]);
        v[6..].copy_from_slice(&u[6 * nodes[1]..6 * nodes[1] + 6]);
        v
    }

    /// Everything an analysis asks for; `done` is told of each set.
    pub fn run(
        &self,
        how: &Analysis,
        done: &(dyn Fn(&str) + Sync),
    ) -> Result<Vec<Solved>, Refusal> {
        let mut still = self.slabs(how, u32::MAX);
        self.supports(&mut still);
        let bars = |axial: Option<&[f64]>,
                    by: u32|
         -> Result<Vec<Triplet<usize, usize, f64>>, Refusal> {
            let mut out = Vec::new();
            for k in (0..self.stretches.len()).filter(|k| self.stage(*k) <= by) {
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
                if let Some(n) = axial.map(|n| n[k]) {
                    for e in 0..2 {
                        let g = self.arm(k, e, n);
                        let turns =
                            |p: usize, q: usize| if p > 2 && q > 2 { g[p - 3][q - 3] } else { 0.0 };
                        self.scatter(&self.stretches[k].nodes[e..=e], &turns, &mut out);
                    }
                }
            }
            Ok(out)
        };
        let mut first = still.clone();
        first.extend(bars(None, u32::MAX)?);
        if self.free > 0
            && let Some(loose) = self.loose(&first)
        {
            return Err(loose);
        }
        let Some(first) = self.factor(&first) else {
            return refuse("loose", "");
        };
        // What stands by each stage, and the loads that come with it.
        let mut stages = Vec::new();
        if how.sets.iter().any(|s| s.staged) {
            let mut numbers: Vec<u32> = self.model.members.iter().map(|m| m.stage).collect();
            numbers.extend(self.model.slabs.iter().map(|s| s.stage));
            numbers.sort_unstable();
            numbers.dedup();
            stages = numbers
                .into_par_iter()
                .map(|by| {
                    let mut k = self.slabs(how, by);
                    self.supports(&mut k);
                    k.extend(bars(None, by)?);
                    // What is still to be built stays where it is.
                    let mut there = vec![false; self.free];
                    k.iter()
                        .filter(|t| t.row == t.col && t.val != 0.0)
                        .for_each(|t| there[t.row] = true);
                    k.extend(
                        (0..self.free)
                            .filter(|i| !there[*i])
                            .map(|i| Triplet::new(i, i, 1.0)),
                    );
                    if self.free > 0
                        && let Some(loose) = self.loose(&k)
                    {
                        return refuse("staged-loose", format!("{by} {}", loose.about));
                    }
                    let loads = (0..self.cases.len())
                        .map(|c| self.loads(c, Some(by)))
                        .collect::<Result<Vec<_>, _>>()?;
                    match self.factor(&k) {
                        Some(l) => Ok((by, l, loads)),
                        None => refuse("staged-loose", by),
                    }
                })
                .collect::<Result<_, _>>()?;
        }
        let built = self.built();
        how.sets
            .par_iter()
            .map(|set| {
                let loads = self.sum(set, &self.cases);
                let mut solved = if set.staged && !stages.is_empty() {
                    let mut whole: Option<Solved> = None;
                    for (by, l, cases) in &stages {
                        let mut next = self.solve(how, set, &self.sum(set, cases), l, None, *by)?;
                        next.since = vec![(*by, next.u.clone())];
                        whole = Some(match whole {
                            Some(w) => w.grown(next),
                            None => next,
                        });
                    }
                    let Some(mut whole) = whole else {
                        return refuse("staged-loose", "");
                    };
                    for (n, k) in built.iter().enumerate() {
                        for d in 6 * n..6 * n + 6 {
                            whole.u[d] = whole.felt(*k)[d];
                        }
                    }
                    whole
                } else {
                    self.solve(how, set, &loads, &first, None, u32::MAX)?
                };
                if how.second != Second::No {
                    let axial = |s: &Solved| {
                        s.ends
                            .iter()
                            .map(|f| 0.5 * (f[6] - f[0]))
                            .collect::<Vec<_>>()
                    };
                    let mut n = axial(&solved);
                    let mut turns = 0;
                    loop {
                        turns += 1;
                        let mut t = still.clone();
                        t.extend(bars(Some(&n), u32::MAX)?);
                        let Some(l) = self.factor(&t) else {
                            return refuse("unstable", &set.id);
                        };
                        let next = self.solve(how, set, &loads, &l, Some(&n), u32::MAX)?;
                        let size = next.u.iter().fold(0.0_f64, |a, v| a.max(v.abs()));
                        let gap = next
                            .u
                            .iter()
                            .zip(&solved.u)
                            .fold(0.0_f64, |a, (p, q)| a.max((p - q).abs()));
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
                // Held by next to nothing: a movement as large as the model.
                let extent = |d: usize| {
                    let v = self.mesh.at.iter().map(|p| p[d]);
                    v.clone().fold(f64::MIN, f64::max) - v.fold(f64::MAX, f64::min)
                };
                let whole = (0..3).map(extent).fold(0.0, f64::max);
                if solved.u.chunks(6).any(|u| norm([u[0], u[1], u[2]]) > whole) {
                    return refuse("too-soft", &set.id);
                }
                // What comes down is what was put on, or the answer is not one.
                let reacted = self.reacted(&solved);
                let size: f64 = solved
                    .reactions
                    .iter()
                    .flat_map(|r| &r[..3])
                    .chain(&reacted[..3])
                    .map(|v| v.abs())
                    .sum();
                if (0..3).any(|d| (reacted[d] + solved.applied[d]).abs() > 1e-6 * size + 1e-5) {
                    return refuse("unbalanced", &set.id);
                }
                done(&set.id);
                Ok(solved)
            })
            .collect()
    }

    /// When a stretch is built.
    fn stage(&self, k: usize) -> u32 {
        self.model.members[self.stretches[k].member].stage
    }

    fn sum(&self, set: &Set, cases: &[Loads]) -> Loads {
        let n = self.stretches.len();
        let mut out = Loads {
            nodes: vec![0.0; 6 * self.mesh.at.len()],
            lines: vec![Vec::new(); n],
            points: vec![Vec::new(); n],
            strains: vec![[0.0; 3]; n],
            swell: vec![0.0; self.model.slabs.len()],
            total: [0.0; 6],
            settle: vec![0.0; 6 * self.mesh.at.len()],
        };
        for (c, l) in self.model.cases.iter().zip(cases) {
            let f = set.factors.get(&c.id).copied().unwrap_or(0.0);
            if f == 0.0 {
                continue;
            }
            let into =
                |a: &mut [f64], b: &[f64]| a.iter_mut().zip(b).for_each(|(x, y)| *x += f * y);
            into(&mut out.nodes, &l.nodes);
            into(&mut out.settle, &l.settle);
            into(&mut out.swell, &l.swell);
            into(&mut out.total, &l.total);
            for k in 0..n {
                into(&mut out.strains[k], &l.strains[k]);
                out.lines[k].extend(
                    l.lines[k]
                        .iter()
                        .map(|(a, b, p, q)| (*a, *b, mul(*p, f), mul(*q, f))),
                );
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
        by: u32,
    ) -> Result<Solved, Refusal> {
        // Each stretch with its loads, its ends let go; nothing of those not
        // built by this stage.
        let mut bars = Vec::with_capacity(self.stretches.len());
        for k in 0..self.stretches.len() {
            if self.stage(k) > by {
                bars.push(([[0.0; 12]; 12], [0.0; 12], [[0.0; 12]; 12]));
                continue;
            }
            let mut f = [self.fixed(k, how, loads)];
            let m = self.stretch(k, how, axial.map_or(0.0, |n| n[k]), &mut f)?;
            bars.push((m, f[0], self.reach(k)));
        }
        let settled = loads.settle.iter().any(|v| *v != 0.0);
        let mut nodes = loads.nodes.clone();
        self.swollen(how, loads, &mut nodes);
        let mut all = nodes.clone();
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
            for k in 0..self.mesh.triangles.len() {
                let (nodes, g) = self.plate(k, how);
                for p in 0..18 {
                    all[6 * nodes[p / 6] + p % 6] -= (0..18)
                        .map(|q| g[p][q] * loads.settle[6 * nodes[q / 6] + q % 6])
                        .sum::<f64>();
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

        // Forces at the ends, and what holds each point: the supports, the
        // node a rigid end follows, the floor.
        let mut ends = Vec::with_capacity(bars.len());
        let mut held: Vec<f64> = nodes.iter().map(|f| -f).collect();
        for (k, (m, f, t)) in bars.iter().enumerate() {
            let s = &self.stretches[k];
            let v = self.gather(&u, s.nodes);
            let v: V12 = std::array::from_fn(|a| (0..12).map(|b| t[a][b] * v[b]).sum());
            let end: V12 =
                std::array::from_fn(|a| (0..12).map(|b| m[a][b] * v[b]).sum::<f64>() - f[a]);
            for b in 0..12 {
                held[6 * s.nodes[b / 6] + b % 6] += (0..12).map(|a| t[a][b] * end[a]).sum::<f64>();
            }
            if let Some(n) = axial.map(|n| n[k]) {
                for e in 0..2 {
                    let g = self.arm(k, e, n);
                    let turn = 6 * s.nodes[e] + 3;
                    for p in 0..3 {
                        held[turn + p] += (0..3).map(|q| g[p][q] * u[turn + q]).sum::<f64>();
                    }
                }
            }
            ends.push(end);
        }
        // The points whose hold is asked for, and those that follow them.
        let mut asked = vec![false; self.mesh.at.len()];
        for s in &self.model.supports {
            asked[self.index[&s.node]] = true;
        }
        for n in self
            .floors
            .iter()
            .filter(|f| !f.holds.is_empty())
            .flat_map(|f| &f.points)
        {
            asked[*n] = true;
        }
        for resting in [false, true] {
            for (n, f) in self.follow.iter().enumerate() {
                if let Some((to, arm)) = f
                    && arm.is_none() == resting
                {
                    asked[n] = asked[*to];
                }
            }
        }
        for (k, t) in self.mesh.triangles.iter().enumerate() {
            if self.model.slabs[t.slab].stage > by || !t.nodes.iter().any(|n| asked[*n]) {
                continue;
            }
            let (nodes, g) = self.plate(k, how);
            for p in 0..18 {
                held[6 * nodes[p / 6] + p % 6] += (0..18)
                    .map(|q| g[p][q] * u[6 * nodes[q / 6] + q % 6])
                    .sum::<f64>();
            }
        }
        for resting in [true, false] {
            for (n, f) in self.follow.iter().enumerate() {
                let Some((to, arm)) = f else { continue };
                if arm.is_none() != resting || !asked[n] {
                    continue;
                }
                let force: V3 = std::array::from_fn(|d| held[6 * n + d]);
                let turned = arm.map_or([0.0; 3], |a| cross(a, force));
                for d in 0..3 {
                    held[6 * to + d] += force[d];
                    if !resting {
                        held[6 * to + 3 + d] += held[6 * n + 3 + d] + turned[d];
                    }
                }
            }
        }
        // A floor held at some points: what holds it all, shared by them.
        for f in self.floors.iter().filter(|f| !f.holds.is_empty()) {
            let mut g = [0.0; 3];
            for &n in &f.points {
                for d in [0, 1, 5] {
                    let c = f.row(self.mesh.at[n], d);
                    (0..3).for_each(|m| g[m] += c[m] * held[6 * n + d]);
                }
            }
            for s in &self.model.supports {
                let n = self.index[&s.node];
                for d in [0, 1, 5]
                    .into_iter()
                    .filter(|d| !s.fix[*d] && f.points.contains(&n))
                {
                    let c = f.row(self.mesh.at[n], d);
                    (0..3).for_each(|m| g[m] += c[m] * s.spring[d] * u[6 * n + d]);
                }
            }
            let rows: Vec<V3> = f
                .holds
                .iter()
                .map(|(n, d)| f.row(self.mesh.at[*n], *d))
                .collect();
            for ((n, d), v) in f.holds.iter().zip(shared(&rows, g)) {
                held[6 * n + d] = v;
            }
        }
        let reactions = self
            .model
            .supports
            .iter()
            .map(|s| {
                let n = self.index[&s.node];
                std::array::from_fn(|d| {
                    if s.fix[d] {
                        held[6 * n + d]
                    } else {
                        -s.spring[d] * u[6 * n + d]
                    }
                })
            })
            .collect();
        Ok(Solved {
            id: set.id.clone(),
            u,
            since: Vec::new(),
            ends,
            applied: loads.total,
            reactions,
            turns: 0,
        })
    }

    /// Reactions summed, with those of the ground: forces, and moments about
    /// the origin.
    pub fn reacted(&self, s: &Solved) -> [f64; 6] {
        let mut out = [0.0; 6];
        for (k, t) in self.mesh.triangles.iter().enumerate() {
            let ground = self.bed(k);
            if ground > 0.0 {
                for n in t.nodes {
                    let f = [0.0, 0.0, -ground * s.u[6 * n + 2]];
                    let m = cross(self.mesh.at[n], f);
                    for d in 0..3 {
                        out[d] += f[d];
                        out[3 + d] += m[d];
                    }
                }
            }
        }
        for (at, r) in self.model.supports.iter().zip(&s.reactions) {
            let p = self.mesh.at[self.index[&at.node]];
            let f = [r[0], r[1], r[2]];
            let m = add([r[3], r[4], r[5]], cross(p, f));
            for d in 0..3 {
                out[d] += f[d];
                out[3 + d] += m[d];
            }
        }
        out
    }

    /// The movements of the ends of a stretch itself, local: where an end is
    /// let go, not those of its point.
    fn own_ends(&self, k: usize, how: &Analysis, n: f64, v: &V12, f: &V12, end: &V12) -> V12 {
        let loose: Vec<usize> = (0..12)
            .filter(|d| self.stretches[k].release[*d].is_some())
            .collect();
        if loose.is_empty() {
            return *v;
        }
        let bar = self.bar(k, Some(how));
        let mut m = bar.stiffness();
        if n != 0.0 {
            let g = bar.geometric(n, how.second == Second::Full);
            (0..144).for_each(|q| m[q / 12][q % 12] += g[q / 12][q % 12]);
        }
        let size = loose.len();
        let mut a = Mat::<f64>::zeros(size, size);
        let mut b = Mat::<f64>::zeros(size, 1);
        for (i, r) in loose.iter().enumerate() {
            let held: f64 = (0..12)
                .filter(|q| !loose.contains(q))
                .map(|q| m[*r][q] * v[q])
                .sum();
            b[(i, 0)] = end[*r] + f[*r] - held;
            loose
                .iter()
                .enumerate()
                .for_each(|(j, q)| a[(i, j)] = m[*r][*q]);
        }
        let x = a.partial_piv_lu().solve(&b);
        let mut out = *v;
        loose
            .iter()
            .enumerate()
            .for_each(|(i, r)| out[*r] = x[(i, 0)]);
        out
    }

    /// What would hold the slabs that swell as they were, let go: forces that
    /// cancel one another.
    fn swollen(&self, how: &Analysis, loads: &Loads, out: &mut [f64]) {
        if loads.swell.iter().all(|e| *e == 0.0) {
            return;
        }
        for (k, t) in self.mesh.triangles.iter().enumerate() {
            let e = loads.swell[t.slab];
            if e == 0.0 {
                continue;
            }
            let (nodes, g) = self.plate(k, how);
            let first = self.mesh.at[nodes[0]];
            let free: [V3; 3] = std::array::from_fn(|i| mul(sub(self.mesh.at[nodes[i]], first), e));
            for p in 0..18 {
                out[6 * nodes[p / 6] + p % 6] += (0..18)
                    .filter(|q| q % 6 < 3)
                    .map(|q| g[p][q] * free[q / 6][q % 6])
                    .sum::<f64>();
            }
        }
    }

    /// What a slab hands a bar at the points it is cut at, spread along each
    /// of its stretches as a load, kN/m, over local y and z at both ends.
    /// Left at the points, the shear by a support would miss the half of a
    /// piece that goes straight into it. And the couples about z and y it
    /// hands over there, kNm/m: the twist of its edge, which bends the bar and
    /// is shear of it too (V = dM/dx).
    fn spread(&self, of: &[usize], s: &Solved) -> Vec<[[f64; 4]; 2]> {
        let mut at = vec![None; of.len() + 1];
        for (i, w) in of.windows(2).enumerate() {
            let (a, b) = (&self.stretches[w[0]], &self.stretches[w[1]]);
            if self.handed[b.nodes[0]] {
                let l = 0.5 * (a.l + b.l);
                let (p, q) = (&s.ends[w[0]], &s.ends[w[1]]);
                at[i + 1] = Some([
                    (q[1] + p[7]) / l,
                    (q[2] + p[8]) / l,
                    (-q[5] - p[11]) / l,
                    (q[4] + p[10]) / l,
                ]);
            }
        }
        (0..of.len())
            .map(|i| {
                [
                    at[i].or(at[i + 1]).unwrap_or_default(),
                    at[i + 1].or(at[i]).unwrap_or_default(),
                ]
            })
            .collect()
    }

    /// The couples and the axial force a slab hands a bar at the same points,
    /// spread too: what is added to N, T, My and Mz at both ends of each
    /// stretch, so that they run on from one to the next. Where a column or
    /// another bar holds it they stay as they are.
    fn eased(&self, of: &[usize], s: &Solved) -> Vec<[[f64; 4]; 2]> {
        let mut out = vec![[[0.0; 4]; 2]; of.len()];
        for (i, w) in of.windows(2).enumerate() {
            if self.handed[self.stretches[w[1]].nodes[0]] {
                let (a, b) = (&s.ends[w[0]], &s.ends[w[1]]);
                let before = [a[6], a[9], -a[10], a[11]];
                let after = [-b[0], -b[3], b[4], -b[5]];
                for d in 0..4 {
                    let half = 0.5 * (after[d] - before[d]);
                    out[i][1][d] = half;
                    out[i + 1][0][d] = -half;
                }
            }
        }
        out
    }

    #[cfg(test)]
    /// The forces and the movement along a bar, at about `count` places and
    /// on both sides of every point load.
    pub fn stations(
        &self,
        how: &Analysis,
        s: &Solved,
        member: usize,
        count: usize,
    ) -> Vec<Station> {
        self.stations_under(&self.laid(how, s), how, s, member, count)
    }

    /// All that a solved set has on the pieces.
    pub fn laid(&self, how: &Analysis, s: &Solved) -> Loads {
        let set = how.sets.iter().find(|x| x.id == s.id);
        let none = Set {
            id: String::new(),
            factors: Default::default(),
            staged: false,
        };
        self.sum(set.unwrap_or(&none), &self.cases)
    }

    /// The same for many bars of one set, whose loads were added up once. The
    /// places are those of every case, so that two sets can be added.
    pub fn stations_under(
        &self,
        loads: &Loads,
        how: &Analysis,
        s: &Solved,
        member: usize,
        count: usize,
    ) -> Vec<Station> {
        let of: Vec<usize> = (0..self.stretches.len())
            .filter(|k| self.stretches[*k].member == member)
            .collect();
        let whole: f64 = of.iter().map(|k| self.stretches[*k].l).sum();
        let handed = self.spread(&of, s);
        let eased = self.eased(&of, s);
        let felt = s.felt(self.model.members[member].stage);
        let mut out = Vec::new();
        for ((&k, w), ease) in of.iter().zip(&handed).zip(&eased) {
            let e = &self.stretches[k];
            let bar = self.bar(k, Some(how));
            let (lines, points, strain) = (&loads.lines[k], &loads.points[k], loads.strains[k]);
            let end = &s.ends[k];
            let axial = if how.second == Second::No {
                0.0
            } else {
                0.5 * (end[6] - end[0])
            };
            let v = self.gather(felt, e.nodes);
            let t = self.reach(k);
            let v: V12 = std::array::from_fn(|a| (0..12).map(|b| t[a][b] * v[b]).sum());
            let v = self.own_ends(k, how, axial, &v, &self.fixed(k, how, loads), end);
            // Forces just after `x` (`past`) or just before it.
            let at = |x: f64, past: bool| -> [f64; 6] {
                let mut p = [end[0], end[1], end[2]];
                // Moments of what lies before the section, about it.
                let mut m = add([end[3], end[4], end[5]], cross([-x, 0.0, 0.0], p));
                for (a, b, qa, qb) in lines {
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
                for (a, f) in points {
                    if *a < x - 1e-9 || (past && *a <= x + 1e-9) {
                        let force = [f[0], f[1], f[2]];
                        p = add(p, force);
                        m = add(add(m, [f[3], f[4], f[5]]), cross([a - x, 0.0, 0.0], force));
                    }
                }
                // The part before the section is held by the part after it.
                let mut out = [-p[0], p[1], p[2], -m[0], m[1], -m[2]];
                for (d, moment) in [(0, 5), (1, 4)] {
                    // As much as the slab handed over at both ends of the
                    // stretch, spread: the moments there stay.
                    let (a, b) = (w[0][d], w[1][d]);
                    let first = -(a / 3.0 + b / 6.0) * e.l;
                    let turned = w[0][2 + d] + (w[1][2 + d] - w[0][2 + d]) * x / e.l;
                    out[1 + d] += first + a * x + (b - a) * x * x / (2.0 * e.l) + turned;
                    out[moment] += first * x + a * x * x / 2.0 + (b - a) * x.powi(3) / (6.0 * e.l);
                }
                for (d, force) in [0, 3, 4, 5].into_iter().enumerate() {
                    out[force] += ease[0][d] + (ease[1][d] - ease[0][d]) * x / e.l;
                }
                out
            };
            // What the axial force adds to a moment: its arm is how far the
            // axis went off the line it started on.
            let chord = |d: usize, x: f64| (v[6 + d] - v[d]) * x / e.l;

            let n = ((count as f64 * e.l / whole).ceil() as usize).max(2);
            let mut places: Vec<(f64, bool)> = (0..=n)
                .map(|i| (e.l * i as f64 / n as f64, i < n))
                .collect();
            for (a, _) in self.cases.iter().flat_map(|c| &c.points[k]) {
                places.extend([(*a, false), (*a, true)]);
            }
            places.retain(|(x, past)| !(*x <= 0.0 && !past || *x >= e.l && *past));
            places.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
            places.dedup();

            // Deflection by adding up the curvature twice between the places
            // and the ends of the loads, then turned to fit the ends.
            const FINE: usize = 24;
            let mut cuts: Vec<f64> = (0..=FINE).map(|i| e.l * i as f64 / FINE as f64).collect();
            cuts.extend(places.iter().map(|p| p.0));
            cuts.extend(
                lines
                    .iter()
                    .flat_map(|l| [l.0, l.1])
                    .filter(|x| *x > 0.0 && *x < e.l),
            );
            cuts.sort_by(f64::total_cmp);
            cuts.dedup_by(|a, b| (*a - *b).abs() < 1e-12);
            let bend = |f: &[f64; 6], x: f64| {
                [
                    (f[5] + axial * chord(1, x)) / bar.eiz + strain[2],
                    (f[4] + axial * chord(2, x)) / bar.eiy - strain[1],
                ]
            };
            let mut deep = vec![[0.0; 2]];
            let mut turn = [0.0; 2];
            for c in cuts.windows(2) {
                let (x0, x1, step) = (c[0], c[1], c[1] - c[0]);
                let mid = 0.5 * (x0 + x1);
                let f = [at(x0, true), at(mid, true), at(x1, false)];
                let (c0, cm, c1) = (bend(&f[0], x0), bend(&f[1], mid), bend(&f[2], x1));
                let last = deep[deep.len() - 1];
                deep.push(std::array::from_fn(|d| {
                    let sheared =
                        (f[0][1 + d] + 4.0 * f[1][1 + d] + f[2][1 + d]) / [bar.gay, bar.gaz][d];
                    last[d] + turn[d] * step + step * step * (c0[d] + 2.0 * cm[d]) / 6.0
                        - step * sheared / 6.0
                }));
                (0..2).for_each(|d| turn[d] += step * (c0[d] + 4.0 * cm[d] + c1[d]) / 6.0);
            }
            let last = deep[deep.len() - 1];
            for (x, past) in places {
                let mut f = at(x, past);
                let raw = deep[cuts.iter().position(|c| (c - x).abs() < 1e-9).unwrap_or(0)];
                let to = x / e.l;
                let off = |d: usize| v[1 + d] + (v[7 + d] - v[1 + d] - last[d]) * to + raw[d];
                let u = [v[0] + (v[6] - v[0]) * to, off(0), off(1)];
                for (d, m) in [(1, 5), (2, 4)] {
                    f[m] += axial
                        * if how.second == Second::Full {
                            u[d] - v[d]
                        } else {
                            chord(d, x)
                        };
                }
                out.push(Station {
                    x: e.from + x,
                    f,
                    u,
                });
            }
        }
        out
    }

    /// Of the slabs, at every point, the mean of the pieces of one slab around
    /// it: bending moments mx, my, mxy (positive with the bottom pulled),
    /// shears qx, qy, and forces in its plane nx, ny, nxy (positive pulled),
    /// all per meter. One row per (slab, point), in order.
    pub fn moments(&self, how: &Analysis, s: &Solved) -> Vec<(usize, usize, [f64; 8])> {
        let swell = self.laid(how, s).swell;
        let mut at: std::collections::BTreeMap<(usize, usize), ([f64; 8], f64)> =
            Default::default();
        let mut put = |slab: usize, node: usize, area: f64, from: usize, v: &[f64]| {
            let e = at.entry((slab, node)).or_insert(([0.0; 8], 0.0));
            v.iter()
                .enumerate()
                .for_each(|(k, x)| e.0[from + k] += x * area);
            if from == 0 {
                e.1 += area;
            }
        };
        let turned = |k: usize| {
            let (mut tri, r) = self.triangle(k);
            let mut nodes = self.mesh.triangles[k].nodes;
            if tri.area() < 0.0 {
                nodes.swap(1, 2);
                tri.p.swap(1, 2);
            }
            (tri, r, nodes)
        };
        for (k, piece) in self.mesh.triangles.iter().enumerate() {
            let slab = &self.model.slabs[piece.slab];
            let (tri, r, nodes) = turned(k);
            let felt = s.felt(slab.stage);
            let mut w = [0.0; 9];
            let mut flat = [[0.0; 2]; 3];
            for (i, n) in nodes.iter().enumerate() {
                let d = &felt[6 * n..6 * n + 6];
                w[3 * i] = dot(r[2], [d[0], d[1], d[2]]);
                w[3 * i + 1] = dot(r[0], [d[3], d[4], d[5]]);
                w[3 * i + 2] = dot(r[1], [d[3], d[4], d[5]]);
                flat[i] = [0, 1].map(|a| dot(r[a], [d[0], d[1], d[2]]));
            }
            let [bends, whole] = soft(how, slab);
            let c = slab.e * slab.t / (1.0 - slab.nu * slab.nu);
            let d = c * slab.t * slab.t / 12.0 * bends;
            let c = c * whole;
            let law = |e: V3, k: f64| {
                [
                    k * (e[0] + slab.nu * e[1]),
                    k * (e[1] + slab.nu * e[0]),
                    k * 0.5 * (1.0 - slab.nu) * e[2],
                ]
            };
            let g = tri.slopes();
            let pull = |a: usize, b: usize| (0..3).map(|i| g[i][b] * flat[i][a]).sum::<f64>();
            let free = swell[piece.slab];
            let n = law(
                [
                    pull(0, 0) - free,
                    pull(1, 1) - free,
                    pull(0, 1) + pull(1, 0),
                ],
                c,
            );
            for (i, node) in nodes.iter().enumerate() {
                let mut corner = [0.0; 3];
                corner[i] = 1.0;
                let b = tri.curvature(corner);
                // The curvature is of the slope of the normal: the bottom is
                // pulled where it falls.
                let bent: V3 = std::array::from_fn(|q| (0..9).map(|p| -b[q][p] * w[p]).sum());
                put(piece.slab, *node, tri.area(), 0, &law(bent, d));
                put(piece.slab, *node, tri.area(), 5, &n);
            }
        }
        let mean: HashMap<(usize, usize), V3> = at
            .iter()
            .map(|(k, (v, a))| (*k, [v[0] / a, v[1] / a, v[2] / a]))
            .collect();
        // The shears are how the moments change: of the means, which run on
        // from piece to piece.
        let mut shear = Vec::new();
        for (k, piece) in self.mesh.triangles.iter().enumerate() {
            let (tri, _, nodes) = turned(k);
            let g = tri.slopes();
            let change = |m: usize, d: usize| {
                (0..3)
                    .map(|i| g[i][d] * mean[&(piece.slab, nodes[i])][m])
                    .sum::<f64>()
            };
            shear.push((
                piece.slab,
                nodes,
                tri.area(),
                [change(0, 0) + change(2, 1), change(2, 0) + change(1, 1)],
            ));
        }
        for (slab, nodes, area, q) in shear {
            for n in nodes {
                let e = at.entry((slab, n)).or_insert(([0.0; 8], area));
                e.0[3] += q[0] * area;
                e.0[4] += q[1] * area;
            }
        }
        at.into_iter()
            .map(|((slab, n), (v, a))| (slab, n, v.map(|x| x / a)))
            .collect()
    }

    /// The longest periods of vibration with the downward loads of `set` as
    /// masses, `count` of them or as many as there are.
    pub fn periods(&self, how: &Analysis, set: &Set, count: usize) -> Result<Vec<Mode>, Refusal> {
        let loads = self.sum(set, &self.cases);
        let mut down: Vec<f64> = (0..self.mesh.at.len())
            .map(|n| -loads.nodes[6 * n + 2])
            .collect();
        for (k, s) in self.stretches.iter().enumerate() {
            let f = self.fixed(k, how, &loads);
            for e in 0..2 {
                down[s.nodes[e]] -=
                    to_global(&self.turn[s.member], [f[6 * e], f[6 * e + 1], f[6 * e + 2]])[2];
            }
        }
        let mut k = self.slabs(how, u32::MAX);
        self.supports(&mut k);
        for e in 0..self.stretches.len() {
            let m = self.stretch(e, how, 0.0, &mut [])?;
            let t = self.reach(e);
            self.scatter(
                &self.stretches[e].nodes,
                &|p, q| {
                    (0..12)
                        .map(|a| (0..12).map(|b| t[a][p] * m[a][b] * t[b][q]).sum::<f64>())
                        .sum()
                },
                &mut k,
            );
        }
        let Some(l) = self.factor(&k) else {
            return refuse("loose", "");
        };
        let masses: Vec<(usize, f64)> = down
            .iter()
            .enumerate()
            .filter(|(_, m)| **m > 0.0)
            .map(|(n, m)| (n, m / G))
            .collect();
        if masses.is_empty() || self.free == 0 {
            return Ok(Vec::new());
        }
        let mass = |v: &Mat<f64>| -> Mat<f64> {
            let mut out = Mat::<f64>::zeros(self.free, v.ncols());
            for (n, m) in &masses {
                for row in &self.rows[6 * n..6 * n + 3] {
                    for c in 0..v.ncols() {
                        let a: f64 = row.iter().map(|(r, x)| x * v[(*r, c)]).sum();
                        for (r, x) in row {
                            out[(*r, c)] += x * a * m;
                        }
                    }
                }
            }
            out
        };
        let size = (2 * count + 4).min(self.free);
        let mut v = Mat::from_fn(self.free, size, |i, j| {
            (((i + 1) * (j + 3) * 7919) % 1013) as f64 / 1013.0 - 0.5
        });
        let mut last: Vec<f64> = Vec::new();
        for _ in 0..200 {
            let kx = mass(&v);
            let x = l.solve(&kx);
            // The small problem in the space the shapes span: M y = λ K y.
            let a = x.transpose() * &kx; // xᵀ K x
            let b = x.transpose() * mass(&x); // xᵀ M x
            // Shapes that carry no mass of their own fall out.
            let Ok(e) = a.self_adjoint_eigen(Side::Lower) else {
                break;
            };
            let own = e.S().column_vector();
            let kept: Vec<usize> = (0..own.nrows())
                .filter(|i| own[*i] > 1e-12 * own[own.nrows() - 1])
                .collect();
            if kept.is_empty() {
                break;
            }
            let t = Mat::from_fn(own.nrows(), kept.len(), |i, j| {
                e.U()[(i, kept[j])] / own[kept[j]].sqrt()
            });
            let Ok(e) = (t.transpose() * &b * &t).self_adjoint_eigen(Side::Lower) else {
                break;
            };
            let now: Vec<f64> = (0..kept.len())
                .rev()
                .map(|i| e.S().column_vector()[i])
                .collect();
            let turned = Mat::from_fn(kept.len(), kept.len(), |i, j| {
                e.U()[(i, kept.len() - 1 - j)]
            });
            v = &x * (&t * &turned);
            for c in 0..v.ncols() {
                let n = v.col(c).norm_l2();
                (0..self.free).for_each(|r| v[(r, c)] /= n.max(1e-300));
            }
            let same = now.len() == last.len()
                && now
                    .iter()
                    .zip(&last)
                    .take(count)
                    .all(|(a, b)| (a - b).abs() <= 1e-10 * a.abs());
            last = now;
            if same {
                break;
            }
        }
        let all: f64 = masses.iter().map(|m| m.1).sum();
        let own = mass(&v);
        let modes = (0..count.min(last.len()))
            .filter(|c| last[*c] > 1e-12 * last[0])
            .map(|c| {
                let modal: f64 = (0..self.free).map(|r| v[(r, c)] * own[(r, c)]).sum();
                let along = |d: usize| -> f64 {
                    let move_ = |n: usize| {
                        self.rows[6 * n + d]
                            .iter()
                            .map(|(r, x)| x * v[(*r, c)])
                            .sum::<f64>()
                    };
                    masses.iter().map(|(n, m)| m * move_(*n)).sum()
                };
                Mode {
                    period: std::f64::consts::TAU * last[c].sqrt(),
                    mass: std::array::from_fn(|d| along(d).powi(2) / (modal * all)),
                }
            });
        Ok(modes.collect())
    }
}

/// A triangle in plan.
type Plan = [[f64; 2]; 3];

/// What a slab keeps of its stiffness, to bend and in its plane.
fn soft(how: &Analysis, slab: &Slab) -> [f64; 2] {
    let of = |kind: &str| how.bending.get(kind).copied().unwrap_or(1.0);
    match slab.wall {
        true => [of("wall"); 2],
        false => [of("slab"), 1.0],
    }
}

/// Twice its area, positive counter-clockwise.
fn turned(p: &Plan) -> f64 {
    (p[1][0] - p[0][0]) * (p[2][1] - p[0][1]) - (p[1][1] - p[0][1]) * (p[2][0] - p[0][0])
}

/// How near a point is to each corner of a triangle; they add up to one.
fn places(p: &Plan, at: [f64; 2]) -> [f64; 3] {
    let all = turned(p);
    [
        turned(&[at, p[1], p[2]]) / all,
        turned(&[p[0], at, p[2]]) / all,
        turned(&[p[0], p[1], at]) / all,
    ]
}

/// The same for a point inside it, or on its edge.
fn weights(p: &Plan, at: [f64; 2]) -> Option<[f64; 3]> {
    let w = places(p, at);
    let longest = (0..3)
        .map(|k| (p[k][0] - p[(k + 1) % 3][0]).hypot(p[k][1] - p[(k + 1) % 3][1]))
        .fold(0.0, f64::max);
    // A millimetre out of it is on it.
    let slack = 1e-3 * longest / turned(p).abs();
    w.iter().all(|v| *v >= -slack).then_some(w)
}

fn ring_area(ring: &[[f64; 2]]) -> f64 {
    (0..ring.len())
        .map(|k| {
            let (a, b) = (ring[k], ring[(k + 1) % ring.len()]);
            0.5 * (a[0] * b[1] - a[1] * b[0])
        })
        .sum()
}

/// What of an outline lies in a triangle (Sutherland and Hodgman).
fn clipped(outline: &[[f64; 2]], p: &Plan) -> Vec<[f64; 2]> {
    let way = turned(p).signum();
    let mut left = outline.to_vec();
    for k in 0..3 {
        let (a, b) = (p[k], p[(k + 1) % 3]);
        let side = |q: [f64; 2]| way * turned(&[a, b, q]);
        let mut next = Vec::with_capacity(left.len() + 1);
        for (i, q) in left.iter().enumerate() {
            let r = left[(i + 1) % left.len()];
            let (s, t) = (side(*q), side(r));
            if s >= 0.0 {
                next.push(*q);
            }
            if (s > 0.0 && t < 0.0) || (s < 0.0 && t > 0.0) {
                let u = s / (s - t);
                next.push([q[0] + (r[0] - q[0]) * u, q[1] + (r[1] - q[1]) * u]);
            }
        }
        left = next;
    }
    left
}

/// Entries of the same free movement added up, those that cancel left out.
fn joined(row: impl Iterator<Item = (usize, f64)>) -> Row {
    let mut out: std::collections::BTreeMap<usize, f64> = Default::default();
    row.for_each(|(c, v)| *out.entry(c).or_insert(0.0) += v);
    out.into_iter().filter(|(_, v)| v.abs() > 1e-13).collect()
}

/// The three movements of a floor over the free ones: as many of its own as
/// the supports in it leave.
fn own_rows(level: &Level, mesh: &Mesh, free: &mut usize) -> [Row; 3] {
    let mut left: Vec<V3> = level
        .holds
        .iter()
        .map(|(n, d)| level.row(mesh.at[*n], *d))
        .collect();
    // Each hold gives one movement in terms of the others.
    let mut given: Vec<(usize, V3)> = Vec::new();
    for c in 0..3 {
        let size = |r: &V3| r[c].abs() / r.iter().fold(1e-300, |a: f64, v| a.max(v.abs()));
        let Some(k) = (0..left.len()).max_by(|a, b| size(&left[*a]).total_cmp(&size(&left[*b])))
        else {
            break;
        };
        if size(&left[k]) < 1e-9 || norm(left[k]) < 1e-9 {
            continue;
        }
        let pivot = mul(left[k], 1.0 / left[k][c]);
        left.swap_remove(k);
        let clear = |r: &mut V3| *r = sub(*r, mul(pivot, r[c]));
        left.iter_mut().for_each(clear);
        given.iter_mut().for_each(|(_, r)| clear(r));
        given.push((c, pivot));
    }
    let mut own = [None; 3];
    for c in 0..3 {
        if !given.iter().any(|(g, _)| *g == c) {
            own[c] = Some(*free);
            *free += 1;
        }
    }
    std::array::from_fn(|c| match given.iter().find(|(g, _)| *g == c) {
        Some((_, r)) => (0..3)
            .filter(|q| *q != c)
            .filter_map(|q| own[q].map(|f| (f, -r[q])))
            .collect(),
        None => own[c].map(|f| (f, 1.0)).into_iter().collect(),
    })
}

/// The hold of each of `rows` that together make `g`, the least there are.
fn shared(rows: &[V3], g: V3) -> Vec<f64> {
    let mut a = Mat::<f64>::zeros(3, 3);
    for r in rows {
        (0..9).for_each(|q| a[(q / 3, q % 3)] += r[q / 3] * r[q % 3]);
    }
    let soft = 1e-13 * (a[(0, 0)] + a[(1, 1)] + a[(2, 2)]);
    (0..3).for_each(|q| a[(q, q)] += soft);
    let y = a.partial_piv_lu().solve(&Mat::from_fn(3, 1, |i, _| g[i]));
    rows.iter()
        .map(|r| (0..3).map(|q| r[q] * y[(q, 0)]).sum())
        .collect()
}

/// Points between those of each bar, so that no stretch of it is longer than
/// one in [`PIECES`].
fn finer(model: &Model, mesh: &mut Mesh) {
    for (m, on) in model.members.iter().zip(&mut mesh.along) {
        let (a, b, whole) = (
            mesh.at[on[0].1],
            mesh.at[on[on.len() - 1].1],
            on[on.len() - 1].0,
        );
        let (first, last) = (m.rigid[0], whole - m.rigid[1]);
        let mut out = vec![on[0]];
        for w in on.windows(2) {
            let (p, q) = (w[0].0.max(first), w[1].0.min(last));
            let n = ((q - p) / (last - first) * PIECES - 1e-6).ceil().max(1.0) as usize;
            for k in 1..n {
                let t = p + (q - p) * k as f64 / n as f64;
                mesh.at.push(add(a, mul(sub(b, a), t / whole)));
                out.push((t, mesh.at.len() - 1));
            }
            out.push(w[1]);
        }
        *on = out;
    }
}
