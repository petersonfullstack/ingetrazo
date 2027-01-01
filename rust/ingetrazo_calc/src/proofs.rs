// SPDX-License-Identifier: GPL-3.0-or-later
//! What the analysis is measured against: closed solutions, and results
//! printed in books by others.

use crate::model::{Model, Refusal, V3};
use crate::solve::{Frame, Solved, Station};
use serde_json::{Value, json};
use std::collections::BTreeMap;

fn solve(model: Value) -> Result<(Frame, Vec<Vec<Solved>>), Refusal> {
    let model: Model = serde_json::from_value(model).expect("a model");
    let frame = Frame::new(model)?;
    let all = frame
        .model
        .analyses
        .iter()
        .map(|a| frame.run(a, &|_| {}))
        .collect::<Result<_, _>>()?;
    Ok((frame, all))
}

fn node(f: &Frame, id: &str) -> usize {
    f.model
        .nodes
        .iter()
        .position(|n| n.id == id)
        .expect("a node")
}

fn moved(f: &Frame, s: &Solved, id: &str) -> Vec<f64> {
    let n = node(f, id);
    s.u[6 * n..6 * n + 6].to_vec()
}

fn along(f: &Frame, s: &Solved, id: &str) -> Vec<Station> {
    let m = f
        .model
        .members
        .iter()
        .position(|m| m.id == id)
        .expect("a bar");
    f.stations(&f.model.analyses[0], s, m, 20)
}

fn near(got: f64, want: f64, part: f64, what: &str) {
    assert!(
        (got - want).abs() <= part * want.abs().max(1e-12),
        "{what}: {got} for {want}"
    );
}

/// Loads and reactions cancel: forces, and moments about the origin.
fn balanced(f: &Frame, s: &Solved) {
    let r = f.reacted(s);
    let size = s.applied.iter().fold(0.0_f64, |a, v| a.max(v.abs()));
    for d in 0..6 {
        assert!(
            (r[d] + s.applied[d]).abs() < 1e-8 * size,
            "{d}: {r:?} for {:?}",
            s.applied
        );
    }
}

/// A 0.20 × 0.50 beam of E = 25 GPa.
fn beam(id: &str, i: &str, j: &str) -> Value {
    json!({"id": id, "kind": "beam", "i": i, "j": j, "e": 25e6, "g": 1e7, "a": 0.1,
        "iy": 0.2 * 0.125 / 12.0, "iz": 0.5 * 0.008 / 12.0, "it": 1e-3})
}

fn one(sets: Value) -> Value {
    json!([{"id": "a", "sets": sets}])
}

const EI: f64 = 25e6 * 0.2 * 0.125 / 12.0;

#[test]
fn a_beam_as_the_books_have_it() {
    let mut b = beam("b", "1", "2");
    b["release"] = json!([
        [null, null, null, null, 0.0, null],
        [null, null, null, null, 0.0, null]
    ]);
    let mut deep = beam("c", "3", "4");
    deep["az"] = json!(0.08);
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [6, 0, 0]},
                  {"id": "3", "at": [0, 5, 0]}, {"id": "4", "at": [0, 8, 0]}],
        "supports": [{"node": "1", "fix": [true, true, true, true, true, true]},
                     {"node": "2", "fix": [true, true, true, true, true, true]},
                     {"node": "3", "fix": [true, true, true, true, true, true]}],
        "members": [b, deep],
        "cases": [{"id": "q", "loads": [
            {"type": "line", "member": "b", "dir": [0, 0, -1], "q": [10, 10]},
            {"type": "node", "node": "4", "f": [0, 0, -30, 0, 0, 0]}]},
          {"id": "t", "loads": [{"type": "line", "member": "b", "dir": [0, 0, -1], "q": [0, 12]}]},
          {"id": "p", "loads": [{"type": "point", "member": "b", "at": 2, "f": [0, 0, -9, 0, 0, 0]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}, {"id": "t", "factors": {"t": 1}},
                               {"id": "p", "factors": {"p": 2}}])),
    }))
    .unwrap();
    let (q, t, p) = (&all[0][0], &all[0][1], &all[0][2]);
    for s in &all[0] {
        balanced(&f, s);
    }
    // Uniform: qL²/8, 5qL⁴/384EI; shear qL/2 falling.
    let rows = along(&f, q, "b");
    let mid = rows.iter().find(|r| (r.x - 3.0).abs() < 1e-9).unwrap();
    near(mid.f[4], 45.0, 1e-9, "moment");
    near(
        mid.u[2],
        -5.0 * 10.0 * 6f64.powi(4) / (384.0 * EI),
        1e-5,
        "deflection",
    );
    near(rows[0].f[2], 30.0, 1e-9, "shear");
    // Triangle: q₀L²/(9√3) at L/√3, 0.00652 q₀L⁴/EI.
    let rows = along(&f, t, "b");
    let most = rows.iter().map(|r| r.f[4]).fold(0.0, f64::max);
    near(most, 12.0 * 36.0 / (9.0 * 3f64.sqrt()), 3e-3, "triangle");
    let deep = rows.iter().map(|r| -r.u[2]).fold(0.0, f64::max);
    near(
        deep,
        0.00652 * 12.0 * 6f64.powi(4) / EI,
        3e-3,
        "triangle, deflection",
    );
    // Point load, twice: Pab/L, and the shear jumps by it.
    let rows = along(&f, p, "b");
    let at: Vec<_> = rows.iter().filter(|r| (r.x - 2.0).abs() < 1e-9).collect();
    near(at[0].f[4], 18.0 * 2.0 * 4.0 / 6.0, 1e-9, "point");
    near(at[0].f[2] - at[1].f[2], 18.0, 1e-9, "jump");
    // Cantilever with shear: PL³/3EI + PL/GAs, and the top pulled at the root.
    near(
        moved(&f, q, "4")[2],
        -30.0 * (27.0 / (3.0 * EI) + 3.0 / (1e7 * 0.08)),
        1e-9,
        "shear",
    );
    near(along(&f, q, "c")[0].f[4], -90.0, 1e-9, "root");
}

#[test]
fn a_curved_beam_of_macneal_and_harder() {
    // 90°, inner radius 4.12, outer 4.32, thickness 0.1, E = 1e7, ν = 0.25,
    // unit loads at the tip: 0.08734 in its plane, 0.5022 out of it.
    let n = 48;
    let r = 4.22;
    let nodes: Vec<_> = (0..=n)
        .map(|k| {
            let a = std::f64::consts::FRAC_PI_2 * k as f64 / n as f64;
            json!({"id": k.to_string(), "at": [r * a.sin(), r * a.cos(), 0.0]})
        })
        .collect();
    let (b, h) = (0.1_f64, 0.2_f64);
    let it = b.powi(3) * h * (1.0 / 3.0 - 0.21 * b / h * (1.0 - (b / h).powi(4) / 12.0));
    let bars: Vec<_> = (0..n)
        .map(|k: usize| {
            json!({"id": k.to_string(), "i": k.to_string(), "j": (k + 1).to_string(), "e": 1e7, "g": 4e6,
                "a": b * h, "ay": b * h / 1.2, "az": b * h / 1.2,
                "iy": h * b.powi(3) / 12.0, "iz": b * h.powi(3) / 12.0, "it": it})
        })
        .collect();
    let (f, all) = solve(json!({
        "nodes": nodes, "members": bars,
        "supports": [{"node": "0", "fix": [true, true, true, true, true, true]}],
        "cases": [{"id": "in", "loads": [{"type": "node", "node": n.to_string(), "f": [1, 0, 0, 0, 0, 0]}]},
                  {"id": "out", "loads": [{"type": "node", "node": n.to_string(), "f": [0, 0, 1, 0, 0, 0]}]}],
        "analyses": one(json!([{"id": "in", "factors": {"in": 1}}, {"id": "out", "factors": {"out": 1}}])),
    }))
    .unwrap();
    near(
        moved(&f, &all[0][0], &n.to_string())[0],
        0.08734,
        0.02,
        "in its plane",
    );
    near(
        moved(&f, &all[0][1], &n.to_string())[2],
        0.5022,
        0.01,
        "out of its plane",
    );
}

