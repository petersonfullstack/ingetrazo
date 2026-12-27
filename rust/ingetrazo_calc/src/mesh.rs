// SPDX-License-Identifier: GPL-3.0-or-later
//! The slabs cut in triangles, with the bars that run in their plane cut at
//! the same points: slabs and beams meet at every one of them.

use crate::element::Axes;
use crate::model::{Model, Refusal, V3, add, cross, dot, mul, norm, refuse, sub, unit};
use spade::{
    AngleLimit, ConstrainedDelaunayTriangulation, Point2, RefinementParameters, Triangulation,
};
use std::collections::HashMap;

/// Points nearer than this are one, m.
pub const NEAR: f64 = 1e-3;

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
                    for &i in self.cells.get(&[c[0] + x, c[1] + y, c[2] + z]).into_iter().flatten() {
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
        self.cells.entry(Self::cell(p)).or_default().push(self.at.len() - 1);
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
        if (a[1] > p[1]) != (b[1] > p[1]) && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0] {
            odd = !odd;
        }
    }
    odd
}

/// The normal of a closed outline (Newell), upwards.
fn normal(ring: &[V3]) -> Option<V3> {
    let mut n = [0.0; 3];
    for (k, a) in ring.iter().enumerate() {
        n = add(n, cross(sub(*a, ring[0]), sub(ring[(k + 1) % ring.len()], ring[0])));
    }
    let up = if n[2].abs() > 1e-9 { n[2] } else { n[0] + n[1] };
    (norm(n) > 1e-6).then(|| mul(unit(n), if up < 0.0 { -1.0 } else { 1.0 }))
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
        add(self.origin, add(mul(self.axes[0], p[0]), mul(self.axes[1], p[1])))
    }
    fn off(&self, p: V3) -> f64 {
        dot(sub(p, self.origin), self.axes[2]).abs()
    }
}

