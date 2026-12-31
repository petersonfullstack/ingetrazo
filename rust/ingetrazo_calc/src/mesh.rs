// SPDX-License-Identifier: GPL-3.0-or-later
//! The slabs cut in triangles, with the bars that run in their plane cut at
//! the same points: slabs and beams meet at every one of them.

use crate::element::Axes;
use crate::model::{Model, Refusal, V3, add, cross, dot, mul, norm, refuse, sub, unit};
use spade::{ConstrainedDelaunayTriangulation, Point2, Triangulation};
use std::collections::{BTreeSet, HashMap};

/// Points nearer than this are one, m.
pub const NEAR: f64 = 1e-3;
/// A bar this near a slab it is not joined to is told of, m.
const TOLD: f64 = 0.05;

#[derive(Debug, Clone)]
pub struct Piece {
    pub slab: usize,
    pub nodes: [usize; 3],
}

#[derive(Debug, Default)]
pub struct Mesh {
    /// The nodes of the model first, in its order.
    pub at: Vec<V3>,
    pub triangles: Vec<Piece>,
    /// Points of a slab's resting edge: the point it lies on, and its own.
    pub resting: Vec<(usize, usize)>,
    /// The points on each bar in order, with their distance from `i` along
    /// the line between its nodes.
    pub along: Vec<Vec<(f64, usize)>>,
    /// The axes the moments of each slab are given in.
    pub axes: Vec<Axes>,
    /// What can be solved and may not be what was meant.
    pub warnings: Vec<Refusal>,
}

struct Points {
    at: Vec<V3>,
    cells: HashMap<[i64; 3], Vec<usize>>,
}

impl Points {
    fn cell(p: V3) -> [i64; 3] {
        p.map(|v| (v / 0.01).floor() as i64)
    }

    fn find(&self, p: V3) -> Option<usize> {
        let c = Self::cell(p);
        let mut best = None;
        for x in -1..=1 {
            for y in -1..=1 {
                for z in -1..=1 {
                    for &i in self
                        .cells
                        .get(&[c[0] + x, c[1] + y, c[2] + z])
                        .into_iter()
                        .flatten()
                    {
                        let d = norm(sub(self.at[i], p));
                        if d < NEAR && best.is_none_or(|(b, _)| d < b) {
                            best = Some((d, i));
                        }
                    }
                }
            }
        }
        best.map(|(_, i)| i)
    }

    fn put(&mut self, p: V3) -> usize {
        self.at.push(p);
        self.cells
            .entry(Self::cell(p))
            .or_default()
            .push(self.at.len() - 1);
        self.at.len() - 1
    }

    fn place(&mut self, p: V3) -> usize {
        self.find(p).unwrap_or_else(|| self.put(p))
    }
}

/// Where `p` falls on the segment, 0 to 1, when it lies on it.
fn on(p: [f64; 2], a: [f64; 2], b: [f64; 2], near: f64) -> Option<f64> {
    let d = [b[0] - a[0], b[1] - a[1]];
    let l2 = d[0] * d[0] + d[1] * d[1];
    let t = ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / l2;
    let off = ((p[0] - a[0]) * d[1] - (p[1] - a[1]) * d[0]).abs() / l2.sqrt();
    let slack = near / l2.sqrt();
    (off < near && t > -slack && t < 1.0 + slack).then(|| t.clamp(0.0, 1.0))
}

fn inside(p: [f64; 2], ring: &[[f64; 2]]) -> bool {
    let mut odd = false;
    for (k, a) in ring.iter().enumerate() {
        let b = ring[(k + 1) % ring.len()];
        if (a[1] > p[1]) != (b[1] > p[1])
            && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]
        {
            odd = !odd;
        }
    }
    odd
}

/// Whether two segments cross at a point inside both.
fn cross_at(a: [[f64; 2]; 2], b: [[f64; 2]; 2]) -> bool {
    let side = |p: [f64; 2], s: [[f64; 2]; 2]| {
        let d = [s[1][0] - s[0][0], s[1][1] - s[0][1]];
        ((p[1] - s[0][1]) * d[0] - (p[0] - s[0][0]) * d[1]) / d[0].hypot(d[1]).max(1e-300)
    };
    let apart = |p: f64, q: f64| (p > NEAR && q < -NEAR) || (p < -NEAR && q > NEAR);
    apart(side(a[0], b), side(a[1], b)) && apart(side(b[0], a), side(b[1], a))
}