/// A square slab of 4 m, D = 1, with its edges held as `held` says.
fn plate(held: bool, mesh: f64) -> (Frame, Solved) {
    let (a, t, nu) = (4.0, 0.02, 0.3);
    let e = 12.0 * (1.0 - nu * nu) / f64::powi(t, 3);
    let n = (a / mesh + 0.5) as usize;
    let mut nodes = vec![json!({"id": "mid", "at": [a / 2.0, a / 2.0, 0]})];
    let mut supports = Vec::new();
    for k in 0..4 * n {
        let s = (k % n) as f64 * mesh;
        let at = [[s, 0.0], [a, s], [a - s, a], [0.0, a - s]][k / n];
        nodes.push(json!({"id": k.to_string(), "at": [at[0], at[1], 0]}));
        // Turns about an edge are free, those across it are not.
        let (x, y) = (k / n % 2 == 0, k / n % 2 == 1);
        let corner = k % n == 0;
        supports.push(json!({"node": k.to_string(),
            "fix": [true, true, true, held || y || corner, held || x || corner, true]}));
    }
    let (f, mut all) = solve(json!({
        "nodes": nodes, "supports": supports, "mesh": mesh,
        "slabs": [{"id": "s", "outline": [[0, 0, 0], [a, 0, 0], [a, a, 0], [0, a, 0]], "t": t, "e": e, "nu": nu}],
        "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -1]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    let s = all.remove(0).remove(0);
    (f, s)
}

#[test]
fn square_plates_of_timoshenko() {
    // Theory of Plates and Shells, tables 8 and 35, over qa⁴/D and qa².
    let (w, m) = (256.0, 16.0);
    let at = |f: &Frame, s: &Solved, id: &str| {
        let n = node(f, id);
        f.moments(&f.model.analyses[0], s)
            .into_iter()
            .find(|r| r.1 == n)
            .unwrap()
            .2
    };
    let (f, s) = plate(false, 0.25);
    balanced(&f, &s);
    near(
        -moved(&f, &s, "mid")[2] / w,
        0.00406,
        0.01,
        "resting, deflection",
    );
    near(at(&f, &s, "mid")[0] / m, 0.0479, 0.015, "resting, mx");
    near(at(&f, &s, "mid")[1] / m, 0.0479, 0.015, "resting, my");
    let (f, s) = plate(true, 0.25);
    near(
        -moved(&f, &s, "mid")[2] / w,
        0.00126,
        0.02,
        "held, deflection",
    );
    near(at(&f, &s, "mid")[0] / m, 0.0231, 0.03, "held, mx");
    near(at(&f, &s, "8")[1] / m, -0.0513, 0.06, "held, at the edge");
}

/// Centre deflection and moments, and the moment of the edge beam, of a
/// square slab resting on two walls (x = 0, a) and on two beams, by Lévy's
/// series: w = Σ (4qa⁴/π⁵Dm⁵ + A cosh + B y sinh) sin, with the slab not
/// held by the beams (Timoshenko, art. 47).
fn on_beams(a: f64, q: f64, d: f64, nu: f64, ei: f64) -> [f64; 4] {
    let mut out = [0.0; 4];
    for m in (1..=39).step_by(2) {
        let k = m as f64 * std::f64::consts::PI / a;
        let p = 4.0 * q * a.powi(4) / (std::f64::consts::PI * m as f64).powi(5) / d
            * std::f64::consts::PI.powi(0);
        let b = a / 2.0;
        // Scaled so that cosh(kb) is 1.
        let (c, s) = (1.0, (k * b).tanh());
        // w and its derivatives in y at the edge, for A and B.
        let wa = [c, k * s, k * k * c, k.powi(3) * s];
        let wb = [
            b * s,
            s + b * k * c,
            2.0 * k * c + b * k * k * s,
            3.0 * k * k * s + b * k.powi(3) * c,
        ];
        // Nothing turned: w,yy - ν k² w = 0. The beam takes the edge's
        // force: EI k⁴ w = D (w,yyy - (2 - ν) k² w,y).
        let r1 = [
            wa[2] - nu * k * k * wa[0],
            wb[2] - nu * k * k * wb[0],
            nu * k * k * p,
        ];
        let beam = ei / d * k.powi(4);
        let r2 = [
            beam * wa[0] - wa[3] + (2.0 - nu) * k * k * wa[1],
            beam * wb[0] - wb[3] + (2.0 - nu) * k * k * wb[1],
            -beam * p,
        ];
        let det = r1[0] * r2[1] - r1[1] * r2[0];
        let (ca, cb) = (
            (r1[2] * r2[1] - r1[1] * r2[2]) / det,
            (r1[0] * r2[2] - r1[2] * r2[0]) / det,
        );
        let sign = if m % 4 == 1 { 1.0 } else { -1.0 };
        let one = 1.0 / (k * b).cosh();
        let w = p + ca * one;
        let wyy = (ca * k * k + cb * 2.0 * k) * one;
        out[0] += sign * w;
        out[1] += sign * d * (k * k * w - nu * wyy);
        out[2] += sign * d * (nu * k * k * w - wyy);
        out[3] += sign * ei * k * k * (p + ca * c + cb * b * s);
    }
    out
}

#[test]
fn a_slab_on_beams() {
    let (a, q, nu, t, e): (f64, f64, f64, f64, f64) = (6.0, 10.0, 0.2, 0.12, 25e6);
    let d = e * t.powi(3) / (12.0 * (1.0 - nu * nu));
    let exact = on_beams(a, q, d, nu, EI);
    // With beams that do not give, the plate of table 8 (ν = 0.3).
    near(
        on_beams(1.0, 1.0, 1.0, 0.3, 1e9)[0],
        0.00406,
        2e-3,
        "the series",
    );
    let n = 24;
    let at = |k: usize| a * k as f64 / n as f64;
    let mut nodes = vec![json!({"id": "mid", "at": [a / 2.0, a / 2.0, 0]})];
    let mut supports = Vec::new();
    for (side, x) in [0.0, a].into_iter().enumerate() {
        for k in 0..=n {
            let id = format!("{side}-{k}");
            nodes.push(json!({"id": id, "at": [x, at(k), 0]}));
            supports.push(json!({"node": id, "fix": [true, true, true, true, false, true]}));
        }
    }
    // The beams twist without holding the slab: almost no torsion.
    let mut beams = [
        beam("low", "0-0", "1-0"),
        beam("high", &format!("0-{n}"), &format!("1-{n}")),
    ];
    for b in &mut beams {
        b["it"] = json!(1e-9);
    }
    let (f, all) = solve(json!({
        "nodes": nodes, "supports": supports, "members": beams, "mesh": a / n as f64,
        "slabs": [{"id": "s", "outline": [[0, 0, 0], [a, 0, 0], [a, a, 0], [0, a, 0]], "t": t, "e": e, "nu": nu}],
        "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -q]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    let s = &all[0][0];
    balanced(&f, s);
    let mid = f
        .moments(&f.model.analyses[0], s)
        .into_iter()
        .find(|r| r.1 == node(&f, "mid"))
        .unwrap()
        .2;
    near(-moved(&f, s, "mid")[2], exact[0], 0.01, "deflection");
    near(mid[0], exact[1], 0.015, "mx");
    near(mid[1], exact[2], 0.02, "my");
    let most = along(&f, s, "low")
        .iter()
        .map(|r| r.f[4])
        .fold(0.0, f64::max);
    near(most, exact[3], 0.01, "the beam");
}

#[test]
fn ribs_carry_one_way() {
    // 4 × 6 m, 6 kN/m² on ribs along the 4 m: the beams they rest on get
    // 12 kN/m; as a plate held on four sides they would get about 8.
    let n = 10;
    let mut nodes = Vec::new();
    let mut bars = Vec::new();
    let mut loads = Vec::new();
    for (side, x) in [0.0, 4.0].into_iter().enumerate() {
        for (k, y) in [0.0, 6.0].into_iter().enumerate() {
            nodes.push(json!({"id": format!("c{side}{k}"), "at": [x, y, 0]}));
        }
        bars.push(beam(
            &format!("b{side}"),
            &format!("c{side}0"),
            &format!("c{side}1"),
        ));
    }
    for k in 0..n {
        let y = 0.3 + 0.6 * k as f64;
        for (side, x) in [0.0, 4.0].into_iter().enumerate() {
            nodes.push(json!({"id": format!("r{side}{k}"), "at": [x, y, 0]}));
        }
        let mut rib = beam(&format!("r{k}"), &format!("r0{k}"), &format!("r1{k}"));
        rib["kind"] = json!("rib");
        rib["release"] = json!([
            [null, null, null, null, 0.0, 0.0],
            [null, null, null, null, 0.0, 0.0]
        ]);
        bars.push(rib);
        loads.push(
            json!({"type": "line", "member": format!("r{k}"), "dir": [0, 0, -1], "q": [3.6, 3.6]}),
        );
    }
    let supports: Vec<_> = ["c00", "c01", "c10", "c11"]
        .map(|n| json!({"node": n, "fix": [true, true, true, false, true, true]}))
        .to_vec();
    let (f, all) = solve(
        json!({"nodes": nodes, "members": bars, "supports": supports,
        "cases": [{"id": "q", "loads": loads}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}]))}),
    )
    .unwrap();
    let s = &all[0][0];
    balanced(&f, s);
    near(s.reactions[0][2], 12.0 * 6.0 / 2.0, 1e-6, "at a corner");
}

fn column(second: &str) -> (Frame, Solved) {
    // Moncayo (EESC-USP, 2011), 3.2: a column of 0.50 × 1.00 m and 5 m held at
    // the foot, 1.4 × 10 000 kN down and 1.4 × 50 kN across, 0.7 EI of 28 GPa.
    let (f, mut all) = solve(json!({
        "nodes": [{"id": "0", "at": [0, 0, 0]}, {"id": "1", "at": [0, 0, 5]}],
        "supports": [{"node": "0", "fix": [true, true, true, true, true, true]}],
        "members": [{"id": "c", "kind": "column", "i": "0", "j": "1", "up": [1, 0, 0], "e": 28e6, "g": 1e7,
            "a": 0.5, "iy": 0.5 / 12.0, "iz": 0.125 / 12.0, "it": 0.02}],
        "cases": [{"id": "all", "loads": [{"type": "node", "node": "1", "f": [50, 0, -10000, 0, 0, 0]}]}],
        "analyses": [{"id": "a", "bending": {"column": 0.7}, "second": second,
                      "sets": [{"id": "u", "factors": {"all": 1.4}}]}],
    }))
    .unwrap();
    let s = all.remove(0).remove(0);
    (f, s)
}

#[test]
fn the_second_order_of_a_column() {
    // Table 3.1: 350, 400.008, 407.154, 408.175, 408.321, 408.342 kN·m.
    let (f, s) = column("global");
    near(s.reactions[0][4].abs(), 408.342, 5e-5, "P-Δ");
    let rows = along(&f, &s, "c");
    near(rows[0].f[4].abs(), 408.342, 5e-5, "P-Δ, along the bar");
    assert!(
        rows.last().unwrap().f[4].abs() < 1e-6,
        "nothing at the free end"
    );
    // With the bend of the bar: F tan(kL)/k at the foot.
    let (_, s) = column("full");
    let k = (14_000.0 / (0.7 * 28e6 / 24.0)) as f64;
    near(
        s.reactions[0][4].abs(),
        70.0 * (k.sqrt() * 5.0).tan() / k.sqrt(),
        1e-3,
        "P-Δ and P-δ",
    );
}

#[test]
fn too_much_load_is_refused() {
    let r = solve(json!({
        "nodes": [{"id": "0", "at": [0, 0, 0]}, {"id": "1", "at": [0, 0, 5]}],
        "supports": [{"node": "0", "fix": [true, true, true, true, true, true]}],
        "members": [beam("c", "0", "1")],
        "cases": [{"id": "p", "loads": [{"type": "node", "node": "1", "f": [1, 0, -20000, 0, 0, 0]}]}],
        "analyses": [{"id": "a", "second": "full", "sets": [{"id": "u", "factors": {"p": 1}}]}],
    }));
    assert_eq!(
        r.err().map(|e| (e.code, e.about)),
        Some(("unstable", "u".to_string()))
    );
}

/// Four columns of 3 m under a rigid floor of 6 × 4 m.
fn table(floor: bool) -> Value {
    let corners = [[0.0, 0.0], [6.0, 0.0], [6.0, 4.0], [0.0, 4.0]];
    let mut nodes = Vec::new();
    let mut bars = Vec::new();
    let mut supports = Vec::new();
    for (k, c) in corners.iter().enumerate() {
        nodes.push(json!({"id": format!("f{k}"), "at": [c[0], c[1], 0]}));
        nodes.push(json!({"id": format!("t{k}"), "at": [c[0], c[1], 3]}));
        bars.push(json!({"id": format!("c{k}"), "kind": "column", "i": format!("f{k}"), "j": format!("t{k}"),
            "e": 25e6, "g": 1e7, "a": 0.09, "iy": 6.75e-4, "iz": 6.75e-4, "it": 1.14e-3}));
        supports
            .push(json!({"node": format!("f{k}"), "fix": [true, true, true, true, true, true]}));
    }
    json!({"nodes": nodes, "members": bars, "supports": supports,
        "floors": if floor { json!([{"id": "1", "z": 3}]) } else { json!([]) },
        "cases": [{"id": "w", "loads": [{"type": "floor", "floor": "1", "f": [60, 0, 0], "at": [3, 4]}]},
                  {"id": "g", "loads": (0..4).map(|k| json!({"type": "node", "node": format!("t{k}"),
                      "f": [0, 0, -100, 0, 0, 0]})).collect::<Vec<_>>()}],
        "analyses": [{"id": "a", "sets": [{"id": "w", "factors": {"w": 1}}],
                      "periods": {"id": "m", "factors": {"g": 1}}}]})
}

#[test]
fn a_rigid_floor() {
    let (f, all) = solve(table(true)).unwrap();
    let s = &all[0][0];
    balanced(&f, s);
    let k = 3.0 * 25e6 * 6.75e-4 / 27.0;
    let turn = -120.0 / (4.0 * k * 13.0 + 4.0 * 1e7 * 1.14e-3 / 3.0);
    let u = moved(&f, s, "t0");
    near(u[5], turn, 1e-9, "turn");
    near(u[0], 60.0 / (4.0 * k) + 2.0 * turn, 1e-9, "across");
    near(u[1], -3.0 * turn, 1e-9, "sideways");
    // Its longest period: 40.79 t on four cantilevers.
    let how = &f.model.analyses[0];
    let t = f.periods(how, how.periods.as_ref().unwrap(), 3).unwrap();
    near(
        t[0].period,
        std::f64::consts::TAU * (400.0 / 9.80665 / (4.0 * k)).sqrt(),
        1e-6,
        "period",
    );
}

#[test]
fn what_is_loose_is_named() {
    let mut m = table(true);
    for b in m["members"].as_array_mut().unwrap() {
        b["release"] = json!([
            [null, null, null, null, 0.0, 0.0],
            [null, null, null, null, 0.0, 0.0]
        ]);
    }
    let e = solve(m).err().unwrap();
    assert_eq!(e.code, "loose");
    assert!(e.about.starts_with('t'), "{e:?}");
    let e = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [4, 0, 0]}],
        "supports": [{"node": "1", "fix": [true, true, true, true, false, true]}],
        "members": [beam("b", "1", "2")],
        "cases": [], "analyses": one(json!([])),
    }))
    .err()
    .unwrap();
    assert_eq!((e.code, &e.about[..1]), ("loose", "2"));
}

#[test]
fn free_strain_settlement_and_springs() {
    let fix = json!([true, true, true, true, true, true]);
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [5, 0, 0]}, {"id": "3", "at": [0, 3, 0]},
                  {"id": "4", "at": [5, 3, 0]}],
        "supports": [{"node": "1", "fix": fix}, {"node": "2", "fix": fix}, {"node": "3", "fix": fix},
                     {"node": "4", "spring": [0, 0, 500, 0, 0, 0]}],
        "members": [beam("held", "1", "2"), beam("free", "3", "4")],
        "cases": [
            {"id": "t", "loads": [{"type": "strain", "member": "held", "axial": 1e-4},
                                  {"type": "strain", "member": "free", "axial": 1e-4, "ky": 1e-3}]},
            {"id": "s", "loads": [{"type": "settle", "node": "2", "u": [0, 0, -0.01, 0, 0, 0]}]},
            {"id": "p", "loads": [{"type": "node", "node": "4", "f": [0, 0, -40, 0, 0, 0]}]}],
        "analyses": one(json!([{"id": "t", "factors": {"t": 1}}, {"id": "s", "factors": {"s": 1}},
                               {"id": "p", "factors": {"p": 1}}])),
    }))
    .unwrap();
    near(
        along(&f, &all[0][0], "held")[3].f[0],
        -25e6 * 0.1 * 1e-4,
        1e-9,
        "held against heat",
    );
    near(moved(&f, &all[0][0], "4")[0], 5e-4, 1e-9, "free to grow");
    near(
        along(&f, &all[0][1], "held")[0].f[4],
        -6.0 * EI * 0.01 / 25.0,
        1e-9,
        "settled",
    );
    let k = 3.0 * EI / 125.0;
    near(
        moved(&f, &all[0][2], "4")[2],
        -40.0 / (k + 500.0),
        1e-9,
        "on a spring",
    );
    balanced(&f, &all[0][2]);
}

