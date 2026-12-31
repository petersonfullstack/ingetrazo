// SPDX-License-Identifier: GPL-3.0-or-later
//! The structure as it is asked for. Units: kN, m, kN/m²; global Z is up.

use serde::Deserialize;
use std::collections::BTreeMap;

pub type V3 = [f64; 3];

/// What cannot be analysed: a word for the program and the piece it is about.
#[derive(Debug, Clone, PartialEq)]
pub struct Refusal {
    pub code: &'static str,
    pub about: String,
}

pub fn refuse<T>(code: &'static str, about: impl ToString) -> Result<T, Refusal> {
    Err(Refusal {
        code,
        about: about.to_string(),
    })
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Node {
    pub id: String,
    pub at: V3,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Support {
    pub node: String,
    #[serde(default)]
    pub fix: [bool; 6],
    /// Springs of the ground, kN/m and kN·m/rad.
    #[serde(default)]
    pub spring: [f64; 6],
}

/// A straight bar. Local x runs from `i` to `j`; local z is `up` made square
/// to it (the direction of the section's height), y completes the hand.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Member {
    pub id: String,
    /// `beam`, `column`, `rib`…: what the factors of an analysis go by.
    #[serde(default)]
    pub kind: String,
    pub i: String,
    pub j: String,
    #[serde(default)]
    pub up: Option<V3>,
    pub e: f64,
    pub g: f64,
    pub a: f64,
    /// Shear areas along y and z; 0: no deformation by shear.
    #[serde(default)]
    pub ay: f64,
    #[serde(default)]
    pub az: f64,
    /// About local y (the strong axis of an upright section) and z.
    pub iy: f64,
    pub iz: f64,
    pub it: f64,
    /// Weight, kN/m³.
    #[serde(default)]
    pub weight: f64,
    /// Lengths at each end that do not bend (inside a column).
    #[serde(default)]
    pub rigid: [f64; 2],
    /// From each node to the axis, global.
    #[serde(default)]
    pub offset: [V3; 2],
    /// Local ux uy uz rx ry rz at each end: null holds, 0 lets go, a number
    /// is a spring.
    #[serde(default)]
    pub release: [[Option<f64>; 6]; 2],
    /// When it is built, for the sets that are [`Set::staged`].
    #[serde(default)]
    pub stage: u32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Slab {
    pub id: String,
    pub outline: Vec<V3>,
    #[serde(default)]
    pub holes: Vec<Vec<V3>>,
    pub t: f64,
    pub e: f64,
    pub nu: f64,
    #[serde(default)]
    pub weight: f64,
    /// What the ground under it gives, kN/m³: down and up alike.
    #[serde(default)]
    pub bed: f64,
    /// A wall: all of it as stiff as the bars of the kind `wall` are.
    #[serde(default)]
    pub wall: bool,
    /// Edges (by the point they start at) that rest without being held.
    #[serde(default)]
    pub hinged: Vec<usize>,
    /// The direction of its x axis; else the global X.
    #[serde(default)]
    pub axis: Option<V3>,
    /// When it is built, for the sets that are [`Set::staged`].
    #[serde(default)]
    pub stage: u32,
}

/// A floor that moves in its plane as one piece.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Floor {
    pub id: String,
    pub z: f64,
    /// The nodes it holds; else every node at its height.
    #[serde(default)]
    pub nodes: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(tag = "type", rename_all = "lowercase", deny_unknown_fields)]
pub enum Load {
    Node {
        node: String,
        f: [f64; 6],
    },
    /// From `from` to `to` along the bar (m from node i; whole when absent),
    /// `q` at each of the two, kN/m of bar, in a global direction.
    Line {
        member: String,
        dir: V3,
        q: [f64; 2],
        #[serde(default)]
        from: Option<f64>,
        #[serde(default)]
        to: Option<f64>,
    },
    Point {
        member: String,
        at: f64,
        f: [f64; 6],
    },
    /// kN/m² of slab, global.
    Area {
        slab: String,
        q: V3,
    },
    /// What pushes a wall more the deeper it is (earth, water): `q` at the
    /// height `top`, `more` on each metre under it and nothing over it, kN/m²
    /// of slab.
    Push {
        slab: String,
        dir: V3,
        top: f64,
        #[serde(default)]
        q: f64,
        #[serde(default)]
        more: f64,
    },
    /// A line over the slabs named, whatever the cut (a wall, a railing):
    /// from a point in plan to another, the force and the couple on a metre of
    /// it at each of the two, global.
    Strip {
        slabs: Vec<String>,
        from: [f64; 2],
        to: [f64; 2],
        f: [[f64; 6]; 2],
    },
    /// A part of the slabs named, by its outline in plan: kN/m² of plan.
    Patch {
        slabs: Vec<String>,
        outline: Vec<[f64; 2]>,
        q: V3,
    },
    /// A force and a couple on a point in plan of the slabs named.
    Spot {
        slabs: Vec<String>,
        at: [f64; 2],
        f: [f64; 6],
    },
    /// The own weight, times `factor`, downwards.
    Weight {
        factor: f64,
    },
    /// Fx, Fy and Mz on a floor at a point.
    Floor {
        floor: String,
        f: V3,
        at: [f64; 2],
    },
    /// Free strain and curvatures (temperature, shrinkage) of a bar.
    Strain {
        member: String,
        #[serde(default)]
        axial: f64,
        #[serde(default)]
        ky: f64,
        #[serde(default)]
        kz: f64,
    },
    /// Free strain of a slab in its plane, every way (temperature,
    /// shrinkage).
    Swell {
        slab: String,
        strain: f64,
    },
    /// A support moved.
    Settle {
        node: String,
        u: [f64; 6],
    },
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Case {
    pub id: String,
    #[serde(default)]
    pub loads: Vec<Load>,
}

/// Loads added up with their factors, solved as one.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Set {
    pub id: String,
    pub factors: BTreeMap<String, f64>,
    /// What is on the pieces of each stage comes with them, on what stands
    /// by then: a floor is laid level on columns already shortened. The
    /// movements of a point are those since it was built.
    #[serde(default)]
    pub staged: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum Second {
    #[default]
    No,
    /// The drift of the ends of each bar alone (P-Δ).
    Global,
    /// The bending of the bar as well (P-Δ and P-δ).
    Full,
}

/// One stiffness, and what is solved with it.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Analysis {
    pub id: String,
    /// Bending stiffness by kind of bar; `slab` for the slabs, `wall` for
    /// all the stiffness of those that are walls. Else 1.
    #[serde(default)]
    pub bending: BTreeMap<String, f64>,
    /// Torsion stiffness by kind of bar. Else 1.
    #[serde(default)]
    pub torsion: BTreeMap<String, f64>,
    #[serde(default)]
    pub second: Second,
    #[serde(default)]
    pub sets: Vec<Set>,
    /// The set whose downward loads are the masses of the periods.
    #[serde(default)]
    pub periods: Option<Set>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Model {
    pub nodes: Vec<Node>,
    #[serde(default)]
    pub supports: Vec<Support>,
    #[serde(default)]
    pub members: Vec<Member>,
    #[serde(default)]
    pub slabs: Vec<Slab>,
    #[serde(default)]
    pub floors: Vec<Floor>,
    /// Side of the pieces a slab is cut in, m.
    #[serde(default = "default_mesh")]
    pub mesh: f64,
    #[serde(default)]
    pub cases: Vec<Case>,
    pub analyses: Vec<Analysis>,
}

fn default_mesh() -> f64 {
    0.5
}

pub fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
pub fn add(a: V3, b: V3) -> V3 {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
pub fn mul(a: V3, k: f64) -> V3 {
    [a[0] * k, a[1] * k, a[2] * k]
}
pub fn dot(a: V3, b: V3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
pub fn cross(a: V3, b: V3) -> V3 {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
pub fn norm(a: V3) -> f64 {
    dot(a, a).sqrt()
}
pub fn unit(a: V3) -> V3 {
    mul(a, 1.0 / norm(a))
}

impl Model {
    /// Every name is known, none is given twice and every number can be used.
    pub fn check(&self) -> Result<(), Refusal> {
        self.numbers()?;
        let mut nodes = BTreeMap::new();
        for n in &self.nodes {
            if !n.at.iter().all(|v| v.is_finite()) {
                return refuse("node-place", &n.id);
            }
            if nodes.insert(n.id.as_str(), n.at).is_some() {
                return refuse("node-twice", &n.id);
            }
        }
        let known = |id: &String| -> Result<(), Refusal> {
            if nodes.contains_key(id.as_str()) {
                Ok(())
            } else {
                refuse("node-unknown", id)
            }
        };
        let once = |code: &'static str, ids: Vec<&String>| -> Result<(), Refusal> {
            let mut seen = std::collections::BTreeSet::new();
            ids.into_iter()
                .find(|id| !seen.insert(*id))
                .map_or(Ok(()), |id| refuse(code, id))
        };
        once(
            "support-twice",
            self.supports.iter().map(|s| &s.node).collect(),
        )?;
        once("floor-twice", self.floors.iter().map(|f| &f.id).collect())?;
        once(
            "analysis-twice",
            self.analyses.iter().map(|a| &a.id).collect(),
        )?;
        for a in &self.analyses {
            once("set-twice", a.sets.iter().map(|s| &s.id).collect())?;
        }
        for s in &self.supports {
            known(&s.node)?;
            if s.spring.iter().any(|k| !k.is_finite() || *k < 0.0) {
                return refuse("support-spring", &s.node);
            }
        }
        let mut members = BTreeMap::new();
        for m in &self.members {
            known(&m.i)?;
            known(&m.j)?;
            let l = norm(sub(
                add(nodes[m.j.as_str()], m.offset[1]),
                add(nodes[m.i.as_str()], m.offset[0]),
            ));
            if !(l > 1e-3)
                || m.rigid.iter().any(|r| !(*r >= 0.0))
                || l - m.rigid[0] - m.rigid[1] < 1e-3
            {
                return refuse("member-short", &m.id);
            }
            if [m.e, m.g, m.a, m.iy, m.iz, m.it]
                .iter()
                .any(|v| !(v.is_finite() && *v > 0.0))
                || [m.ay, m.az, m.weight]
                    .iter()
                    .any(|v| !(v.is_finite() && *v >= 0.0))
            {
                return refuse("member-section", &m.id);
            }
            if m.up.is_some_and(|u| {
                let x = unit(sub(
                    add(nodes[m.j.as_str()], m.offset[1]),
                    add(nodes[m.i.as_str()], m.offset[0]),
                ));
                norm(cross(u, x)) <= 1e-3 * norm(u)
            }) {
                return refuse("member-up", &m.id);
            }
            if m.release.iter().flatten().flatten().any(|k| !(*k >= 0.0)) {
                return refuse("member-release", &m.id);
            }
            if members.insert(m.id.as_str(), l).is_some() {
                return refuse("member-twice", &m.id);
            }
        }
        let mut slabs = BTreeMap::new();
        for s in &self.slabs {
            if s.outline.len() < 3 || s.holes.iter().any(|h| h.len() < 3) {
                return refuse("slab-outline", &s.id);
            }
            if s.hinged.iter().any(|e| *e >= s.outline.len()) {
                return refuse("slab-edge", &s.id);
            }
            if !(s.t > 0.0
                && s.e > 0.0
                && s.nu > -1.0
                && s.nu < 0.5
                && s.weight >= 0.0
                && s.bed >= 0.0)
            {
                return refuse("slab-section", &s.id);
            }
            if slabs.insert(s.id.as_str(), ()).is_some() {
                return refuse("slab-twice", &s.id);
            }
        }
        let floors: BTreeMap<_, _> = self.floors.iter().map(|f| (f.id.as_str(), ())).collect();
        for f in &self.floors {
            f.nodes.iter().try_for_each(known)?;
        }
        if !(self.mesh > 0.01) {
            return refuse("mesh-size", self.mesh);
        }
        let mut cases = BTreeMap::new();
        for c in &self.cases {
            for l in &c.loads {
                match l {
                    Load::Node { node, .. } | Load::Settle { node, .. } => known(node)?,
                    Load::Line { member, .. } | Load::Strain { member, .. } => {
                        if !members.contains_key(member.as_str()) {
                            return refuse("load-member", member);
                        }
                        if let Load::Line { from, to, dir, .. } = l {
                            let whole = members[member.as_str()];
                            let (a, b) = (from.unwrap_or(0.0), to.unwrap_or(whole));
                            if !(a >= 0.0 && b > a && b <= whole + 1e-6) {
                                return refuse("load-place", member);
                            }
                            if (norm(*dir) - 1.0).abs() > 1e-6 {
                                return refuse("load-direction", member);
                            }
                        }
                    }
                    Load::Point { member, at, .. } => match members.get(member.as_str()) {
                        Some(l) if *at >= -1e-9 && *at <= l + 1e-6 => {}
                        Some(_) => return refuse("load-place", member),
                        None => return refuse("load-member", member),
                    },
                    Load::Area { slab, .. }
                    | Load::Push { slab, .. }
                    | Load::Swell { slab, .. } => {
                        if !slabs.contains_key(slab.as_str()) {
                            return refuse("load-slab", slab);
                        }
                    }
                    Load::Strip { slabs: of, .. }
                    | Load::Patch { slabs: of, .. }
                    | Load::Spot { slabs: of, .. } => {
                        if let Some(s) = of.iter().find(|s| !slabs.contains_key(s.as_str())) {
                            return refuse("load-slab", s);
                        }
                    }
                    Load::Floor { floor, .. } => {
                        if !floors.contains_key(floor.as_str()) {
                            return refuse("load-floor", floor);
                        }
                    }
                    Load::Weight { .. } => {}
                }
            }
            if cases.insert(c.id.as_str(), ()).is_some() {
                return refuse("case-twice", &c.id);
            }
        }
        for s in self
            .analyses
            .iter()
            .flat_map(|a| a.sets.iter().chain(&a.periods))
        {
            if let Some(c) = s.factors.keys().find(|c| !cases.contains_key(c.as_str())) {
                return refuse("set-case", format!("{}: {c}", s.id));
            }
        }
        for a in &self.analyses {
            if a.bending
                .values()
                .chain(a.torsion.values())
                .any(|f| !(f.is_finite() && *f > 0.0))
            {
                return refuse("analysis-factor", &a.id);
            }
            for s in a.sets.iter().filter(|s| s.staged) {
                if a.second != Second::No {
                    return refuse("staged-second", &s.id);
                }
                // These are of no piece, so of no stage.
                let of = |c: &&Case| s.factors.get(&c.id).is_some_and(|f| *f != 0.0);
                if self
                    .cases
                    .iter()
                    .filter(of)
                    .flat_map(|c| &c.loads)
                    .any(|l| {
                        matches!(
                            l,
                            Load::Floor { .. }
                                | Load::Strain { .. }
                                | Load::Swell { .. }
                                | Load::Settle { .. }
                        )
                    })
                {
                    return refuse("staged-load", &s.id);
                }
            }
        }
        Ok(())
    }

    /// No number is so large that sums of them lose their meaning.
    fn numbers(&self) -> Result<(), Refusal> {
        const MOST: f64 = 1e15;
        let fine = |v: &[f64]| v.iter().all(|x| x.abs() <= MOST);
        let say = |ok: bool, about: &String| if ok { Ok(()) } else { refuse("number", about) };
        for n in &self.nodes {
            say(n.at.iter().all(|v| v.abs() <= 1e6), &n.id)?;
        }
        for s in &self.supports {
            say(fine(&s.spring), &s.node)?;
        }
        for m in &self.members {
            let more: Vec<f64> = m.release.iter().flatten().flatten().copied().collect();
            let rest = [
                m.e, m.g, m.a, m.ay, m.az, m.iy, m.iz, m.it, m.weight, m.rigid[0], m.rigid[1],
            ];
            let up = m.up.unwrap_or_default();
            say(
                fine(&more) && fine(&rest) && fine(&up) && fine(&m.offset[0]) && fine(&m.offset[1]),
                &m.id,
            )?;
        }
        for s in &self.slabs {
            let points = s
                .outline
                .iter()
                .chain(s.holes.iter().flatten())
                .chain(&s.axis);
            say(
                points.flatten().all(|v| v.abs() <= 1e6)
                    && fine(&[s.t, s.e, s.nu, s.weight, s.bed]),
                &s.id,
            )?;
        }
        for f in &self.floors {
            say(f.z.abs() <= 1e6, &f.id)?;
        }
        for c in &self.cases {
            for l in &c.loads {
                say(
                    match l {
                        Load::Node { f, .. } | Load::Settle { u: f, .. } => fine(f),
                        Load::Line {
                            dir, q, from, to, ..
                        } => {
                            fine(dir) && fine(q) && fine(&[from.unwrap_or(0.0), to.unwrap_or(0.0)])
                        }
                        Load::Point { at, f, .. } => fine(&[*at]) && fine(f),
                        Load::Area { q, .. } => fine(q),
                        Load::Push {
                            dir, top, q, more, ..
                        } => fine(dir) && fine(&[*top, *q, *more]),
                        Load::Strip { from, to, f, .. } => {
                            fine(from) && fine(to) && f.iter().all(|f| fine(f))
                        }
                        Load::Patch { outline, q, .. } => {
                            fine(q) && outline.iter().all(|p| fine(p))
                        }
                        Load::Spot { at, f, .. } => fine(at) && fine(f),
                        Load::Weight { factor } => fine(&[*factor]),
                        Load::Floor { f, at, .. } => fine(f) && fine(at),
                        Load::Strain { axial, ky, kz, .. } => fine(&[*axial, *ky, *kz]),
                        Load::Swell { strain, .. } => fine(&[*strain]),
                    },
                    &c.id,
                )?;
            }
        }
        for a in &self.analyses {
            for s in a.sets.iter().chain(&a.periods) {
                say(s.factors.values().all(|f| f.abs() <= 1e6), &s.id)?;
            }
        }
        Ok(())
    }
}