/// The outline does not cross itself, and its holes lie inside it, apart.
fn sound(rings: &[Vec<[f64; 2]>], id: &str) -> Result<(), Refusal> {
    let sides = |r: &[[f64; 2]]| {
        (0..r.len())
            .map(|k| [r[k], r[(k + 1) % r.len()]])
            .collect::<Vec<_>>()
    };
    for r in rings {
        let s = sides(r);
        if (0..s.len()).any(|i| s[i + 1..].iter().any(|b| cross_at(s[i], *b))) {
            return refuse("slab-crossed", id);
        }
    }
    let lies =
        |p: [f64; 2], r: &[[f64; 2]]| sides(r).iter().any(|s| on(p, s[0], s[1], NEAR).is_some());
    for (k, h) in rings.iter().enumerate().skip(1) {
        let out = h
            .iter()
            .any(|p| !inside(*p, &rings[0]) && !lies(*p, &rings[0]));
        let over = rings.iter().enumerate().any(|(j, r)| {
            j != k
                && sides(h)
                    .iter()
                    .any(|a| sides(r).iter().any(|b| cross_at(*a, *b)))
                || (j > k && r.iter().any(|p| inside(*p, h) && !lies(*p, h)))
        });
        if out || over {
            return refuse("slab-hole", id);
        }
    }
    Ok(())
}

/// The normal of a closed outline (Newell), upwards.
fn normal(ring: &[V3]) -> Option<V3> {
    let mut n = [0.0; 3];
    for (k, a) in ring.iter().enumerate() {
        n = add(
            n,
            cross(sub(*a, ring[0]), sub(ring[(k + 1) % ring.len()], ring[0])),
        );
    }
    let up = if n[2].abs() > 1e-9 { n[2] } else { n[0] + n[1] };
    (norm(n) > 1e-6).then(|| mul(unit(n), if up < 0.0 { -1.0 } else { 1.0 }))
}

/// Where two bars that are not in line touch.
fn meet(a: [V3; 2], b: [V3; 2]) -> Option<V3> {
    let (u, v, w) = (sub(a[1], a[0]), sub(b[1], b[0]), sub(b[0], a[0]));
    let n = cross(u, v);
    let d = dot(n, n);
    if d < 1e-6 * dot(u, u) * dot(v, v) || dot(w, n).abs() > NEAR * d.sqrt() {
        return None;
    }
    let (s, t) = (dot(cross(w, v), n) / d, dot(cross(w, u), n) / d);
    let (es, et) = (NEAR / norm(u), NEAR / norm(v));
    ((-es..=1.0 + es).contains(&s) && (-et..=1.0 + et).contains(&t)).then(|| add(a[0], mul(u, s)))
}

struct Plane {
    origin: V3,
    axes: Axes,
    slabs: Vec<usize>,
}

impl Plane {
    fn flat(&self, p: V3) -> [f64; 2] {
        let d = sub(p, self.origin);
        [dot(d, self.axes[0]), dot(d, self.axes[1])]
    }
    fn lift(&self, p: [f64; 2]) -> V3 {
        add(
            self.origin,
            add(mul(self.axes[0], p[0]), mul(self.axes[1], p[1])),
        )
    }
    fn off(&self, p: V3) -> f64 {
        dot(sub(p, self.origin), self.axes[2]).abs()
    }
}