#[test]
fn ends_that_do_not_bend() {
    // 6 m between axes with 0.4 m of column at each end, held: qL²/12 of the
    // 5.2 m that bend, and what the rigid ends add at the axes.
    let mut b = beam("b", "1", "2");
    b["rigid"] = json!([0.4, 0.4]);
    let fix = json!([true, true, true, true, true, true]);
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [6, 0, 0]}],
        "supports": [{"node": "1", "fix": fix}, {"node": "2", "spring": [1e9, 1e9, 1e9, 1e9, 1e12, 1e9]}],
        "members": [b],
        "cases": [{"id": "q", "loads": [{"type": "line", "member": "b", "dir": [0, 0, -1], "q": [20, 20]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    let s = &all[0][0];
    balanced(&f, s);
    let rows = along(&f, s, "b");
    near(rows[0].x, 0.4, 1e-9, "where it starts");
    near(rows[0].f[4], -20.0 * 5.2 * 5.2 / 12.0, 1e-4, "at the face");
    near(
        s.reactions[0][4].abs(),
        20.0 * 5.2 * 5.2 / 12.0 + 20.0 * 2.6 * 0.4 + 20.0 * 0.08,
        1e-4,
        "at the axis",
    );
}

/// Two floors of 12 × 5 m, the second with a hole and an edge that rests, a
/// ramp, rigid ends and beams off their axes.
#[test]
fn a_building_balances() {
    let mut nodes = Vec::new();
    let mut bars = Vec::new();
    let mut supports = Vec::new();
    let mut slabs = Vec::new();
    for z in 0..3 {
        for x in 0..3 {
            for y in 0..2 {
                let id = format!("{x}{y}{z}");
                nodes.push(json!({"id": id, "at": [6 * x, 5 * y, 3 * z]}));
                if z == 0 {
                    supports.push(json!({"node": id, "fix": [true, true, true, true, true, true]}));
                } else {
                    bars.push(json!({"id": format!("c{id}"), "kind": "column", "i": format!("{x}{y}{}", z - 1),
                        "j": id, "up": [1, 0, 0], "e": 25e6, "g": 1e7, "a": 0.1, "iy": 2.08e-3, "iz": 3.3e-4,
                        "it": 1e-3, "weight": 25}));
                    let mut add = |to: String| {
                        let mut b = beam(&format!("b{id}{to}"), &id, &to);
                        b["rigid"] = json!([0.2, 0.2]);
                        b["offset"] = json!([[0, 0, -0.1], [0, 0, -0.1]]);
                        b["weight"] = json!(25);
                        bars.push(b);
                    };
                    if x < 2 {
                        add(format!("{}{y}{z}", x + 1));
                    }
                    if y == 0 {
                        add(format!("{x}1{z}"));
                    }
                }
            }
        }
        if z > 0 {
            for x in 0..2 {
                let (x, h) = (6.0 * x as f64, 3.0 * z as f64);
                let hole = [
                    [x + 1.0, 1.0, h],
                    [x + 2.5, 1.0, h],
                    [x + 2.5, 3.0, h],
                    [x + 1.0, 3.0, h],
                ];
                slabs.push(
                    json!({"id": format!("s{z}{x}"), "t": 0.12, "e": 25e6, "nu": 0.2, "weight": 25,
                    "outline": [[x, 0, h], [x + 6.0, 0, h], [x + 6.0, 5, h], [x, 5, h]],
                    "holes": if z == 2 { json!([hole]) } else { json!([]) },
                    "hinged": if z == 2 { json!([1]) } else { json!([]) }}),
                );
            }
        }
    }
    slabs.push(
        json!({"id": "ramp", "t": 0.12, "e": 25e6, "nu": 0.2, "weight": 25,
        "outline": [[12, 0, 0], [12, 5, 0], [6, 5, 3], [6, 0, 3]]}),
    );
    let (f, all) = solve(json!({"nodes": nodes, "members": bars, "supports": supports, "slabs": slabs,
        "floors": [{"id": "1", "z": 3}, {"id": "2", "z": 6}], "mesh": 0.6,
        "cases": [{"id": "g", "loads": [{"type": "weight", "factor": 1}]},
            {"id": "q", "loads": [{"type": "area", "slab": "s20", "q": [0, 0, -3]},
                                  {"type": "area", "slab": "ramp", "q": [0, 0, -4]}]},
            {"id": "w", "loads": [{"type": "floor", "floor": "2", "f": [0, 40, 0], "at": [6.9, 2.5]}]}],
        "analyses": [{"id": "a", "sets": [{"id": "u", "factors": {"g": 1.4, "q": 1.4, "w": 0.84}},
                                          {"id": "g", "factors": {"g": 1}}]},
            {"id": "b", "bending": {"beam": 0.4, "column": 0.8, "slab": 0.3}, "torsion": {"beam": 0.15},
             "second": "global", "sets": [{"id": "u", "factors": {"g": 1.4, "q": 1.4, "w": 0.84}}]}]}))
    .unwrap();
    balanced(&f, &all[0][0]);
    balanced(&f, &all[0][1]);
    // Own weight by hand: slabs less holes, ramp, beams (whole), columns.
    let ramp = 5.0 * 45f64.sqrt();
    let want = 25.0 * (0.12 * (120.0 - 6.0 + ramp) + 0.1 * (2.0 * (24.0 + 15.0) + 36.0));
    near(-all[0][1].applied[2], want, 1e-9, "weight");
    // In the second order the drift grows and the load still comes down.
    let (one, two) = (
        moved(&f, &all[0][0], "112")[1],
        moved(&f, &all[1][0], "112")[1],
    );
    assert!(two > one && one > 0.0, "{one} {two}");
    near(
        f.reacted(&all[1][0])[2],
        -all[1][0].applied[2],
        1e-7,
        "second order, down",
    );
}

/// Four floors of 3 × 2 uneven bays with their slabs, wind off the middle,
/// against the figures DetailCraft's solver (Apache-2.0, commit 3570d71a;
/// other elements, other mesh, 250 mm) gave for the same building.
#[test]
fn the_same_building_in_another_program() {
    let (xs, ys, n) = ([0.0, 5.0, 9.0, 14.0], [0.0, 4.0, 9.0], 4);
    let flat = |b: f64, d: f64| {
        b.powi(3) * d * (1.0 / 3.0 - 0.21 * b / d * (1.0 - (b / d).powi(4) / 12.0))
    };
    let bar = |id: String, i: String, j: String, b: f64, d: f64| {
        json!({"id": id, "i": i, "j": j, "e": 25e6, "g": 25e6 / 2.4, "a": b * d, "iy": b * d.powi(3) / 12.0,
            "iz": d * b.powi(3) / 12.0, "it": flat(b, d), "weight": 25})
    };
    let (mut nodes, mut bars, mut supports, mut slabs, mut area, mut floors, mut wind) =
        (vec![], vec![], vec![], vec![], vec![], vec![], vec![]);
    for k in 0..=n {
        let z = 3.0 * k as f64;
        for (i, x) in xs.iter().enumerate() {
            for (j, y) in ys.iter().enumerate() {
                let id = format!("{i}{j}{k}");
                nodes.push(json!({"id": id, "at": [x, y, z]}));
                if k == 0 {
                    supports.push(json!({"node": id, "fix": [true, true, true, true, true, true]}));
                    continue;
                }
                let mut c = bar(
                    format!("c{id}"),
                    format!("{i}{j}{}", k - 1),
                    id.clone(),
                    0.2,
                    0.4,
                );
                c["up"] = json!([1, 0, 0]);
                bars.push(c);
                if i < 3 {
                    bars.push(bar(
                        format!("x{id}"),
                        id.clone(),
                        format!("{}{j}{k}", i + 1),
                        0.15,
                        0.5,
                    ));
                }
                if j < 2 {
                    bars.push(bar(
                        format!("y{id}"),
                        id.clone(),
                        format!("{i}{}{k}", j + 1),
                        0.15,
                        0.5,
                    ));
                }
                if i < 3 && j < 2 {
                    let (x2, y2) = (xs[i + 1], ys[j + 1]);
                    slabs.push(
                        json!({"id": id, "t": 0.12, "e": 25e6, "nu": 0.2, "weight": 25,
                        "outline": [[x, y, z], [x2, y, z], [x2, y2, z], [x, y2, z]]}),
                    );
                    area.push(json!({"type": "area", "slab": id, "q": [0, 0, -2]}));
                }
            }
        }
        if k > 0 {
            floors.push(json!({"id": k.to_string(), "z": z}));
            wind.push(json!({"type": "floor", "floor": k.to_string(), "f": [0, 30, 0], "at": [8.05, 4.5]}));
        }
    }
    let (f, all) = solve(json!({"nodes": nodes, "members": bars, "supports": supports, "slabs": slabs,
        "floors": floors, "mesh": 0.25,
        "cases": [{"id": "g", "loads": [{"type": "weight", "factor": 1}]}, {"id": "q", "loads": area},
                  {"id": "w", "loads": wind}],
        "analyses": one(json!([{"id": "g", "factors": {"g": 1}}, {"id": "q", "factors": {"q": 1}},
                               {"id": "w", "factors": {"w": 1}}]))}))
    .unwrap();
    let foot = |s: &Solved, id: &str| {
        s.reactions[f.model.supports.iter().position(|x| x.node == id).unwrap()]
    };
    let ends = |s: &Solved, id: &str| {
        let m: Vec<f64> = along(&f, s, id).iter().map(|r| r.f[4]).collect();
        (
            m.iter().copied().fold(f64::MIN, f64::max),
            m.iter().copied().fold(f64::MAX, f64::min),
        )
    };
    let [g, q, w] = &all[0][..] else { panic!() };
    for s in [g, q, w] {
        balanced(&f, s);
    }
    for (s, id, want) in [
        (g, "000", 103.464),
        (g, "110", 375.597),
        (g, "320", 123.579),
        (q, "000", 32.237),
        (q, "110", 186.348),
    ] {
        near(foot(s, id)[2], want, 2e-3, id);
    }
    near(foot(w, "000")[3], 13.770, 1e-3, "wind, at a foot");
    near(moved(&f, w, "324")[1], 0.012316, 1e-3, "wind, at the top");
    for (s, id, most, least) in [
        (g, "x112", 5.144, -13.389),
        (g, "y112", 17.142, -20.877),
        (g, "c111", 1.767, -3.533),
        (q, "y112", 9.912, -11.626),
        (w, "y112", 9.951, -14.092),
    ] {
        let (a, b) = ends(s, id);
        near(a, most, 7e-3, id);
        near(b, least, 7e-3, id);
    }
}

// ---- what an independent review found the first proofs did not touch ----------

const HELD: [bool; 6] = [true; 6];

fn refused(model: Value) -> &'static str {
    let model = match serde_json::from_value::<Model>(model) {
        Ok(m) => m,
        Err(_) => return "words",
    };
    match Frame::new(model).and_then(|f| {
        f.model
            .analyses
            .iter()
            .map(|a| f.run(a, &|_| {}))
            .collect::<Result<Vec<_>, _>>()
            .map(|_| ())
    }) {
        Ok(()) => "",
        Err(e) => e.code,
    }
}

/// One bar of 20 × 50 from `1` to `2`, 5 m along X, held at both ends, with
/// some of its values and those of the model changed.
fn bar(more: Value, bar: Value) -> Value {
    let mut b = beam("b", "1", "2");
    b.as_object_mut()
        .unwrap()
        .extend(bar.as_object().unwrap().clone());
    let mut m = json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [5, 0, 0]}],
        "supports": [{"node": "1", "fix": HELD}, {"node": "2", "fix": HELD}],
        "members": [b],
        "cases": [{"id": "q", "loads": [{"type": "line", "member": "b", "dir": [0, 0, -1], "q": [10, 10]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    });
    m.as_object_mut()
        .unwrap()
        .extend(more.as_object().unwrap().clone());
    m
}

#[test]
fn a_braced_column_bends_under_its_load() {
    // 30 × 20 cm, 3 m, pinned at both ends, 10 kN/m across. With N = 0.6 and
    // 0.8 of the Euler load: M = q/k² (sec(kL/2) - 1) = 28.6 and 57.7 kN·m;
    // past it, no answer.
    let ei = 25e6 * 0.3 * 0.008 / 12.0;
    let euler = std::f64::consts::PI.powi(2) * ei / 9.0;
    let run = |part: f64| {
        solve(json!({
            "nodes": [{"id": "0", "at": [0, 0, 0]}, {"id": "1", "at": [0, 0, 3]}],
            "supports": [{"node": "0", "fix": [true, true, true, false, false, true]},
                         {"node": "1", "fix": [true, true, false, false, false, false]}],
            "members": [{"id": "c", "kind": "column", "i": "0", "j": "1", "up": [1, 0, 0], "e": 25e6, "g": 1e7,
                "a": 0.06, "iy": 0.3 * 0.008 / 12.0, "iz": 0.2 * 0.027 / 12.0, "it": 1e-3}],
            "cases": [{"id": "p", "loads": [{"type": "node", "node": "1", "f": [0, 0, -part * euler, 0, 0, 0]},
                {"type": "line", "member": "c", "dir": [1, 0, 0], "q": [10, 10]}]}],
            "analyses": [{"id": "a", "second": "full", "sets": [{"id": "u", "factors": {"p": 1}}]}],
        }))
    };
    for part in [0.6, 0.8] {
        let (f, all) = run(part).unwrap();
        let k = (part * euler / ei).sqrt();
        let want = 10.0 / (k * k) * (1.0 / (k * 1.5).cos() - 1.0);
        let rows = along(&f, &all[0][0], "c");
        let most = rows.iter().map(|r| r.f[4].abs()).fold(0.0, f64::max);
        near(most, want, 5e-3, "braced");
        assert!(rows[0].f[4].abs() < 1e-6 && rows.last().unwrap().f[4].abs() < 0.01 * want);
    }
    assert_eq!(run(1.05).err().map(|e| e.code), Some("unstable"));
}

#[test]
fn a_rigid_length_drifts_too() {
    // A cantilever of 3 m whose last 0.5 m does not bend, 2000 kN down and
    // 10 kN across at the top: at the foot, H·L + N·u.
    let (f, all) = solve(json!({
        "nodes": [{"id": "0", "at": [0, 0, 0]}, {"id": "1", "at": [0, 0, 3]}],
        "supports": [{"node": "0", "fix": HELD}],
        "members": [{"id": "c", "kind": "column", "i": "0", "j": "1", "up": [1, 0, 0], "e": 25e6, "g": 1e7,
            "a": 0.06, "iy": 0.3 * 0.008 / 12.0, "iz": 4.5e-4, "it": 1e-3, "rigid": [0.2, 0.5]}],
        "cases": [{"id": "p", "loads": [{"type": "node", "node": "1", "f": [10, 0, -400, 0, 0, 0]}]}],
        "analyses": [{"id": "a", "second": "global", "sets": [{"id": "u", "factors": {"p": 1}}]},
                     {"id": "b", "second": "full", "sets": [{"id": "u", "factors": {"p": 1}}]}],
    }))
    .unwrap();
    for s in [&all[0][0], &all[1][0]] {
        near(
            s.reactions[0][4].abs(),
            30.0 + 400.0 * moved(&f, s, "1")[0],
            1e-6,
            "the drift times the load",
        );
    }
}

#[test]
fn slabs_of_any_outline() {
    let slab = |outline: Vec<[f64; 2]>, axis: f64| {
        let n = outline.len();
        let nodes: Vec<_> = (0..n)
            .map(|k| json!({"id": k.to_string(), "at": [outline[k][0], outline[k][1], 3.0]}))
            .collect();
        let supports: Vec<_> = (0..n)
            .map(|k| json!({"node": k.to_string(), "fix": HELD}))
            .collect();
        let ring: Vec<_> = outline.iter().map(|p| [p[0], p[1], 3.0]).collect();
        solve(json!({"nodes": nodes, "supports": supports, "mesh": 0.5,
            "slabs": [{"id": "s", "outline": ring, "t": 0.12, "e": 25e6, "nu": 0.2, "axis": [axis.cos(), axis.sin(), 0]}],
            "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -5]}]}],
            "analyses": one(json!([{"id": "q", "factors": {"q": 1}}]))}))
    };
    let turned = |p: [f64; 2], a: f64| {
        [
            p[0] * a.cos() - p[1] * a.sin(),
            p[0] * a.sin() + p[1] * a.cos(),
        ]
    };
    let square = [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]];
    let mut middle = Vec::new();
    for a in [0.0, 0.01, 0.4, 1.0] {
        let (f, all) = slab(square.iter().map(|p| turned(*p, a)).collect(), a).unwrap();
        near(-all[0][0].applied[2], 100.0, 1e-9, "all of it is loaded");
        balanced(&f, &all[0][0]);
        middle.push(
            all[0][0]
                .u
                .iter()
                .skip(2)
                .step_by(6)
                .copied()
                .fold(0.0, f64::min),
        );
    }
    for w in &middle[1..] {
        near(*w, middle[0], 0.02, "turned with its axis, the same");
    }
    let round: Vec<_> = (0..36)
        .map(|k| f64::from(k) * std::f64::consts::TAU / 36.0)
        .map(|a| [3.0 * a.cos(), 3.0 * a.sin()])
        .collect();
    for (outline, area) in [
        (
            vec![[0.0, 0.0], [4.0, 0.0], [4.0, 3.0], [3.0, 4.0], [0.0, 4.0]],
            15.5,
        ),
        (vec![[0.0, 0.0], [6.0, 0.0], [4.0, 3.0], [1.0, 3.0]], 13.5),
        (vec![[0.0, 0.0], [5.0, 1.0], [2.0, 4.0]], 9.0),
        (
            vec![[0.0, 0.0], [4.0, 1e-12], [4.0, 3.0], [1e-12, 3.0]],
            12.0,
        ),
        (
            round,
            0.5 * 36.0 * 9.0 * (std::f64::consts::TAU / 36.0).sin(),
        ),
    ] {
        let (f, all) = slab(outline, 0.0).unwrap();
        near(-all[0][0].applied[2], 5.0 * area, 1e-6, "its area");
        balanced(&f, &all[0][0]);
    }
}

#[test]
fn a_settlement_reaches_what_follows_the_node() {
    // A strip 4 m long and 1 m wide, clamped at one end, whose other end rests
    // on a beam between two supports that go down 1 cm: 3 D' δ / L³ of force.
    let e = 25e6 * 0.12_f64.powi(3) / 12.0;
    let model = |rigid: f64| {
        let mut b = beam("b", "2", "3");
        b["rigid"] = json!([rigid, rigid]);
        json!({
            "nodes": [{"id": "0", "at": [0, 0, 0]}, {"id": "1", "at": [0, 1, 0]}, {"id": "2", "at": [4, 0, 0]},
                      {"id": "3", "at": [4, 1, 0]}, {"id": "4", "at": [0, 0.5, 0]}],
            "supports": [{"node": "0", "fix": HELD}, {"node": "1", "fix": HELD}, {"node": "4", "fix": HELD},
                         {"node": "2", "fix": HELD}, {"node": "3", "fix": HELD}],
            "members": [b], "mesh": 0.5,
            "slabs": [{"id": "s", "outline": [[0, 0, 0], [4, 0, 0], [4, 1, 0], [0, 1, 0]], "t": 0.12, "e": 25e6,
                "nu": 0.0, "hinged": [1]}],
            "cases": [{"id": "s", "loads": [{"type": "settle", "node": "2", "u": [0, 0, -0.01, 0, 0, 0]},
                                            {"type": "settle", "node": "3", "u": [0, 0, -0.01, 0, 0, 0]}]}],
            "analyses": one(json!([{"id": "s", "factors": {"s": 1}}])),
        })
    };
    for rigid in [0.0, 0.3] {
        let (_, all) = solve(model(rigid)).unwrap();
        let s = &all[0][0];
        near(
            -(s.reactions[3][2] + s.reactions[4][2]),
            3.0 * e * 0.01 / 64.0,
            0.02,
            "what pulls it back",
        );
        let sum: f64 = s.reactions.iter().map(|r| r[2]).sum();
        assert!(sum.abs() < 1e-6, "{sum}");
    }
}

#[test]
fn reactions_of_supports_with_slab_in_their_rigid_ends() {
    for rigid in [0.0, 0.3, 0.6] {
        let at = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]];
        let nodes: Vec<_> = (0..4)
            .map(|k| json!({"id": k.to_string(), "at": [at[k][0], at[k][1], 0]}))
            .collect();
        let supports: Vec<_> = (0..4)
            .map(|k| json!({"node": k.to_string(), "fix": HELD}))
            .collect();
        let bars: Vec<_> = (0..4)
            .map(|k: usize| {
                let mut b = beam(&k.to_string(), &k.to_string(), &((k + 1) % 4).to_string());
                b["rigid"] = json!([rigid, rigid]);
                b
            })
            .collect();
        let (f, all) = solve(json!({"nodes": nodes, "supports": supports, "members": bars, "mesh": 0.25,
            "slabs": [{"id": "s", "outline": [[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0]], "t": 0.1, "e": 25e6, "nu": 0.2}],
            "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -10]}]}],
            "analyses": one(json!([{"id": "q", "factors": {"q": 1}}]))}))
        .unwrap();
        balanced(&f, &all[0][0]);
        for r in &all[0][0].reactions {
            near(r[2], 40.0, 3e-3, "a quarter each");
        }
    }
}