pub fn build(model: &Model) -> Result<Mesh, Refusal> {
    let mut points = Points { at: Vec::new(), cells: HashMap::new() };
    for n in &model.nodes {
        if let Some(twin) = points.find(n.at) {
            return refuse("node-twin", format!("{} {}", model.nodes[twin].id, n.id));
        }
        points.put(n.at);
    }
    let index: HashMap<&str, usize> = model.nodes.iter().enumerate().map(|(i, n)| (n.id.as_str(), i)).collect();
    let ends: Vec<[usize; 2]> = model.members.iter().map(|m| [index[m.i.as_str()], index[m.j.as_str()]]).collect();

    let mut planes: Vec<Plane> = Vec::new();
    let mut axes = Vec::new();
    for (k, s) in model.slabs.iter().enumerate() {
        let Some(n) = normal(&s.outline) else { return refuse("slab-outline", &s.id) };
        let near = s.axis.unwrap_or([1.0, 0.0, 0.0]);
        let flat = sub(near, mul(n, dot(near, n)));
        let x = if norm(flat) > 1e-3 { unit(flat) } else { unit(cross([0.0, 1.0, 0.0], n)) };
        axes.push([x, cross(n, x), n]);
        let own = Plane { origin: s.outline[0], axes: axes[k], slabs: vec![k] };
        if s.outline.iter().chain(s.holes.iter().flatten()).any(|p| own.off(*p) > NEAR) {
            return refuse("slab-bent", &s.id);
        }
        match planes.iter_mut().find(|p| s.outline.iter().all(|q| p.off(*q) < NEAR)) {
            Some(p) => p.slabs.push(k),
            None => planes.push(own),
        }
    }

    let mut mesh = Mesh { axes, ..Mesh::default() };
    for plane in &planes {
        triangles(model, plane, &ends, &mut points, &mut mesh)?;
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

    // A resting edge has points of its own, that move with those under it
    // and turn by themselves.
    let mut own: HashMap<(usize, usize), usize> = HashMap::new();
    for (k, s) in model.slabs.iter().enumerate().filter(|(_, s)| !s.hinged.is_empty()) {
        let sides: Vec<(V3, V3)> = s
            .hinged
            .iter()
            .filter(|e| **e < s.outline.len())
            .map(|e| (s.outline[*e], s.outline[(e + 1) % s.outline.len()]))
            .collect();
        for piece in mesh.triangles.iter_mut().filter(|t| t.slab == k) {
            for n in &mut piece.nodes {
                let p = points.at[*n];
                let lies = |(a, b): &(V3, V3)| {
                    let d = sub(*b, *a);
                    let t = dot(sub(p, *a), d) / dot(d, d);
                    (-1e-9..=1.0 + 1e-9).contains(&t) && norm(sub(sub(p, *a), mul(d, t))) < NEAR
                };
                if sides.iter().any(lies) {
                    *n = *own.entry((k, *n)).or_insert_with(|| {
                        points.at.push(p);
                        mesh.resting.push((*n, points.at.len() - 1));
                        points.at.len() - 1
                    });
                }
            }
        }
    }
    mesh.at = points.at;
    Ok(mesh)
}

fn triangles(
    model: &Model,
    plane: &Plane,
    ends: &[[usize; 2]],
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
            (k, std::iter::once(&s.outline).chain(&s.holes).map(flat).collect())
        })
        .collect();
    let holds = |rings: &[Vec<[f64; 2]>], p: [f64; 2]| {
        inside(p, &rings[0]) && !rings[1..].iter().any(|h| inside(p, h))
    };
    let edge = |rings: &[Vec<[f64; 2]>], p: [f64; 2]| {
        rings.iter().any(|r| (0..r.len()).any(|k| on(p, r[k], r[(k + 1) % r.len()], NEAR).is_some()))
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
    for e in ends {
        let (a, b) = (points.at[e[0]], points.at[e[1]]);
        if plane.off(a) < NEAR && plane.off(b) < NEAR {
            lines.push([plane.flat(a), plane.flat(b)]);
        }
    }
    lines.retain(|[a, b]| (a[0] - b[0]).hypot(a[1] - b[1]) > NEAR);

    // One list of points, those that are near being one.
    let mut dots: Vec<[f64; 2]> = Vec::new();
    let put = |dots: &mut Vec<[f64; 2]>, p: [f64; 2]| -> usize {
        match dots.iter().position(|q| (q[0] - p[0]).hypot(q[1] - p[1]) < NEAR) {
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
    for l in &lines {
        put(&mut dots, l[0]);
        put(&mut dots, l[1]);
    }
    for (k, a) in lines.iter().enumerate() {
        for b in &lines[k + 1..] {
            let (r, s) = ([a[1][0] - a[0][0], a[1][1] - a[0][1]], [b[1][0] - b[0][0], b[1][1] - b[0][1]]);
            let d = r[0] * s[1] - r[1] * s[0];
            if d.abs() < 1e-9 * r[0].hypot(r[1]) * s[0].hypot(s[1]) {
                continue;
            }
            let q = [b[0][0] - a[0][0], b[0][1] - a[0][1]];
            let (t, u) = ((q[0] * s[1] - q[1] * s[0]) / d, (q[0] * r[1] - q[1] * r[0]) / d);
            if (0.0..=1.0).contains(&t) && (0.0..=1.0).contains(&u) {
                put(&mut dots, [a[0][0] + r[0] * t, a[0][1] + r[1] * t]);
            }
        }
    }
    let mut pieces: Vec<[usize; 2]> = Vec::new();
    for l in &lines {
        let mut cut: Vec<(f64, usize)> =
            dots.iter().enumerate().filter_map(|(i, p)| on(*p, l[0], l[1], NEAR).map(|t| (t, i))).collect();
        cut.sort_by(|a, b| a.0.total_cmp(&b.0));
        for w in cut.windows(2) {
            let (a, b) = (w[0].1.min(w[1].1), w[0].1.max(w[1].1));
            let m = [0.5 * (dots[a][0] + dots[b][0]), 0.5 * (dots[a][1] + dots[b][1])];
            if a != b && !pieces.contains(&[a, b]) && covers(m) {
                pieces.push([a, b]);
            }
        }
    }

    let mut cdt = ConstrainedDelaunayTriangulation::<Point2<f64>>::new();
    let bad = |_| Refusal { code: "slab-mesh", about: model.slabs[plane.slabs[0]].id.clone() };
    for [a, b] in &pieces {
        let (p, q) = (dots[*a], dots[*b]);
        let n = ((p[0] - q[0]).hypot(p[1] - q[1]) / size - 1e-6).ceil().max(1.0) as usize;
        let mut last = cdt.insert(Point2::new(p[0], p[1])).map_err(bad)?;
        for k in 1..=n {
            let t = k as f64 / n as f64;
            let at = if k == n { q } else { [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t] };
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
                let p = [lo[0] + (hi[0] - lo[0]) * i as f64 / n[0], lo[1] + (hi[1] - lo[1]) * j as f64 / n[1]];
                let clear = pieces.iter().all(|[a, b]| on(p, dots[*a], dots[*b], 0.45 * size).is_none());
                if clear && holds(r, p) {
                    cdt.insert(Point2::new(p[0], p[1])).map_err(bad)?;
                }
            }
        }
    }
    let limits = RefinementParameters::<f64>::new()
        .with_angle_limit(AngleLimit::from_deg(22.0))
        .with_max_allowed_area(0.75 * size * size)
        .with_max_additional_vertices(200_000);
    if !cdt.refine(limits).refinement_complete {
        return refuse("slab-mesh", &model.slabs[plane.slabs[0]].id);
    }

    let mut known: HashMap<usize, usize> = HashMap::new();
    for face in cdt.inner_faces() {
        let v = face.vertices();
        let p = v.map(|v| [v.position().x, v.position().y]);
        let mid = [(p[0][0] + p[1][0] + p[2][0]) / 3.0, (p[0][1] + p[1][1] + p[2][1]) / 3.0];
        let mut found = rings.iter().filter(|(_, r)| holds(r, mid));
        let Some((slab, _)) = found.next() else { continue };
        if let Some((other, _)) = found.next() {
            return refuse("slab-over", format!("{} {}", model.slabs[*slab].id, model.slabs[*other].id));
        }
        let nodes = [0, 1, 2].map(|k| {
            *known.entry(v[k].fix().index()).or_insert_with(|| points.place(plane.lift(p[k])))
        });
        mesh.triangles.push(Piece { slab: *slab, nodes });
    }
    Ok(())
}