pub fn build(model: &Model) -> Result<Mesh, Refusal> {
    let mut points = Points {
        at: Vec::new(),
        cells: HashMap::new(),
    };
    for n in &model.nodes {
        if let Some(twin) = points.find(n.at) {
            return refuse("node-twin", format!("{} {}", model.nodes[twin].id, n.id));
        }
        points.put(n.at);
    }
    let index: HashMap<&str, usize> = model
        .nodes
        .iter()
        .enumerate()
        .map(|(i, n)| (n.id.as_str(), i))
        .collect();
    let ends: Vec<[usize; 2]> = model
        .members
        .iter()
        .map(|m| [index[m.i.as_str()], index[m.j.as_str()]])
        .collect();

    let mut planes: Vec<Plane> = Vec::new();
    let mut axes = Vec::new();
    for (k, s) in model.slabs.iter().enumerate() {
        let Some(n) = normal(&s.outline) else {
            return refuse("slab-outline", &s.id);
        };
        let near = s.axis.unwrap_or([1.0, 0.0, 0.0]);
        let flat = sub(near, mul(n, dot(near, n)));
        let x = if norm(flat) > 1e-3 {
            unit(flat)
        } else {
            unit(cross([0.0, 1.0, 0.0], n))
        };
        axes.push([x, cross(n, x), n]);
        let own = Plane {
            origin: s.outline[0],
            axes: axes[k],
            slabs: vec![k],
        };
        if s.outline
            .iter()
            .chain(s.holes.iter().flatten())
            .any(|p| own.off(*p) > NEAR)
        {
            return refuse("slab-bent", &s.id);
        }
        match planes
            .iter_mut()
            .find(|p| s.outline.iter().all(|q| p.off(*q) < NEAR))
        {
            Some(p) => p.slabs.push(k),
            None => planes.push(own),
        }
    }

    // Where planes meet they are cut at the same points: what one puts on a
    // line of both the others are given, till there is nothing new.
    let joints: Vec<[V3; 2]> = match planes.len() > 1 {
        true => planes.iter().flat_map(|p| met(model, p)).collect(),
        false => Vec::new(),
    };
    let nodes = points.at.len();
    let mut shared: Vec<V3> = Vec::new();
    let mut mesh = Mesh::default();
    for _ in 0..6 {
        points.at.truncate(nodes);
        points
            .cells
            .values_mut()
            .for_each(|c| c.retain(|i| *i < nodes));
        mesh = Mesh {
            axes: axes.clone(),
            ..Mesh::default()
        };
        for plane in &planes {
            triangles(model, plane, &ends, &shared, &mut points, &mut mesh)?;
        }
        let mut more = false;
        for p in points.at.iter().skip(nodes) {
            if joints.iter().any(|j| near_line(*p, j))
                && !shared.iter().any(|q| norm(sub(*p, *q)) < NEAR)
            {
                shared.push(*p);
                more = true;
            }
        }
        if !more {
            break;
        }
    }

    // The points on each bar.
    for (m, e) in model.members.iter().zip(&ends) {
        let (a, b) = (points.at[e[0]], points.at[e[1]]);
        let l = norm(sub(b, a));
        if l < NEAR {
            return refuse("member-short", &m.id);
        }
        let x = unit(sub(b, a));
        let mut on: Vec<(f64, usize)> = points
            .at
            .iter()
            .enumerate()
            .filter_map(|(i, p)| {
                let d = sub(*p, a);
                let t = dot(d, x);
                (t > NEAR && t < l - NEAR && norm(sub(d, mul(x, t))) < NEAR).then_some((t, i))
            })
            .collect();
        on.push((0.0, e[0]));
        on.push((l, e[1]));
        on.sort_by(|p, q| p.0.total_cmp(&q.0));
        mesh.along.push(on);
    }

    // Bars that cross where neither has a point are not joined.
    for i in 0..ends.len() {
        for j in i + 1..ends.len() {
            if let Some(p) = meet(
                [points.at[ends[i][0]], points.at[ends[i][1]]],
                [points.at[ends[j][0]], points.at[ends[j][1]]],
            ) && !(mesh.along[i]
                .iter()
                .any(|(_, n)| norm(sub(points.at[*n], p)) < 2.0 * NEAR)
                && mesh.along[j]
                    .iter()
                    .any(|(_, n)| norm(sub(points.at[*n], p)) < 2.0 * NEAR))
            {
                let about = format!("{} {}", model.members[i].id, model.members[j].id);
                mesh.warnings.push(Refusal {
                    code: "bars-cross",
                    about,
                });
            }
        }
    }

    // A resting edge has points of its own, that move with those under it
    // and turn by themselves.
    let mut rests: BTreeSet<(usize, usize)> = BTreeSet::new();
    for (k, s) in model.slabs.iter().enumerate() {
        let sides: Vec<(V3, V3)> = s
            .hinged
            .iter()
            .map(|e| (s.outline[*e], s.outline[(e + 1) % s.outline.len()]))
            .collect();
        let lies = |n: usize| {
            sides.iter().any(|(a, b)| {
                let (to, d) = (sub(points.at[n], *a), sub(*b, *a));
                let t = dot(to, d) / dot(d, d);
                (-1e-9..=1.0 + 1e-9).contains(&t) && norm(sub(to, mul(d, t))) < NEAR
            })
        };
        let of = mesh.triangles.iter().filter(|t| t.slab == k);
        rests.extend(
            of.flat_map(|t| t.nodes)
                .filter(|n| lies(*n))
                .map(|n| (k, n)),
        );
    }
    // Where nothing under it holds a turn there is nothing to rest free of:
    // the first of the slabs there keeps the point.
    let mut holds = vec![false; points.at.len()];
    for n in mesh.along.iter().flatten().map(|p| p.1) {
        holds[n] = true;
    }
    for s in &model.supports {
        holds[index[s.node.as_str()]] |= (3..6).any(|d| s.fix[d] || s.spring[d] > 0.0);
    }
    for t in &mesh.triangles {
        for n in t.nodes {
            holds[n] |= !rests.contains(&(t.slab, n));
        }
    }
    let mut own: HashMap<(usize, usize), usize> = HashMap::new();
    for &(k, n) in &rests {
        if std::mem::replace(&mut holds[n], true) {
            points.at.push(points.at[n]);
            mesh.resting.push((n, points.at.len() - 1));
            own.insert((k, n), points.at.len() - 1);
        }
    }
    for t in &mut mesh.triangles {
        t.nodes = t.nodes.map(|n| own.get(&(t.slab, n)).copied().unwrap_or(n));
    }
    mesh.at = points.at;
    Ok(mesh)
}