#[test]
fn a_floor_held_at_a_point_is_held() {
    // The rigid floor of four columns, one of its nodes held in x and y: it
    // turns about it, and the hold takes what the columns do not.
    let mut m = table(true);
    m["supports"]
        .as_array_mut()
        .unwrap()
        .push(json!({"node": "t0", "fix": [true, true, false, false, false, false]}));
    let (f, all) = solve(m).unwrap();
    let s = &all[0][0];
    balanced(&f, s);
    let k = 3.0 * 25e6 * 6.75e-4 / 27.0;
    // About t0: columns at (6, 0), (6, 4), (0, 4); 60 kN 4 m off.
    let turn = -240.0 / (k * (36.0 + 52.0 + 16.0) + 4.0 * 1e7 * 1.14e-3 / 3.0);
    near(moved(&f, s, "t0")[5], turn, 1e-9, "it turns");
    assert!(moved(&f, s, "t0")[0].abs() < 1e-12);
    near(moved(&f, s, "t2")[0], -4.0 * turn, 1e-9, "the far corner");
    near(
        s.reactions[4][0],
        -60.0 - 2.0 * k * 4.0 * turn,
        1e-9,
        "the hold",
    );
}

#[test]
fn a_beam_with_the_slab_above_its_axis_says_its_axial_force() {
    // 6 m, pinned, 1 m of slab each side, 10 kN/m in all: M + N·e of the beam
    // and the slab's own make qL²/8.
    let mut b = beam("b", "1", "2");
    b["offset"] = json!([[0, 0, -0.2], [0, 0, -0.2]]);
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [6, 0, 0]}, {"id": "m", "at": [3, 0, 0]}],
        "supports": [{"node": "1", "fix": [true, true, true, true, false, true]},
                     {"node": "2", "fix": [false, true, true, true, false, false]}],
        "members": [b], "mesh": 0.25,
        "slabs": [{"id": "s", "outline": [[0, -1, 0], [6, -1, 0], [6, 1, 0], [0, 1, 0]], "t": 0.1, "e": 25e6, "nu": 0.0}],
        "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -5]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    let s = &all[0][0];
    let mid = along(&f, s, "b")
        .into_iter()
        .min_by(|a, b| (a.x - 3.0).abs().total_cmp(&(b.x - 3.0).abs()))
        .unwrap();
    // Across the slab at mid-span: mx, and nx, which balances the beam's N.
    let mut row: Vec<_> = f
        .moments(&f.model.analyses[0], s)
        .into_iter()
        .filter(|r| (f.mesh.at[r.1][0] - 3.0).abs() < 1e-6)
        .map(|r| (f.mesh.at[r.1][1], r.2))
        .collect();
    row.sort_by(|a, b| a.0.total_cmp(&b.0));
    let sum = |k: usize| -> f64 {
        row.windows(2)
            .map(|w| (w[1].0 - w[0].0) * (w[0].1[k] + w[1].1[k]) / 2.0)
            .sum()
    };
    near(
        mid.f[4] + mid.f[0] * 0.2 + sum(0),
        45.0,
        0.03,
        "of the whole section",
    );
    near(
        sum(5),
        -mid.f[0],
        0.05,
        "the slab pushes what the beam pulls",
    );
}

#[test]
fn the_shear_of_a_beam_under_a_slab() {
    // 4 m, held, a strip of slab 1 m wide on it with ν = 0 and no stiffness to
    // speak of: qL/2 at the support, not what is left of it at the first point.
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [4, 0, 0]}],
        "supports": [{"node": "1", "fix": HELD}, {"node": "2", "fix": HELD}],
        "members": [beam("b", "1", "2")], "mesh": 0.5,
        "slabs": [{"id": "s", "outline": [[0, -0.5, 0], [4, -0.5, 0], [4, 0.5, 0], [0, 0.5, 0]], "t": 0.02, "e": 25e6, "nu": 0.0}],
        "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -10]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    let rows = along(&f, &all[0][0], "b");
    near(rows[0].f[2], 20.0, 0.03, "at the support");
    near(rows.last().unwrap().f[2], -20.0, 0.05, "at the other");
    near(rows[0].f[4], -40.0 / 3.0, 0.03, "held");
    near(
        rows.iter().map(|r| r.f[4]).fold(0.0, f64::max),
        20.0 / 3.0,
        0.04,
        "mid-span",
    );
}

#[test]
fn the_shear_of_a_beam_is_how_its_moment_changes() {
    // A square slab on four beams between posts: the twist of its edge bends
    // the beams too, and V = dM/dx at any cut of the slab.
    for mesh in [0.5, 0.25] {
        let side = |id: &str, i: &str, j: &str| {
            json!({"id": id, "i": i, "j": j, "e": 24e6, "g": 10e6, "a": 0.12, "ay": 0.1, "az": 0.1,
                   "iy": 3.6e-3, "iz": 4e-4, "it": 1e-4, "up": [0, 0, 1]})
        };
        let post = [true, true, true, false, false, true];
        let (f, all) = solve(json!({
            "nodes": [{"id": "1", "at": [0, 0, 3]}, {"id": "2", "at": [6, 0, 3]}, {"id": "3", "at": [6, 6, 3]}, {"id": "4", "at": [0, 6, 3]}],
            "supports": [{"node": "1", "fix": post}, {"node": "2", "fix": post}, {"node": "3", "fix": post}, {"node": "4", "fix": post}],
            "members": [side("b", "1", "2"), side("c", "2", "3"), side("d", "3", "4"), side("e", "4", "1")], "mesh": mesh,
            "slabs": [{"id": "s", "outline": [[0, 0, 3], [6, 0, 3], [6, 6, 3], [0, 6, 3]], "t": 0.18, "e": 24e6, "nu": 0.2}],
            "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -10]}]}],
            "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
        }))
        .unwrap();
        let rows = along(&f, &all[0][0], "b");
        let at = |x: f64| {
            rows.iter()
                .min_by(|a, b| (a.x - x).abs().total_cmp(&(b.x - x).abs()))
                .unwrap()
        };
        let (a, b) = (at(1.0), at(2.0));
        let sum: f64 = rows
            .windows(2)
            .filter(|w| w[0].x >= a.x && w[1].x <= b.x)
            .map(|w| 0.5 * (w[0].f[2] + w[1].f[2]) * (w[1].x - w[0].x))
            .sum();
        near(sum, b.f[4] - a.f[4], 0.01, "V = dM/dx");
    }
}

#[test]
fn a_column_through_a_slab_and_beams_that_cross() {
    // A column of two storeys drawn whole, without a node at the slab it goes
    // through; and one that ends 2 mm short of it, which is told.
    let model = |top: f64| {
        json!({
            "nodes": [{"id": "0", "at": [2, 2, 0]}, {"id": "1", "at": [2, 2, top]},
                      {"id": "a", "at": [0, 0, 3]}, {"id": "b", "at": [4, 0, 3]}, {"id": "c", "at": [4, 4, 3]}, {"id": "d", "at": [0, 4, 3]}],
            "supports": [{"node": "0", "fix": HELD}, {"node": "a", "fix": HELD}, {"node": "b", "fix": HELD},
                         {"node": "c", "fix": HELD}, {"node": "d", "fix": HELD}],
            "members": [beam("col", "0", "1")],
            "slabs": [{"id": "s", "outline": [[0, 0, 3], [4, 0, 3], [4, 4, 3], [0, 4, 3]], "t": 0.12, "e": 25e6, "nu": 0.2}],
            "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -10]}]}],
            "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
        })
    };
    let (f, all) = solve(model(6.0)).unwrap();
    assert!(
        all[0][0].reactions[0][2] > 50.0,
        "the column holds the slab"
    );
    assert!(f.warnings().is_empty(), "{:?}", f.warnings());
    let (f, _) = solve(model(2.998)).unwrap();
    assert_eq!(
        f.warnings().iter().map(|w| w.code).collect::<Vec<_>>(),
        ["bar-near-slab"]
    );
    let (f, _) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [4, 0, 0]}, {"id": "3", "at": [2, -2, 0]}, {"id": "4", "at": [2, 2, 0]}],
        "supports": [{"node": "1", "fix": HELD}, {"node": "2", "fix": HELD}, {"node": "3", "fix": HELD}, {"node": "4", "fix": HELD}],
        "members": [beam("x", "1", "2"), beam("y", "3", "4")], "cases": [],
        "analyses": one(json!([])),
    }))
    .unwrap();
    assert_eq!(
        f.warnings().iter().map(|w| w.code).collect::<Vec<_>>(),
        ["bars-cross"]
    );
}

#[test]
fn what_makes_no_sense_is_refused() {
    let load = |l: Value| bar(json!({"cases": [{"id": "q", "loads": [l]}]}), json!({}));
    for (want, model) in [
        (
            "load-place",
            load(
                json!({"type": "line", "member": "b", "dir": [0, 0, -1], "q": [10, 10], "from": 5.5, "to": 6}),
            ),
        ),
        (
            "load-place",
            load(json!({"type": "line", "member": "b", "dir": [0, 0, -1], "q": [0, 10], "to": 10})),
        ),
        (
            "load-direction",
            load(json!({"type": "line", "member": "b", "dir": [0, 0, -2], "q": [10, 10]})),
        ),
        (
            "load-direction",
            load(json!({"type": "line", "member": "b", "dir": [0, 0, 0], "q": [10, 10]})),
        ),
        (
            "words",
            load(
                json!({"type": "line", "member": "b", "dir": [0, 0, -1], "q": [10, 10], "form": 1}),
            ),
        ),
        (
            "number",
            load(json!({"type": "node", "node": "1", "f": [1e200, 0, 0, 0, 0, 0]})),
        ),
        ("words", bar(json!({}), json!({"releases": []}))),
        ("member-up", bar(json!({}), json!({"up": [1, 0, 0]}))),
        (
            "number",
            bar(
                json!({"nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [1e300, 0, 0]}]}),
                json!({}),
            ),
        ),
        (
            "support-twice",
            bar(
                json!({"supports": [{"node": "1", "fix": HELD}, {"node": "1", "fix": HELD}]}),
                json!({}),
            ),
        ),
        (
            "set-twice",
            bar(
                json!({"analyses": one(json!([{"id": "q", "factors": {"q": 1}}, {"id": "q", "factors": {"q": 2}}]))}),
                json!({}),
            ),
        ),
        (
            "analysis-twice",
            bar(json!({"analyses": [{"id": "a"}, {"id": "a"}]}), json!({})),
        ),
    ] {
        assert_eq!(refused(model.clone()), want, "{model}");
    }
    let slab = |outline: Value, holes: Value, hinged: Value| {
        bar(
            json!({"slabs": [{"id": "s", "outline": outline, "holes": holes, "hinged": hinged, "t": 0.1, "e": 25e6, "nu": 0.2}]}),
            json!({}),
        )
    };
    let square = json!([[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0]]);
    for (want, model) in [
        (
            "slab-crossed",
            slab(
                json!([[0, 0, 0], [4, 4, 0], [4, 0, 0], [0, 3, 0]]),
                json!([]),
                json!([]),
            ),
        ),
        (
            "slab-hole",
            slab(
                square.clone(),
                json!([[[3, 1, 0], [5, 1, 0], [5, 2, 0], [3, 2, 0]]]),
                json!([]),
            ),
        ),
        (
            "slab-hole",
            slab(
                square.clone(),
                json!([[[6, 1, 0], [7, 1, 0], [7, 2, 0], [6, 2, 0]]]),
                json!([]),
            ),
        ),
        ("slab-edge", slab(square, json!([]), json!([9]))),
    ] {
        assert_eq!(refused(model.clone()), want, "{model}");
    }
}

#[test]
fn a_deep_beam_with_less_stiffness_keeps_its_loads() {
    // 1 m deep, 2 m long, held, 100 kN at a quarter, with shear and 0.4 EI: by
    // the force method.
    let ei = 25e6 * 0.2 / 12.0 * 0.4;
    let ga = 1e7 * 0.2 / 1.2;
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [2, 0, 0]}],
        "supports": [{"node": "1", "fix": HELD}, {"node": "2", "fix": HELD}],
        "members": [{"id": "b", "kind": "beam", "i": "1", "j": "2", "e": 25e6, "g": 1e7, "a": 0.2, "az": 0.2 / 1.2,
            "iy": 0.2 / 12.0, "iz": 1e-3, "it": 1e-3}],
        "cases": [{"id": "q", "loads": [{"type": "point", "member": "b", "at": 0.5, "f": [0, 0, -100, 0, 0, 0]}]}],
        "analyses": [{"id": "a", "bending": {"beam": 0.4}, "sets": [{"id": "q", "factors": {"q": 1}}]}],
    }))
    .unwrap();
    // Cantilever from 1 with R and M at 2 closing the gap there.
    let (l, a, p) = (2.0_f64, 0.5_f64, 100.0_f64);
    let (d0, t0) = (
        p * a * a * (3.0 * l - a) / (6.0 * ei) + p * a / ga,
        p * a * a / (2.0 * ei),
    );
    let (f11, f12, f22) = (l.powi(3) / (3.0 * ei) + l / ga, l * l / (2.0 * ei), l / ei);
    let det = f11 * f22 - f12 * f12;
    let (r, m) = ((d0 * f22 - t0 * f12) / det, (t0 * f11 - d0 * f12) / det);
    let root = r * l + m - p * a;
    near(
        along(&f, &all[0][0], "b")[0].f[4],
        root,
        1e-6,
        "at the root",
    );
}