fn near_line(p: V3, [a, b]: &[V3; 2]) -> bool {
    let (to, d) = (sub(p, *a), sub(*b, *a));
    let t = (dot(to, d) / dot(d, d)).clamp(0.0, 1.0);
    norm(sub(to, mul(d, t))) < NEAR
}

/// The edges of the slabs of other planes that lie in this one.
fn met(model: &Model, plane: &Plane) -> Vec<[V3; 2]> {
    let mut out = Vec::new();
    for (k, s) in model.slabs.iter().enumerate() {
        if plane.slabs.contains(&k) {
            continue;
        }
        for r in std::iter::once(&s.outline).chain(&s.holes) {
            for (i, a) in r.iter().enumerate() {
                let b = r[(i + 1) % r.len()];
                if plane.off(*a) < NEAR && plane.off(b) < NEAR && norm(sub(*a, b)) > NEAR {
                    out.push([*a, b]);
                }
            }
        }
    }
    out
}

fn triangles(
    model: &Model,
    plane: &Plane,
    ends: &[[usize; 2]],
    shared: &[V3],
    points: &mut Points,
    mesh: &mut Mesh,
) -> Result<(), Refusal> {
    let size = model.mesh;
    let rings: Vec<(usize, Vec<Vec<[f64; 2]>>)> = plane
        .slabs
        .iter()
        .map(|&k| {
            let s = &model.slabs[k];
            let flat = |r: &Vec<V3>| r.iter().map(|p| plane.flat(*p)).collect::<Vec<_>>();
            (
                k,
                std::iter::once(&s.outline)
                    .chain(&s.holes)
                    .map(flat)
                    .collect(),
            )
        })
        .collect();
    for (k, r) in &rings {
        sound(r, &model.slabs[*k].id)?;
    }
    let holds = |rings: &[Vec<[f64; 2]>], p: [f64; 2]| {
        inside(p, &rings[0]) && !rings[1..].iter().any(|h| inside(p, h))
    };
    let edge = |rings: &[Vec<[f64; 2]>], p: [f64; 2]| {
        rings
            .iter()
            .any(|r| (0..r.len()).any(|k| on(p, r[k], r[(k + 1) % r.len()], NEAR).is_some()))
    };
    let covers = |p: [f64; 2]| rings.iter().any(|(_, r)| holds(r, p) || edge(r, p));

    // Every line the cut has to follow.
    let mut lines: Vec<[[f64; 2]; 2]> = Vec::new();
    for (_, r) in &rings {
        for ring in r {
            for k in 0..ring.len() {
                lines.push([ring[k], ring[(k + 1) % ring.len()]]);
            }
        }
    }
    for [a, b] in met(model, plane) {
        lines.push([plane.flat(a), plane.flat(b)]);
    }
    // Where a bar goes through the slab without a node, one of the points.
    let mut through: Vec<[f64; 2]> = shared
        .iter()
        .filter(|p| plane.off(**p) < NEAR)
        .map(|p| plane.flat(*p))
        .collect();
    for (e, m) in ends.iter().zip(&model.members) {
        let (a, b) = (points.at[e[0]], points.at[e[1]]);
        let off = |p: V3| dot(sub(p, plane.origin), plane.axes[2]);
        let (da, db) = (off(a), off(b));
        if da.abs() < NEAR && db.abs() < NEAR {
            lines.push([plane.flat(a), plane.flat(b)]);
        } else if da * db < 0.0 && da.abs() >= NEAR && db.abs() >= NEAR {
            through.push(plane.flat(add(a, mul(sub(b, a), da / (da - db)))));
        }
        // An end, or all of it, a little off the slab: not joined to it.
        let close = |d: f64| (NEAR..TOLD).contains(&d.abs());
        let near = [(a, da), (b, db)]
            .into_iter()
            .any(|(p, d)| close(d) && covers(plane.flat(p)));
        let beside = close(da) && close(db) && covers(plane.flat(mul(add(a, b), 0.5)));
        if (near || beside) && da * db >= 0.0 {
            mesh.warnings.push(Refusal {
                code: "bar-near-slab",
                about: m.id.clone(),
            });
        }
    }
    lines.retain(|[a, b]| (a[0] - b[0]).hypot(a[1] - b[1]) > NEAR);

    // One list of points, those that are near being one.
    let mut dots: Vec<[f64; 2]> = Vec::new();
    let put = |dots: &mut Vec<[f64; 2]>, p: [f64; 2]| -> usize {
        match dots
            .iter()
            .position(|q| (q[0] - p[0]).hypot(q[1] - p[1]) < NEAR)
        {
            Some(i) => i,
            None => {
                dots.push(p);
                dots.len() - 1
            }
        }
    };
    for n in 0..model.nodes.len() {
        if plane.off(points.at[n]) < NEAR {
            let p = plane.flat(points.at[n]);
            if covers(p) {
                put(&mut dots, p);
            }
        }
    }
    for p in through {
        if covers(p) {
            put(&mut dots, p);
        }
    }
    for l in &lines {
        put(&mut dots, l[0]);
        put(&mut dots, l[1]);
    }
    for (k, a) in lines.iter().enumerate() {
        for b in &lines[k + 1..] {
            let (r, s) = (
                [a[1][0] - a[0][0], a[1][1] - a[0][1]],
                [b[1][0] - b[0][0], b[1][1] - b[0][1]],
            );
            let d = r[0] * s[1] - r[1] * s[0];
            if d.abs() < 1e-9 * r[0].hypot(r[1]) * s[0].hypot(s[1]) {
                continue;
            }
            let q = [b[0][0] - a[0][0], b[0][1] - a[0][1]];
            let (t, u) = (
                (q[0] * s[1] - q[1] * s[0]) / d,
                (q[0] * r[1] - q[1] * r[0]) / d,
            );
            if (0.0..=1.0).contains(&t) && (0.0..=1.0).contains(&u) {
                put(&mut dots, [a[0][0] + r[0] * t, a[0][1] + r[1] * t]);
            }
        }
    }
    let mut pieces: Vec<[usize; 2]> = Vec::new();
    for l in &lines {
        let mut cut: Vec<(f64, usize)> = dots
            .iter()
            .enumerate()
            .filter_map(|(i, p)| on(*p, l[0], l[1], NEAR).map(|t| (t, i)))
            .collect();
        cut.sort_by(|a, b| a.0.total_cmp(&b.0));
        for w in cut.windows(2) {
            let (a, b) = (w[0].1.min(w[1].1), w[0].1.max(w[1].1));
            let m = [
                0.5 * (dots[a][0] + dots[b][0]),
                0.5 * (dots[a][1] + dots[b][1]),
            ];
            if a != b && !pieces.contains(&[a, b]) && covers(m) {
                pieces.push([a, b]);
            }
        }
    }

    let mut cdt = ConstrainedDelaunayTriangulation::<Point2<f64>>::new();
    let bad = |_| Refusal {
        code: "slab-mesh",
        about: model.slabs[plane.slabs[0]].id.clone(),
    };
    for [a, b] in &pieces {
        let (p, q) = (dots[*a], dots[*b]);
        let n = ((p[0] - q[0]).hypot(p[1] - q[1]) / size - 1e-6)
            .ceil()
            .max(1.0) as usize;
        let mut last = cdt.insert(Point2::new(p[0], p[1])).map_err(bad)?;
        for k in 1..=n {
            let t = k as f64 / n as f64;
            let at = if k == n {
                q
            } else {
                [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]
            };
            let next = cdt.insert(Point2::new(at[0], at[1])).map_err(bad)?;
            if last != next && cdt.can_add_constraint(last, next) {
                cdt.add_constraint(last, next);
            }
            last = next;
        }
    }
    for p in &dots {
        if covers(*p) {
            cdt.insert(Point2::new(p[0], p[1])).map_err(bad)?;
        }
    }
    // Points of a square net inside, clear of every line.
    for (_, r) in &rings {
        let lo = [0, 1].map(|c| r[0].iter().map(|p| p[c]).fold(f64::MAX, f64::min));
        let hi = [0, 1].map(|c| r[0].iter().map(|p| p[c]).fold(f64::MIN, f64::max));
        let n = [0, 1].map(|c| ((hi[c] - lo[c]) / size - 1e-6).ceil().max(1.0));
        for i in 1..n[0] as usize {
            for j in 1..n[1] as usize {
                let p = [
                    lo[0] + (hi[0] - lo[0]) * i as f64 / n[0],
                    lo[1] + (hi[1] - lo[1]) * j as f64 / n[1],
                ];
                let clear = pieces
                    .iter()
                    .all(|[a, b]| on(p, dots[*a], dots[*b], 0.45 * size).is_none());
                if clear && holds(r, p) {
                    cdt.insert(Point2::new(p[0], p[1])).map_err(bad)?;
                }
            }
        }
    }

    let mut known: HashMap<usize, usize> = HashMap::new();
    for face in cdt.inner_faces() {
        let v = face.vertices();
        let p = v.map(|v| [v.position().x, v.position().y]);
        // Between a line and the points it was cut at, off it by a rounding:
        // no triangle.
        let longest = (0..3)
            .map(|k| (p[k][0] - p[(k + 1) % 3][0]).hypot(p[k][1] - p[(k + 1) % 3][1]))
            .fold(0.0, f64::max);
        let area = crate::element::Tri { p }.area().abs();
        if 2.0 * area < 1e-7 * longest {
            continue;
        }
        let mid = [
            (p[0][0] + p[1][0] + p[2][0]) / 3.0,
            (p[0][1] + p[1][1] + p[2][1]) / 3.0,
        ];
        let mut found = rings.iter().filter(|(_, r)| holds(r, mid));
        let Some((slab, _)) = found.next() else {
            continue;
        };
        if let Some((other, _)) = found.next() {
            return refuse(
                "slab-over",
                format!("{} {}", model.slabs[*slab].id, model.slabs[*other].id),
            );
        }
        let nodes = [0, 1, 2].map(|k| {
            *known
                .entry(v[k].fix().index())
                .or_insert_with(|| points.place(plane.lift(p[k])))
        });
        mesh.triangles.push(Piece { slab: *slab, nodes });
    }
    Ok(())
}