#[test]
fn shears_of_a_slab() {
    // 4 m between walls, 10 kN/m²: ν = 0, so a strip: qx = 20 - 10 x.
    let n = 8;
    let mut nodes = vec![json!({"id": "at", "at": [1, 1, 0]})];
    let mut supports = Vec::new();
    for (side, x) in [0.0, 4.0].into_iter().enumerate() {
        for k in 0..=n {
            nodes.push(json!({"id": format!("{side}{k}"), "at": [x, 2.0 * f64::from(k) / f64::from(n), 0]}));
            supports.push(
                json!({"node": format!("{side}{k}"), "fix": [true, true, true, true, false, true]}),
            );
        }
    }
    let (f, all) = solve(json!({"nodes": nodes, "supports": supports, "mesh": 0.25,
        "slabs": [{"id": "s", "outline": [[0, 0, 0], [4, 0, 0], [4, 2, 0], [0, 2, 0]], "t": 0.12, "e": 25e6, "nu": 0.0}],
        "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -10]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}]))}))
    .unwrap();
    let m = f
        .moments(&f.model.analyses[0], &all[0][0])
        .into_iter()
        .find(|r| r.1 == 0)
        .unwrap()
        .2;
    near(m[0], 15.0, 0.02, "mx");
    near(m[3], 10.0, 0.05, "qx");
}

#[test]
fn a_fine_cut_is_not_a_loose_structure() {
    let n = 400;
    let nodes: Vec<_> = (0..=n)
        .map(|k| json!({"id": k.to_string(), "at": [0.025 * f64::from(k), 0, 0]}))
        .collect();
    let bars: Vec<_> = (0..n)
        .map(|k| beam(&k.to_string(), &k.to_string(), &(k + 1).to_string()))
        .collect();
    let (f, all) = solve(json!({"nodes": nodes, "members": bars, "supports": [{"node": "0", "fix": HELD}],
        "cases": [{"id": "p", "loads": [{"type": "node", "node": n.to_string(), "f": [0, 0, -3, 0, 0, 0]}]}],
        "analyses": one(json!([{"id": "p", "factors": {"p": 1}}]))}))
    .unwrap();
    near(
        moved(&f, &all[0][0], &n.to_string())[2],
        -1000.0 / EI,
        1e-4,
        "PL³/3EI",
    );
    // A pin with a spring that is none.
    let pin = json!([
        [null, null, null, null, 1e-6, null],
        [null, null, null, null, null, null]
    ]);
    let mut soft = bar(json!({}), json!({"release": pin}));
    soft["supports"] = json!([{"node": "1", "fix": HELD}]);
    assert_eq!(refused(soft), "too-soft");
    // Three hinges in line, and a slab held along one edge that may turn.
    let hinge = json!([
        [null, null, null, null, 0.0, null],
        [null, null, null, null, 0.0, null]
    ]);
    let mut two = [beam("l", "1", "2"), beam("r", "2", "3")];
    two[0]["release"] = hinge.clone();
    two[1]["release"] = hinge;
    let e = solve(json!({"nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [3, 0, 0]}, {"id": "3", "at": [6, 0, 0]}],
        "supports": [{"node": "1", "fix": HELD}, {"node": "3", "fix": HELD}], "members": two, "cases": [],
        "analyses": one(json!([]))}))
    .err()
    .unwrap();
    assert_eq!((e.code, e.about.split(' ').next()), ("loose", Some("2")));
    let e = solve(json!({"nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [0, 2, 0]}],
        "supports": [{"node": "1", "fix": [true, true, true, false, false, true]}, {"node": "2", "fix": [true, true, true, false, false, true]}],
        "slabs": [{"id": "s", "outline": [[0, 0, 0], [3, 0, 0], [3, 2, 0], [0, 2, 0]], "t": 0.1, "e": 25e6, "nu": 0.2}],
        "cases": [], "analyses": one(json!([]))}))
    .err()
    .unwrap();
    assert_eq!((e.code, e.about.split(' ').next()), ("loose", Some("s")));
}

#[test]
fn a_guided_end_moves_by_itself() {
    // Held at 1, free to go down at 2 though its node is held: qL⁴/8EI.
    let slide = json!([
        [null, null, null, null, null, null],
        [null, null, 0.0, null, 0.0, null]
    ]);
    let (f, all) = solve(bar(json!({}), json!({"release": slide}))).unwrap();
    near(
        along(&f, &all[0][0], "b").last().unwrap().u[2],
        -10.0 * 625.0 / (8.0 * EI),
        1e-4,
        "the end",
    );
    // A couple at mid-span of a pinned beam: no movement there, ML²/(9√3·12)… at the quarter, ML²·3/(384)/EI·…
    let pin = json!([
        [null, null, null, null, 0.0, null],
        [null, null, null, null, 0.0, null]
    ]);
    let couple = json!([{"id": "q", "loads": [{"type": "point", "member": "b", "at": 2.5, "f": [0, 0, 0, 0, 40, 0]}]}]);
    let (f, all) = solve(bar(json!({"cases": couple}), json!({"release": pin}))).unwrap();
    let rows = along(&f, &all[0][0], "b");
    let at = |x: f64| {
        rows.iter()
            .min_by(|a, b| (a.x - x).abs().total_cmp(&(b.x - x).abs()))
            .unwrap()
            .u[2]
            .abs()
    };
    assert!(at(2.5) < 1e-9);
    // y = M x (L²/4 - x²) / (6 E I L) up to the middle.
    near(
        at(1.25),
        40.0 * 1.25 * (6.25 - 1.5625) / (6.0 * EI * 5.0),
        1e-3,
        "at a quarter",
    );
}

#[test]
fn the_modes_say_which_way_they_go() {
    let (f, _) = solve(table(true)).unwrap();
    let how = &f.model.analyses[0];
    let modes = f.periods(how, how.periods.as_ref().unwrap(), 12).unwrap();
    assert!(modes.len() >= 3 && modes.iter().all(|m| m.period > 0.0));
    // Alike in x and y: between the two, all of the mass goes each way.
    let sum = |d: usize| -> f64 { modes.iter().map(|m| m.mass[d]).sum() };
    near(sum(0), 1.0, 1e-6, "x");
    near(sum(1), 1.0, 1e-6, "y");
}

#[test]
fn a_floor_does_not_hold_the_bar_that_goes_past_it() {
    // A column of 6 m by a floor at 3 m that has no point on it, 0.5 of its
    // Euler load down and a couple at the top: the same with the floor there
    // and without it, in every order, with a full analysis or not.
    let ei = 25e6 * 0.4 * 0.008 / 12.0;
    let euler = std::f64::consts::PI.powi(2) * ei / 144.0;
    let run = |floor: bool, seconds: &[&str]| {
        let mut m = table(true);
        m["nodes"].as_array_mut().unwrap().extend([
            json!({"id": "a", "at": [10, 0, 0]}),
            json!({"id": "b", "at": [10, 0, 6]}),
        ]);
        m["supports"]
            .as_array_mut()
            .unwrap()
            .push(json!({"node": "a", "fix": HELD}));
        m["members"].as_array_mut().unwrap().push(json!({"id": "tall", "kind": "column", "i": "a", "j": "b",
            "up": [0, 1, 0], "e": 25e6, "g": 1e7, "a": 0.08, "iy": 0.4 * 0.008 / 12.0, "iz": 0.2 * 0.064 / 12.0, "it": 1e-3}));
        m["cases"] = json!([{"id": "p", "loads": [{"type": "node", "node": "b", "f": [0, 5, -0.5 * euler, 0, 0, 0]}]}]);
        if !floor {
            m["floors"] = json!([]);
        }
        let sets = json!([{"id": "u", "factors": {"p": 1}}]);
        m["analyses"] = seconds
            .iter()
            .map(|s| json!({"id": s, "second": s, "sets": sets}))
            .collect();
        let (f, all) = solve(m).unwrap();
        all.iter()
            .map(|s| moved(&f, &s[0], "b")[1])
            .collect::<Vec<_>>()
    };
    let (with, without) = (run(true, &["no", "full"]), run(false, &["no", "full"]));
    let alone = run(true, &["no"]);
    near(alone[0], 5.0 * 216.0 / (3.0 * ei), 1e-9, "first order");
    near(with[0], alone[0], 1e-9, "first order, beside a full one");
    near(with[1], without[1], 1e-9, "full");
    let k = (0.5 * euler / ei).sqrt();
    near(
        with[1],
        5.0 / (0.5 * euler) * ((6.0 * k).tan() / k - 6.0),
        1e-3,
        "full, exact",
    );
}

#[test]
fn a_held_floor_with_a_resting_edge() {
    // A rigid floor on four columns with a slab that rests on one side; one
    // node held across by a support, or by a spring as stiff as one.
    let run = |hold: Value| {
        let mut m = table(true);
        m["supports"].as_array_mut().unwrap().push(hold);
        for (k, (a, b)) in [("t0", "t1"), ("t1", "t2"), ("t2", "t3"), ("t3", "t0")]
            .into_iter()
            .enumerate()
        {
            m["members"]
                .as_array_mut()
                .unwrap()
                .push(beam(&format!("b{k}"), a, b));
        }
        m["slabs"] = json!([{"id": "s", "outline": [[0, 0, 3], [6, 0, 3], [6, 4, 3], [0, 4, 3]], "t": 0.1, "e": 25e6,
            "nu": 0.2, "hinged": [1]}]);
        let (f, all) = solve(m).unwrap();
        balanced(&f, &all[0][0]);
        all[0][0].reactions[4][0]
    };
    let hard = run(json!({"node": "t1", "fix": [true, false, false, false, false, false]}));
    let soft = run(json!({"node": "t1", "spring": [1e10, 0, 0, 0, 0, 0]}));
    assert!(hard < -1.0);
    near(hard, soft, 1e-4, "held or by a spring");
}

#[test]
fn a_slab_that_rests_on_nothing_that_turns() {
    // Four edges marked as resting, held on three sides against moving down
    // alone, the fourth free: as if none were marked. Two slabs that meet
    // resting over a line of supports: each turns by itself there.
    let slab = |id: &str, x: f64, hinged: Value| {
        json!({"id": id, "outline": [[x, 0, 0], [x + 4.0, 0, 0], [x + 4.0, 4, 0], [x, 4, 0]], "t": 0.12, "e": 25e6,
            "nu": 0.0, "hinged": hinged})
    };
    let run = |slabs: Vec<Value>, lines: &[f64]| {
        let mut nodes = Vec::new();
        let mut supports = Vec::new();
        for (i, x) in lines.iter().enumerate() {
            for k in 0..=8 {
                nodes.push(json!({"id": format!("{i}-{k}"), "at": [x, 0.5 * f64::from(k), 0]}));
                supports.push(json!({"node": format!("{i}-{k}"), "fix": [true, true, true, false, false, false]}));
            }
        }
        let loads: Vec<_> = slabs
            .iter()
            .map(|s| json!({"type": "area", "slab": s["id"], "q": [0, 0, -10]}))
            .collect();
        solve(
            json!({"nodes": nodes, "supports": supports, "slabs": slabs, "mesh": 0.5,
            "cases": [{"id": "q", "loads": loads}], "analyses": one(json!([{"id": "q", "factors": {"q": 1}}]))}),
        )
    };
    let deep = |r: &(Frame, Vec<Vec<Solved>>)| {
        r.1[0][0]
            .u
            .iter()
            .skip(2)
            .step_by(6)
            .copied()
            .fold(0.0, f64::min)
    };
    let plain = run(vec![slab("a", 0.0, json!([]))], &[0.0, 4.0]).unwrap();
    let marked = run(vec![slab("a", 0.0, json!([0, 1, 2, 3]))], &[0.0, 4.0]).unwrap();
    near(deep(&marked), deep(&plain), 1e-9, "marked or not");
    let two = run(
        vec![slab("a", 0.0, json!([1])), slab("b", 4.0, json!([3]))],
        &[0.0, 4.0, 8.0],
    )
    .unwrap();
    balanced(&two.0, &two.1[0][0]);
    near(deep(&two), deep(&plain), 0.02, "each by itself");
}

/// Loads on a part of a slab, whatever its cut: the same slab with the same
/// load given whole, in quarters, in strips and at points.
#[test]
fn loads_on_a_part_of_a_slab() {
    let slab = |loads: Value| {
        solve(json!({
            "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [4, 0, 0]},
                {"id": "3", "at": [4, 6, 0]}, {"id": "4", "at": [0, 6, 0]}],
            "supports": [{"node": "1", "fix": [true, true, true, true, true, true]},
                {"node": "2", "fix": [true, true, true, true, true, true]},
                {"node": "3", "fix": [true, true, true, true, true, true]},
                {"node": "4", "fix": [true, true, true, true, true, true]}],
            "members": [beam("a", "1", "2"), beam("b", "2", "3"), beam("c", "3", "4"),
                beam("d", "4", "1")],
            "slabs": [
                {"id": "s", "outline": [[0, 0, 0], [4, 0, 0], [4, 3, 0], [0, 3, 0]],
                    "t": 0.12, "e": 25e6, "nu": 0.2},
                {"id": "t", "outline": [[0, 3, 0], [4, 3, 0], [4, 6, 0], [0, 6, 0]],
                    "t": 0.12, "e": 25e6, "nu": 0.2}],
            "mesh": 0.37,
            "cases": [{"id": "q", "loads": loads}],
            "analyses": one(json!([{"id": "q", "factors": {"q": 1.0}}]))}))
    };
    let of = |loads: Value| {
        let (f, s) = slab(loads).expect("solved");
        balanced(&f, &s[0][0]);
        (
            s[0][0].applied,
            s[0][0].u.iter().fold(0.0_f64, |a, v| a.min(*v)),
        )
    };
    let both = json!(["s", "t"]);
    let (whole, deep) = of(json!([{"type": "area", "slab": "s", "q": [0, 0, -5]},
        {"type": "area", "slab": "t", "q": [0, 0, -5]}]));
    near(whole[2], -120.0, 1e-9, "the whole load");
    // An outline with a notch and what fills it: the same.
    let (parts, same) = of(json!([
        {"type": "patch", "slabs": both, "q": [0, 0, -5],
            "outline": [[0, 0], [4, 0], [4, 6], [2.5, 6], [2.5, 1.3], [1.1, 1.3], [1.1, 6], [0, 6]]},
        {"type": "patch", "slabs": both, "q": [0, 0, -5],
            "outline": [[1.1, 1.3], [1.1, 6], [2.5, 6], [2.5, 1.3]]}]));
    for d in 0..6 {
        assert!(
            (parts[d] - whole[d]).abs() < 1e-6,
            "{d}: {parts:?} {whole:?}"
        );
    }
    near(same, deep, 2e-2, "the deepest point");
    // A strip that grows, with a couple, over both and along their edge.
    let (strip, _) = of(json!([{"type": "strip", "slabs": both, "from": [1.0, 0.5],
        "to": [1.0, 5.5], "f": [[0, 0, -2, 0, 1, 0], [0, 0, -6, 0, 1, 0]]}]));
    near(strip[2], -20.0, 1e-9, "a strip");
    // About x: the sum of y·fz; about y: that of -x·fz, and the couple.
    near(
        strip[3],
        -20.0 * 0.5 - (2.0 * 12.5 + 4.0 * 25.0 / 3.0),
        1e-9,
        "its place",
    );
    near(strip[4], 20.0 + 5.0, 1e-9, "its couple");
    let (edge, _) = of(
        json!([{"type": "strip", "slabs": both, "from": [0, 3], "to": [4, 3],
        "f": [[0, 0, -3, 0, 0, 0], [0, 0, -3, 0, 0, 0]]}]),
    );
    near(edge[2], -12.0, 1e-9, "a strip on the edge of two");
    let (spot, _) = of(json!([{"type": "spot", "slabs": both, "at": [1.7, 4.2],
        "f": [0, 0, -12, 0, 0, 0]}]));
    near(spot[2], -12.0, 1e-9, "a point");
    near(spot[3], -12.0 * 4.2, 1e-9, "its place");
    for off in [
        json!([{"type": "strip", "slabs": ["s"], "from": [1, 1], "to": [1, 4],
            "f": [[0, 0, -3, 0, 0, 0], [0, 0, -3, 0, 0, 0]]}]),
        json!([{"type": "patch", "slabs": ["s"], "q": [0, 0, -5],
            "outline": [[1, 1], [2, 1], [2, 4], [1, 4]]}]),
        json!([{"type": "spot", "slabs": ["s"], "at": [1, 4], "f": [0, 0, -3, 0, 0, 0]}]),
    ] {
        assert_eq!(slab(off).err().expect("refused").code, "load-off-slab");
    }
    assert_eq!(
        slab(json!([{"type": "spot", "slabs": ["z"], "at": [1, 4], "f": [0, 0, -3, 0, 0, 0]}]))
            .err()
            .expect("refused")
            .code,
        "load-slab"
    );
}

/// Two floors, one on the other, of a column alone: the second is laid level
/// on the first, already down.
#[test]
fn a_column_built_floor_by_floor() {
    let column = |id: &str, i: &str, j: &str, stage: u32| {
        json!({"id": id, "kind": "column", "i": i, "j": j, "up": [0, 1, 0], "e": 25e6, "g": 1e7,
            "a": 0.06, "iy": 2e-4, "iz": 4.5e-4, "it": 1e-3, "stage": stage})
    };
    let sets = |staged: bool| json!([{"id": "g", "factors": {"g": 1}, "staged": staged}]);
    let model = |staged: bool| {
        json!({
            "nodes": [{"id": "0", "at": [0, 0, 0]}, {"id": "1", "at": [0, 0, 3]},
                      {"id": "2", "at": [0, 0, 6]}],
            "supports": [{"node": "0", "fix": [true, true, true, true, true, true]}],
            "members": [column("a", "0", "1", 1), column("b", "1", "2", 2)],
            "cases": [{"id": "g", "loads": [
                {"type": "node", "node": "1", "f": [0, 0, -300, 0, 0, 0]},
                {"type": "node", "node": "2", "f": [0, 0, -200, 0, 0, 0]}]}],
            "analyses": one(sets(staged)),
        })
    };
    let k = 3.0 / (25e6 * 0.06);
    let (f, all) = solve(model(true)).unwrap();
    let s = &all[0][0];
    balanced(&f, s);
    near(moved(&f, s, "1")[2], -500.0 * k, 1e-9, "first floor");
    near(moved(&f, s, "2")[2], -400.0 * k, 1e-9, "second floor");
    near(along(&f, s, "a")[0].f[0], -500.0, 1e-9, "below");
    near(along(&f, s, "b")[0].f[0], -200.0, 1e-9, "above");
    let (f, all) = solve(model(false)).unwrap();
    near(moved(&f, &all[0][0], "2")[2], -700.0 * k, 1e-9, "at once");
}

/// A frame of two floors with slabs, on columns that shorten unlike: built
/// floor by floor it is the first floor alone under its loads and, over it,
/// the whole under those of the second.
#[test]
fn a_frame_built_floor_by_floor() {
    let at = [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]];
    // What each of two models has: up to `floors`, the loads of `on`.
    let model = |floors: u32, on: &[u32], staged: bool| {
        let mut nodes = vec![];
        let mut supports = vec![];
        let (mut members, mut slabs) = (vec![], vec![]);
        let mut loads = vec![];
        for (n, p) in at.iter().enumerate() {
            for z in 0..=floors {
                nodes.push(json!({"id": format!("{n}.{z}"), "at": [p[0], p[1], 3.0 * z as f64]}));
            }
            supports.push(json!({"node": format!("{n}.0"),
                "fix": [true, true, true, true, true, true]}));
        }
        for z in 1..=floors {
            for n in 0..4 {
                let a = if n == 0 { 0.02 } else { 0.12 };
                let id = format!("c{n}.{z}");
                members.push(
                    json!({"id": id, "kind": "column", "i": format!("{n}.{}", z - 1),
                    "j": format!("{n}.{z}"), "up": [0, 1, 0], "e": 25e6, "g": 1e7, "a": a,
                    "iy": 4e-4, "iz": 9e-4, "it": 1e-3, "stage": z}),
                );
                let id = format!("b{n}.{z}");
                let mut b = beam(&id, &format!("{n}.{z}"), &format!("{}.{z}", (n + 1) % 4));
                b["stage"] = json!(z);
                members.push(b);
                if on.contains(&z) {
                    loads.push(json!({"type": "line", "member": id, "dir": [0, 0, -1],
                        "q": [9, 9]}));
                }
                // Of nothing too: the places along the bar are the same.
                let p = if on.contains(&z) { -20.0 } else { 0.0 };
                loads.push(json!({"type": "point", "member": id, "at": 1.1,
                    "f": [0, 0, p, 0, 0, 0]}));
            }
            let ring: Vec<_> = at
                .iter()
                .map(|p| json!([p[0], p[1], 3.0 * z as f64]))
                .collect();
            slabs.push(
                json!({"id": format!("s{z}"), "outline": ring, "t": 0.12, "e": 25e6,
                "nu": 0.2, "stage": z}),
            );
            if on.contains(&z) {
                loads.push(json!({"type": "area", "slab": format!("s{z}"), "q": [0, 0, -6]}));
            }
        }
        json!({"nodes": nodes, "supports": supports, "members": members, "slabs": slabs,
            "cases": [{"id": "g", "loads": loads}],
            "analyses": one(json!([{"id": "g", "factors": {"g": 1}, "staged": staged}]))})
    };
    let (f, both) = solve(model(2, &[1, 2], true)).unwrap();
    let (low, first) = solve(model(1, &[1], false)).unwrap();
    let (high, second) = solve(model(2, &[2], false)).unwrap();
    let (both, first, second) = (&both[0][0], &first[0][0], &second[0][0]);
    balanced(&f, both);
    for id in ["b0.1", "b3.1", "c0.1", "b0.2", "c0.2", "c1.2"] {
        let got = along(&f, both, id);
        let more = along(&high, second, id);
        let less = if id.ends_with(".1") {
            along(&low, first, id)
        } else {
            vec![]
        };
        for (i, g) in got.iter().enumerate() {
            for d in 0..6 {
                let want = more[i].f[d] + less.get(i).map_or(0.0, |s| s.f[d]);
                assert!(
                    (g.f[d] - want).abs() < 1e-6,
                    "{id} {i} {d}: {} for {want}",
                    g.f[d]
                );
            }
            for d in 0..3 {
                let want = more[i].u[d] + less.get(i).map_or(0.0, |s| s.u[d]);
                assert!(
                    (g.u[d] - want).abs() < 1e-9,
                    "{id} {i} u{d}: {} for {want}",
                    g.u[d]
                );
            }
        }
    }
    let of = |f: &Frame, s: &Solved, slab: usize| -> Vec<[f64; 8]> {
        let rows = f.moments(&f.model.analyses[0], s);
        rows.into_iter()
            .filter(|r| r.0 == slab)
            .map(|r| r.2)
            .collect()
    };
    let (a, b, c) = (of(&f, both, 0), of(&low, first, 0), of(&high, second, 0));
    let near = |g: f64, w: f64| assert!((g - w).abs() < 1e-6, "slab: {g} for {w}");
    for i in 0..a.len() {
        (0..8).for_each(|d| near(a[i][d], b[i][d] + c[i][d]));
    }
    for (g, w) in of(&f, both, 1).iter().zip(of(&high, second, 1)) {
        (0..8).for_each(|d| near(g[d], w[d]));
    }
}

/// What a stage cannot stand on is said; loads of no piece have no stage.
#[test]
fn what_cannot_be_built_floor_by_floor() {
    let hung = json!({
        "nodes": [{"id": "0", "at": [0, 0, 0]}, {"id": "1", "at": [0, 0, 6]},
                  {"id": "2", "at": [2, 0, 6]}, {"id": "3", "at": [2, 0, 3]}],
        "supports": [{"node": "0", "fix": [true, true, true, true, true, true]}],
        "members": [{"id": "c", "kind": "column", "i": "0", "j": "1", "up": [0, 1, 0], "e": 25e6,
                "g": 1e7, "a": 0.1, "iy": 1e-3, "iz": 1e-3, "it": 1e-3, "stage": 2},
            {"id": "b", "kind": "beam", "i": "1", "j": "2", "e": 25e6, "g": 1e7, "a": 0.1,
                "iy": 1e-3, "iz": 1e-3, "it": 1e-3, "stage": 2},
            {"id": "h", "kind": "column", "i": "3", "j": "2", "up": [0, 1, 0], "e": 25e6,
                "g": 1e7, "a": 0.1, "iy": 1e-3, "iz": 1e-3, "it": 1e-3, "stage": 1}],
        "cases": [{"id": "g", "loads": [{"type": "node", "node": "3", "f": [0, 0, -5, 0, 0, 0]}]}],
        "analyses": one(json!([{"id": "g", "factors": {"g": 1}, "staged": true}])),
    });
    assert_eq!(refused(hung.clone()), "staged-loose");
    let mut second = hung.clone();
    second["analyses"][0]["second"] = json!("global");
    assert_eq!(refused(second), "staged-second");
    let mut heat = hung;
    heat["cases"][0]["loads"] = json!([{"type": "strain", "member": "c", "axial": 1e-4}]);
    assert_eq!(refused(heat), "staged-load");
}

/// What a stiff slab on one side hands a beam at its points comes to it all
/// along: its forces run on from one to the next, those at its ends are what
/// holds it.
#[test]
fn the_moments_of_a_beam_under_a_slab_run_on() {
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [5, 0, 0]},
                  {"id": "3", "at": [5, 4, 0]}, {"id": "4", "at": [0, 4, 0]}],
        "supports": [{"node": "1", "fix": HELD}, {"node": "2", "fix": HELD},
                     {"node": "3", "fix": HELD}, {"node": "4", "fix": HELD}],
        "members": [beam("a", "1", "2"), beam("b", "2", "3"), beam("c", "3", "4"), beam("d", "4", "1")],
        "mesh": 0.5,
        "slabs": [{"id": "s", "outline": [[0, 0, 0], [5, 0, 0], [5, 4, 0], [0, 4, 0]], "t": 0.15, "e": 25e6, "nu": 0.2}],
        "cases": [{"id": "q", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -10]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    let rows = along(&f, &all[0][0], "a");
    let mut met = 0;
    for w in rows.windows(2).filter(|w| w[1].x - w[0].x < 1e-9) {
        met += 1;
        for d in [0, 3, 4, 5] {
            assert!(
                (w[0].f[d] - w[1].f[d]).abs() < 1e-9,
                "{} {d}: {w:?}",
                w[0].x
            );
        }
    }
    assert!(met > 5, "{met}");
    let ends = &all[0][0].ends;
    near(rows[0].f[4], ends[0][4], 1e-9, "at its start");
    near(rows[0].f[3], -ends[0][3], 1e-9, "twist at its start");
}

/// The beam VS1 of P. S. Bastos, *Vigas de Concreto Armado* (Unesp Bauru),
/// 19.5 and 19.6, which he solved in Ftool: 19 × 60, two spans, the outer
/// columns (19 and 30 cm deep, 3 m up and down) as what they are, bars whose
/// far ends turn. Moments in kN·cm in the book: 13.538 on the middle column,
/// 2.843 on the outer one, 6.700 in the second span.
#[test]
fn a_continuous_beam_of_bastos() {
    let e = 3221.0e4;
    let section = |b: f64, h: f64| {
        json!({"e": e, "g": e / 2.4, "a": b * h, "iy": b * h.powi(3) / 12.0,
            "iz": h * b.powi(3) / 12.0, "it": 1e-4})
    };
    let bar = |id: &str, kind: &str, i: &str, j: &str, s: Value| {
        let mut b = json!({"id": id, "kind": kind, "i": i, "j": j});
        if kind == "column" {
            b["up"] = json!([1, 0, 0]);
        }
        let own = s.as_object().expect("a section").clone();
        b.as_object_mut().expect("a bar").extend(own);
        b
    };
    let pin = |n: &str| json!({"node": n, "fix": [true, true, true, true, false, true]});
    let load = |m: &str| {
        json!({"type": "line", "member": m, "dir": [0, 0, -1],
        "q": [22.62, 22.62]})
    };
    let (f, all) = solve(json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [7.19, 0, 0]},
                  {"id": "3", "at": [14.325, 0, 0]}, {"id": "1a", "at": [0, 0, 3]},
                  {"id": "1b", "at": [0, 0, -3]}, {"id": "3a", "at": [14.325, 0, 3]},
                  {"id": "3b", "at": [14.325, 0, -3]}],
        "supports": [pin("1"), pin("2"), pin("3"), pin("1a"), pin("1b"), pin("3a"), pin("3b")],
        "members": [bar("a", "beam", "1", "2", section(0.19, 0.60)),
            bar("b", "beam", "2", "3", section(0.19, 0.60)),
            bar("p1", "column", "1b", "1", section(0.19, 0.19)),
            bar("p1a", "column", "1", "1a", section(0.19, 0.19)),
            bar("p3", "column", "3b", "3", section(0.19, 0.30)),
            bar("p3a", "column", "3", "3a", section(0.19, 0.30))],
        "cases": [{"id": "q", "loads": [load("a"), load("b")]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    let (one, two) = (along(&f, &all[0][0], "a"), along(&f, &all[0][0], "b"));
    near(two[0].f[4], -135.38, 1e-3, "on the middle column");
    near(two.last().unwrap().f[4], -28.43, 1e-3, "on the outer one");
    let most = |r: &[Station]| r.iter().map(|s| s.f[4]).fold(0.0, f64::max);
    near(most(&two), 67.00, 3e-3, "in the second span");
    near(
        one.last().unwrap().f[4],
        -135.38,
        1e-3,
        "from the other side",
    );
    // The column takes half of it up and half down (Figure 81).
    let column = along(&f, &all[0][0], "p3");
    near(
        column.last().unwrap().f[4].abs(),
        14.22,
        1e-3,
        "in the column",
    );
}

/// Its second beam, VS2, 20.5 to 20.7: 14 × 70 on columns 19 and 35 cm deep,
/// 2,95 m down and 3 m up. In the book 20.711 kN·cm on the middle column and
/// 10.287 in the second span.
#[test]
fn another_continuous_beam_of_bastos() {
    let ei = 3221.0e4 * 0.14 * 0.7f64.powi(3) / 12.0;
    let (l1, l2, q) = (7.15, 7.07, 35.32);
    // The springs he worked out, in kN·cm on a radian.
    let model = json!({
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [l1, 0, 0]},
                  {"id": "3", "at": [l1 + l2, 0, 0]}],
        "supports": [
            {"node": "1", "fix": [true, true, true, true, false, true],
             "spring": [0, 0, 0, 0, 11140.36, 0]},
            {"node": "2", "fix": [true, true, true, true, false, true]},
            {"node": "3", "fix": [true, true, true, true, false, true],
             "spring": [0, 0, 0, 0, 32496.61, 0]}],
        "members": [
            {"id": "a", "kind": "beam", "i": "1", "j": "2", "e": 3221.0e4, "g": 1e7,
             "a": 0.098, "iy": ei / 3221.0e4, "iz": 1e-3, "it": 1e-3},
            {"id": "b", "kind": "beam", "i": "2", "j": "3", "e": 3221.0e4, "g": 1e7,
             "a": 0.098, "iy": ei / 3221.0e4, "iz": 1e-3, "it": 1e-3}],
        "cases": [{"id": "q", "loads": [
            {"type": "line", "member": "a", "dir": [0, 0, -1], "q": [q, q]},
            {"type": "line", "member": "b", "dir": [0, 0, -1], "q": [q, q]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    });
    let (f, all) = solve(model).unwrap();
    let two = along(&f, &all[0][0], "b");
    near(two[0].f[4], -207.11, 1e-3, "on the middle column");
    let most = two.iter().map(|s| s.f[4]).fold(0.0, f64::max);
    near(most, 102.87, 5e-3, "in the second span");
}

/// A bar of a grid: its nodes, what it is of and what is on it, kN/m.
type GridBar = (usize, usize, [f64; 2], f64);

/// A grid of beams as the books have them, in cm and kN: nodes in plan, what
/// holds each (z; the springs of its turns), bars, forces on nodes.
fn grid(
    e: f64,
    g: f64,
    nodes: &[[f64; 2]],
    held: &[(usize, bool, [f64; 2])],
    bars: &[GridBar],
    forces: &[(usize, f64)],
) -> (Frame, Vec<Vec<Solved>>) {
    let supports: Vec<Value> = (1..=nodes.len())
        .map(|n| {
            let own = held.iter().find(|h| h.0 == n);
            let (z, k) = own.map_or((false, [0.0; 2]), |h| (h.1, h.2));
            // In metres: kN·cm on a radian to kN·m.
            let spring = |v: f64| if v.is_finite() { v / 100.0 } else { 0.0 };
            json!({"node": n.to_string(),
                "fix": [true, true, z, k[0].is_infinite(), k[1].is_infinite(), true],
                "spring": [0, 0, 0, spring(k[0]), spring(k[1]), 0]})
        })
        .collect();
    let mut members = vec![];
    let mut loads = vec![];
    for (n, (i, j, s, q)) in bars.iter().enumerate() {
        let id = (n + 1).to_string();
        members.push(
            json!({"id": id, "kind": "beam", "i": i.to_string(), "j": j.to_string(),
            "e": e * 1e4, "g": g * 1e4, "a": 0.1, "iy": s[0] * 1e-8, "iz": 1e-3,
            "it": s[1] * 1e-8}),
        );
        loads.push(json!({"type": "line", "member": id, "dir": [0, 0, -1],
            "q": [q * 100.0, q * 100.0]}));
    }
    for (n, f) in forces {
        loads.push(json!({"type": "node", "node": n.to_string(), "f": [0, 0, -f, 0, 0, 0]}));
    }
    let at: Vec<Value> = nodes
        .iter()
        .enumerate()
        .map(|(n, p)| json!({"id": (n + 1).to_string(), "at": [p[0] / 100.0, p[1] / 100.0, 0]}))
        .collect();
    solve(
        json!({"nodes": at, "supports": supports, "members": members,
        "cases": [{"id": "q", "loads": loads}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}]))}),
    )
    .unwrap()
}

/// The grid of example 1 of P. S. Bastos, *Torção em Vigas de Concreto
/// Armado*, annex B2, solved in GPLAN4: a beam held at one end that another,
/// cantilevered from its tip, twists.
#[test]
fn a_twisted_cantilever_of_bastos() {
    let (f, all) = grid(
        2415.0,
        1006.3,
        &[[165.0, 0.0], [0.0, 95.0], [165.0, 95.0]],
        &[(2, true, [f64::INFINITY; 2])],
        &[
            (1, 3, [208333.0, 100.0], 0.025),
            (2, 3, [364583.0, 405169.0], 0.04375),
        ],
        &[(1, 50.0)],
    );
    let s = &all[0][0];
    let (one, two) = (along(&f, s, "1"), along(&f, s, "2"));
    near(one.last().unwrap().f[4], -48.62803, 1e-4, "at the joint");
    near(two[0].f[4], -92.37424, 1e-4, "at the root");
    near(two[0].f[3].abs(), 48.62807, 1e-4, "torsion");
    near(two[0].f[2], 59.594, 1e-4, "shear");
    near(
        moved(&f, s, "1")[2],
        -0.3095357e-2,
        2e-3,
        "the tip goes down",
    );
    near(
        moved(&f, s, "3")[2],
        -0.0936757e-2,
        2e-3,
        "the joint goes down",
    );
}

/// The grid of example 3 of the same, annex B4: a floor of nineteen bars on
/// columns taken as springs, with a balcony beam in two that twists.
#[test]
fn a_floor_of_beams_of_bastos() {
    let p1 = [342000.0, 100.0];
    let p2 = [543083.0, 100.0];
    let p3 = [342000.0, 109470.0];
    let p4 = [144281.0, 100.0];
    let x = [0.0, 359.5, 719.0, 1078.5, 1438.0];
    let mut nodes: Vec<[f64; 2]> = x.iter().map(|x| [*x, 0.0]).collect();
    nodes.extend(x.iter().map(|x| [*x, 523.0]));
    nodes.extend([
        [1438.0, 807.0],
        [1243.5, 926.5],
        [0.0, 1046.0],
        [359.5, 1046.0],
        [719.0, 1046.0],
        [1049.0, 1046.0],
    ]);
    let (a, b, c) = (2043418.0, 3226568.0, 8043840.0);
    let held = [
        (1, true, [a, a]),
        (5, true, [a, a]),
        (6, true, [0.0, b]),
        (10, true, [0.0, b]),
        (3, true, [c, 0.0]),
        (15, true, [c, 0.0]),
        (13, true, [a, a]),
        (8, true, [0.0, 0.0]),
        (16, true, [0.0, 0.0]),
    ];
    let bars = [
        (1, 2, p1, 0.2504),
        (2, 3, p1, 0.2504),
        (3, 4, p1, 0.2504),
        (4, 5, p1, 0.2504),
        (6, 7, p2, 0.4003),
        (7, 8, p2, 0.4003),
        (8, 9, p2, 0.4003),
        (9, 10, p2, 0.4003),
        (13, 14, p1, 0.2504),
        (14, 15, p1, 0.2504),
        (15, 16, p1, 0.2504),
        (16, 12, p3, 0.2372),
        (12, 11, p3, 0.2009),
        (11, 10, p3, 0.1217),
        (10, 5, p1, 0.1217),
        (1, 6, p4, 0.1194),
        (6, 13, p4, 0.1194),
        (3, 8, p4, 0.1357),
        (8, 15, p4, 0.1357),
    ];
    let (f, all) = grid(3528.0, 1470.0, &nodes, &held, &bars, &[]);
    let s = &all[0][0];
    // At the start and at the end of each: bending and twist, kN·cm.
    for (id, first, last, twist) in [
        ("1", -2517.474, 7461.077, 0.0),
        ("2", 7461.076, -14922.130, 0.0),
        ("5", -4049.563, 12058.500, 0.0),
        ("6", 12058.500, -23568.300, 0.0),
        ("8", 11509.900, -5146.579, 0.0),
        ("10", 9309.856, -10600.700, 0.0),
        ("12", -2631.553, 5791.522, 1615.580),
        ("14", 2842.176, -12300.030, 1539.775),
        ("16", -936.837, -3614.002, 0.0),
        ("19", -3597.524, -2084.080, 0.0),
    ] {
        let rows = along(&f, s, id);
        let (one, two) = (&rows[0], rows.last().unwrap());
        near(one.f[4] * 100.0, first, 3e-3, id);
        near(two.f[4] * 100.0, last, 3e-3, id);
        if twist > 0.0 {
            near(one.f[3].abs() * 100.0, twist, 3e-3, id);
        }
    }
    for (n, down) in [("2", 0.2551578), ("9", 0.2427865), ("11", 0.5397304)] {
        near(moved(&f, s, n)[2], -down / 100.0, 3e-3, n);
    }
    let whole: f64 = s.reactions.iter().map(|r| r[2]).sum();
    near(whole, 1663.431, 1e-4, "all of it");
}

/// A slab that swells: free, it grows and feels nothing; held all round, it is
/// pressed by Etε/(1 - ν) each way.
#[test]
fn a_slab_that_swells() {
    let corners = [[0.0, 0.0], [4.0, 0.0], [4.0, 3.0], [0.0, 3.0]];
    let run = |held: bool| {
        let nodes: Vec<Value> = corners
            .iter()
            .enumerate()
            .map(|(n, p)| json!({"id": n.to_string(), "at": [p[0], p[1], 0]}))
            .collect();
        let mut supports = vec![
            json!({"node": "0", "fix": HELD}),
            json!({"node": "1", "fix": [held, true, true, true, true, true]}),
            json!({"node": "2", "fix": [held, held, true, true, true, true]}),
            json!({"node": "3", "fix": [true, held, true, true, true, true]}),
        ];
        if !held {
            supports[0] = json!({"node": "0", "fix": [true, true, true, true, true, true]});
        }
        // One piece a side: the corners are all the points there are.
        solve(json!({"nodes": nodes, "supports": supports, "mesh": 9.0,
            "slabs": [{"id": "s", "t": 0.1, "e": 25e6, "nu": 0.2,
                "outline": corners.iter().map(|p| json!([p[0], p[1], 0])).collect::<Vec<_>>()}],
            "cases": [{"id": "t", "loads": [{"type": "swell", "slab": "s", "strain": 1e-4}]}],
            "analyses": one(json!([{"id": "t", "factors": {"t": 2}}]))}))
        .unwrap()
    };
    let (f, all) = run(true);
    let pressed = -25e6 * 0.1 * 2e-4 / 0.8;
    for (_, _, m) in f.moments(&f.model.analyses[0], &all[0][0]) {
        near(m[5], pressed, 1e-9, "nx");
        near(m[6], pressed, 1e-9, "ny");
    }
    balanced_by_itself(&f, &all[0][0]);
    let (f, all) = run(false);
    near(moved(&f, &all[0][0], "2")[0], 8e-4, 1e-9, "longer");
    near(moved(&f, &all[0][0], "2")[1], 6e-4, 1e-9, "wider");
    for (_, _, m) in f.moments(&f.model.analyses[0], &all[0][0]) {
        assert!(m[5].abs() < 1e-6 && m[6].abs() < 1e-6, "{m:?}");
    }
}

/// Supports that cancel one another, nothing being put on.
fn balanced_by_itself(f: &Frame, s: &Solved) {
    let size: f64 = s.reactions.iter().flatten().map(|v| v.abs()).sum();
    assert!(size > 1.0);
    assert!(f.reacted(s).iter().all(|v| v.abs() < 1e-9 * size));
}

/// A slab on the ground: 1/8·P/√(k·D) under a force far from its edges
/// (Timoshenko, § 57), and q/k under a load all over.
#[test]
fn a_slab_on_the_ground() {
    let (a, t, e, nu, k) = (12.0, 0.25, 25e6, 0.2, 40e3);
    let d = e * f64::powi(t, 3) / 12.0 / (1.0 - nu * nu);
    let (f, all) = solve(json!({
        "nodes": [{"id": "mid", "at": [a / 2.0, a / 2.0, 0]}, {"id": "p", "at": [0, 0, 0]},
                  {"id": "q", "at": [a, 0, 0]}],
        "supports": [{"node": "p", "fix": [true, true, false, false, false, false]},
                     {"node": "q", "fix": [false, true, false, false, false, false]}],
        "mesh": 0.3,
        "slabs": [{"id": "s", "outline": [[0, 0, 0], [a, 0, 0], [a, a, 0], [0, a, 0]],
                   "t": t, "e": e, "nu": nu, "bed": k}],
        "cases": [{"id": "all", "loads": [{"type": "area", "slab": "s", "q": [0, 0, -20]}]},
                  {"id": "one", "loads": [{"type": "node", "node": "mid", "f": [0, 0, -500, 0, 0, 0]}]}],
        "analyses": one(json!([{"id": "all", "factors": {"all": 1}}, {"id": "one", "factors": {"one": 1}}])),
    }))
    .unwrap();
    let down = |s: &Solved, id: &str| -moved(&f, s, id)[2];
    near(down(&all[0][0], "mid"), 20.0 / k, 1e-6, "all over");
    near(
        down(&all[0][0], "p"),
        20.0 / k,
        1e-6,
        "all over, at a corner",
    );
    near(
        f.reacted(&all[0][0])[2],
        20.0 * a * a,
        1e-6,
        "what the ground gives",
    );
    let w = 500.0 / 8.0 / (k * d).sqrt();
    near(down(&all[0][1], "mid"), w, 0.03, "under a force");
    near(
        f.reacted(&all[0][1])[2],
        500.0,
        1e-6,
        "what the ground gives",
    );
}

/// A wall held at its foot against earth: γ·h³/6 a metre at the foot, and
/// what is over the earth carries nothing.
#[test]
fn a_wall_against_earth() {
    let (long, high, deep) = (3.0, 3.0, 2.5);
    let nodes: Vec<_> = (0..=12)
        .map(|k| json!({"id": k.to_string(), "at": [0, k as f64 * long / 12.0, 0]}))
        .collect();
    let supports: Vec<_> = (0..=12)
        .map(|k| json!({"node": k.to_string(), "fix": [true, true, true, true, true, true]}))
        .collect();
    let (f, all) = solve(json!({
        "nodes": nodes, "supports": supports, "mesh": 0.25,
        "slabs": [{"id": "w", "outline": [[0, 0, 0], [0, long, 0], [0, long, high], [0, 0, high]],
                   "t": 0.2, "e": 25e6, "nu": 0.0, "axis": [0, 1, 0]}],
        "cases": [{"id": "e", "loads": [{"type": "push", "slab": "w", "dir": [1, 0, 0],
                                         "top": deep, "q": 5.0, "more": 9.0}]}],
        "analyses": one(json!([{"id": "e", "factors": {"e": 1}}])),
    }))
    .unwrap();
    let s = &all[0][0];
    balanced(&f, s);
    let r = f.reacted(s);
    near(
        -r[0],
        long * (5.0 * deep + 9.0 * deep * deep / 2.0),
        1e-6,
        "the push",
    );
    let turn: f64 = s.reactions.iter().map(|r| r[4]).sum();
    let m = 5.0 * deep * deep / 2.0 + 9.0 * deep.powi(3) / 6.0;
    near(turn.abs(), long * m, 0.01, "at its foot");
}

/// Two walls at a corner with a slab on top, cut at the same points.
#[test]
fn walls_and_a_slab_meet() {
    let (a, h) = (4.0, 3.0);
    let feet = [[0.0, 0.0, 0.0], [a, 0.0, 0.0], [0.0, a, 0.0]];
    let foot = |k: usize| json!({"id": format!("p{k}"), "at": feet[k]});
    let (f, all) = solve(json!({
        "nodes": [foot(0), foot(1), foot(2)],
        "supports": (0..3).map(|k| json!({"node": format!("p{k}"), "fix": [true, true, true, false, false, false]})).collect::<Vec<_>>(),
        "mesh": 0.7,
        "slabs": [
            {"id": "top", "outline": [[0, 0, h], [a, 0, h], [a, a, h], [0, a, h]], "t": 0.15, "e": 25e6, "nu": 0.2},
            {"id": "x", "outline": [[0, 0, 0], [a, 0, 0], [a, 0, h], [0, 0, h]], "t": 0.2, "e": 25e6, "nu": 0.2},
            {"id": "y", "outline": [[0, 0, 0], [0, a, 0], [0, a, h], [0, 2.1, h], [0, 0, h]], "t": 0.2, "e": 25e6, "nu": 0.2}],
        "cases": [{"id": "q", "loads": [{"type": "area", "slab": "top", "q": [0, 0, -10]}]}],
        "analyses": one(json!([{"id": "q", "factors": {"q": 1}}])),
    }))
    .unwrap();
    balanced(&f, &all[0][0]);
    // On each shared line every side of a triangle is of two slabs.
    for on in [
        |p: &V3| p[1].abs() < 1e-6 && (p[2] - 3.0).abs() < 1e-6,
        |p: &V3| p[0].abs() < 1e-6 && (p[2] - 3.0).abs() < 1e-6,
        |p: &V3| p[0].abs() < 1e-6 && p[1].abs() < 1e-6,
    ] {
        let mut sides: BTreeMap<[usize; 2], usize> = BTreeMap::new();
        for t in &f.mesh.triangles {
            for e in 0..3 {
                let (i, j) = (t.nodes[e], t.nodes[(e + 1) % 3]);
                if on(&f.mesh.at[i]) && on(&f.mesh.at[j]) {
                    *sides.entry([i.min(j), i.max(j)]).or_default() += 1;
                }
            }
        }
        assert!(
            !sides.is_empty() && sides.values().all(|n| *n == 2),
            "{sides:?}"
        );
    }
}
