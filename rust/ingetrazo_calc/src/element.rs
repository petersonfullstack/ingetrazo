// SPDX-License-Identifier: GPL-3.0-or-later
//! The two finite pieces: a straight bar that bends, twists and shears, and
//! a flat triangle that bends (discrete Kirchhoff) and stretches.

use crate::model::{V3, cross, dot, mul, norm, sub, unit};

pub type M12 = [[f64; 12]; 12];
pub type V12 = [f64; 12];

/// The rows are the local axes x, y and z in global terms.
pub type Axes = [V3; 3];

/// Local axes of a bar: z is `up` made square to it.
pub fn axes(from: V3, to: V3, up: Option<V3>) -> Axes {
    let x = unit(sub(to, from));
    let vertical = x[2].abs() > 0.999;
    let near = up
        .filter(|u| norm(cross(*u, x)) > 1e-6 * norm(*u).max(1e-12))
        .unwrap_or(if vertical {
            [0.0, 1.0, 0.0]
        } else {
            [0.0, 0.0, 1.0]
        });
    let z = unit(sub(near, mul(x, dot(near, x))));
    [x, cross(z, x), z]
}

pub fn to_local(r: &Axes, v: V3) -> V3 {
    [dot(r[0], v), dot(r[1], v), dot(r[2], v)]
}

pub fn to_global(r: &Axes, v: V3) -> V3 {
    [0, 1, 2].map(|k| r[0][k] * v[0] + r[1][k] * v[1] + r[2][k] * v[2])
}

#[derive(Debug, Clone, Copy)]
pub struct Bar {
    pub l: f64,
    pub ea: f64,
    pub eiy: f64,
    pub eiz: f64,
    pub git: f64,
    /// Shear stiffness along y and z; infinite when it is left out.
    pub gay: f64,
    pub gaz: f64,
}

impl Bar {
    /// Displacements: ux uy uz rx ry rz at each end, local.
    pub fn stiffness(&self) -> M12 {
        let mut k = [[0.0; 12]; 12];
        let l = self.l;
        let mut pair = |a: usize, b: usize, s: f64| {
            k[a][a] += s;
            k[b][b] += s;
            k[a][b] -= s;
            k[b][a] -= s;
        };
        pair(0, 6, self.ea / l);
        pair(3, 9, self.git / l);
        // uy with rz, and uz with ry: the turn that goes with a rising
        // displacement is positive about z and negative about y.
        for (ei, ga, dofs, s) in [
            (self.eiz, self.gay, [1, 5, 7, 11], 1.0),
            (self.eiy, self.gaz, [2, 4, 8, 10], -1.0),
        ] {
            let phi = 12.0 * ei / (ga * l * l);
            let c = ei / (l * l * l * (1.0 + phi));
            let b = [
                [12.0, 6.0 * l, -12.0, 6.0 * l],
                [6.0 * l, (4.0 + phi) * l * l, -6.0 * l, (2.0 - phi) * l * l],
                [-12.0, -6.0 * l, 12.0, -6.0 * l],
                [6.0 * l, (2.0 - phi) * l * l, -6.0 * l, (4.0 + phi) * l * l],
            ];
            let sign = [1.0, s, 1.0, s];
            for p in 0..4 {
                for q in 0..4 {
                    k[dofs[p]][dofs[q]] += c * b[p][q] * sign[p] * sign[q];
                }
            }
        }
        k
    }

    /// What the axial force `n` (tension positive) adds: by the drift of the
    /// ends alone, or with the bending between them too.
    pub fn geometric(&self, n: f64, bending: bool) -> M12 {
        let mut k = [[0.0; 12]; 12];
        let l = self.l;
        for (dofs, s) in [([1, 5, 7, 11], 1.0), ([2, 4, 8, 10], -1.0)] {
            let b = if bending {
                [
                    [36.0, 3.0 * l, -36.0, 3.0 * l],
                    [3.0 * l, 4.0 * l * l, -3.0 * l, -l * l],
                    [-36.0, -3.0 * l, 36.0, -3.0 * l],
                    [3.0 * l, -l * l, -3.0 * l, 4.0 * l * l],
                ]
            } else {
                [
                    [30.0, 0.0, -30.0, 0.0],
                    [0.0; 4],
                    [-30.0, 0.0, 30.0, 0.0],
                    [0.0; 4],
                ]
            };
            let c = n / (30.0 * l);
            let sign = [1.0, s, 1.0, s];
            for p in 0..4 {
                for q in 0..4 {
                    k[dofs[p]][dofs[q]] += c * b[p][q] * sign[p] * sign[q];
                }
            }
        }
        k
    }

    /// The forces that stand for a load of `q` (local, kN/m) going from its
    /// value at `a` to that at `b` (m from the start), with a point load as
    /// the limit: Gauss over the shapes the bar really takes.
    pub fn spread(&self, a: f64, b: f64, qa: V3, qb: V3) -> V12 {
        const X: [f64; 4] = [
            -0.861_136_311_594_052_6,
            -0.339_981_043_584_856_3,
            0.339_981_043_584_856_3,
            0.861_136_311_594_052_6,
        ];
        const W: [f64; 4] = [
            0.347_854_845_137_453_85,
            0.652_145_154_862_546_2,
            0.652_145_154_862_546_2,
            0.347_854_845_137_453_85,
        ];
        let mut f = [0.0; 12];
        for k in 0..4 {
            let t = 0.5 * (1.0 + X[k]);
            let q = [0, 1, 2].map(|c| qa[c] + (qb[c] - qa[c]) * t);
            let part = self.point(a + (b - a) * t, [q[0], q[1], q[2], 0.0, 0.0, 0.0]);
            for (x, p) in f.iter_mut().zip(part) {
                *x += p * W[k] * 0.5 * (b - a);
            }
        }
        f
    }

    /// The same for forces and moments (local) at `x` from the start.
    pub fn point(&self, x: f64, p: [f64; 6]) -> V12 {
        let l = self.l;
        let t = x / l;
        let mut f = [0.0; 12];
        f[0] = p[0] * (1.0 - t);
        f[6] = p[0] * t;
        f[3] = p[3] * (1.0 - t);
        f[9] = p[3] * t;
        for (ei, ga, dofs, s, force, moment) in [
            (self.eiz, self.gay, [1, 5, 7, 11], 1.0, p[1], p[5]),
            (self.eiy, self.gaz, [2, 4, 8, 10], -1.0, p[2], -p[4]),
        ] {
            let phi = 12.0 * ei / (ga * l * l);
            let m = 1.0 / (1.0 + phi);
            // Deflection and turn of the section for each end movement.
            let n = [
                m * (1.0 - 3.0 * t * t + 2.0 * t * t * t + phi * (1.0 - t)),
                m * l * (t - 2.0 * t * t + t * t * t + 0.5 * phi * (t - t * t)),
                m * (3.0 * t * t - 2.0 * t * t * t + phi * t),
                m * l * (-t * t + t * t * t - 0.5 * phi * (t - t * t)),
            ];
            let h = [
                m * 6.0 / l * (t * t - t),
                m * (1.0 - 4.0 * t + 3.0 * t * t + phi * (1.0 - t)),
                m * 6.0 / l * (t - t * t),
                m * (3.0 * t * t - 2.0 * t + phi * t),
            ];
            let sign = [1.0, s, 1.0, s];
            for q in 0..4 {
                f[dofs[q]] += sign[q] * (force * n[q] + moment * h[q]);
            }
        }
        f
    }

    /// The forces that stand for a free strain and free curvatures.
    pub fn strain(&self, axial: f64, ky: f64, kz: f64) -> V12 {
        let mut f = [0.0; 12];
        f[0] = -self.ea * axial;
        f[6] = self.ea * axial;
        f[4] = -self.eiy * ky;
        f[10] = self.eiy * ky;
        f[5] = -self.eiz * kz;
        f[11] = self.eiz * kz;
        f
    }
}

/// Lets go of the ends as `release` says (nothing: held; 0: free; else a
/// spring), and moves the load with it. False when nothing is left to hold.
pub fn release(k: &mut M12, loads: &mut [V12], release: &[Option<f64>; 12]) -> bool {
    let scale = (0..12).map(|i| k[i][i].abs()).fold(0.0, f64::max);
    let was: V12 = std::array::from_fn(|i| k[i][i].abs().sqrt());
    for r in 0..12 {
        let Some(spring) = release[r] else { continue };
        let pivot = k[r][r] + spring;
        if pivot <= 1e-10 * scale {
            return false;
        }
        let row = k[r];
        for a in 0..12 {
            for b in 0..12 {
                if a != r && b != r {
                    k[a][b] -= row[a] * row[b] / pivot;
                }
            }
        }
        for a in 0..12 {
            if a != r {
                k[a][r] = row[a] * spring / pivot;
                k[r][a] = k[a][r];
            }
        }
        k[r][r] = spring - spring * spring / pivot;
        for f in loads.iter_mut() {
            let own = f[r];
            for a in 0..12 {
                if a != r {
                    f[a] -= row[a] * own / pivot;
                }
            }
            f[r] = spring * own / pivot;
        }
    }
    // What is left of a stiffness that went away is a rounding, not one.
    for a in 0..12 {
        for b in 0..12 {
            if k[a][b].abs() < 1e-12 * was[a] * was[b] {
                k[a][b] = 0.0;
            }
        }
    }
    true
}

/// A triangle in its plane, its points turning left.
#[derive(Debug, Clone, Copy)]
pub struct Tri {
    pub p: [[f64; 2]; 3],
}

impl Tri {
    pub fn area(&self) -> f64 {
        let [a, b, c] = self.p;
        0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]))
    }

    /// Derivatives along x and y of the three area coordinates.
    pub fn slopes(&self) -> [[f64; 2]; 3] {
        let d = 2.0 * self.area();
        let p = self.p;
        [0, 1, 2].map(|i| {
            let (j, k) = ((i + 1) % 3, (i + 2) % 3);
            [(p[j][1] - p[k][1]) / d, (p[k][0] - p[j][0]) / d]
        })
    }

    /// Curvatures (κx, κy, κxy, positive when the bottom is pulled) at the
    /// area coordinates `at`, for each of w, θx, θy at the three points
    /// (θ: turns about x and y).
    pub fn curvature(&self, at: [f64; 3]) -> [[f64; 9]; 3] {
        // Slopes -w,x and -w,y of the normal at the six points of a
        // quadratic: βx = θy, βy = -θx at the corners; at the middle of a
        // side, along it by the cubic of w and across it by the mean.
        let mut bx = [[0.0; 9]; 6];
        let mut by = [[0.0; 9]; 6];
        for i in 0..3 {
            bx[i][3 * i + 2] = 1.0;
            by[i][3 * i + 1] = -1.0;
        }
        for i in 0..3 {
            let j = (i + 1) % 3;
            let d = [self.p[j][0] - self.p[i][0], self.p[j][1] - self.p[i][1]];
            let l = d[0].hypot(d[1]);
            let (c, s) = (d[0] / l, d[1] / l);
            for q in 0..9 {
                let along = |n: usize| c * bx[n][q] + s * by[n][q];
                let across = |n: usize| -s * bx[n][q] + c * by[n][q];
                let w = |n: usize| if q == 3 * n { 1.0 } else { 0.0 };
                let t = 1.5 / l * (w(i) - w(j)) - 0.25 * (along(i) + along(j));
                let n = 0.5 * (across(i) + across(j));
                bx[3 + i][q] = c * t - s * n;
                by[3 + i][q] = s * t + c * n;
            }
        }
        let g = self.slopes();
        let mut dn = [[0.0; 2]; 6];
        for i in 0..3 {
            let j = (i + 1) % 3;
            for d in 0..2 {
                dn[i][d] = (4.0 * at[i] - 1.0) * g[i][d];
                dn[3 + i][d] = 4.0 * (at[i] * g[j][d] + at[j] * g[i][d]);
            }
        }
        let mut b = [[0.0; 9]; 3];
        for n in 0..6 {
            for q in 0..9 {
                b[0][q] += dn[n][0] * bx[n][q];
                b[1][q] += dn[n][1] * by[n][q];
                b[2][q] += dn[n][1] * bx[n][q] + dn[n][0] * by[n][q];
            }
        }
        b
    }

    /// Stiffness over ux uy uz rx ry rz of the three points, in its plane.
    /// `d` is the bending stiffness Et³/12(1-ν²), `c` the stretching Et/(1-ν²).
    pub fn stiffness(&self, d: f64, c: f64, nu: f64) -> [[f64; 18]; 18] {
        let mut k = [[0.0; 18]; 18];
        let area = self.area();
        let law = [[1.0, nu, 0.0], [nu, 1.0, 0.0], [0.0, 0.0, 0.5 * (1.0 - nu)]];
        const BEND: [usize; 9] = [2, 3, 4, 8, 9, 10, 14, 15, 16];
        for at in [[0.5, 0.5, 0.0], [0.0, 0.5, 0.5], [0.5, 0.0, 0.5]] {
            let b = self.curvature(at);
            for p in 0..9 {
                for q in 0..9 {
                    let mut s = 0.0;
                    for u in 0..3 {
                        for v in 0..3 {
                            s += b[u][p] * law[u][v] * b[v][q];
                        }
                    }
                    k[BEND[p]][BEND[q]] += d * area / 3.0 * s;
                }
            }
        }
        let g = self.slopes();
        const FLAT: [usize; 6] = [0, 1, 6, 7, 12, 13];
        let mut b = [[0.0; 6]; 3];
        for i in 0..3 {
            b[0][2 * i] = g[i][0];
            b[1][2 * i + 1] = g[i][1];
            b[2][2 * i] = g[i][1];
            b[2][2 * i + 1] = g[i][0];
        }
        for p in 0..6 {
            for q in 0..6 {
                let mut s = 0.0;
                for u in 0..3 {
                    for v in 0..3 {
                        s += b[u][p] * law[u][v] * b[v][q];
                    }
                }
                k[FLAT[p]][FLAT[q]] += c * area * s;
            }
        }
        // The turn within the plane carries nothing of its own: it is held,
        // softly, to the turn of the plane itself, so that a point only
        // slabs meet at can be solved.
        let trace = 1e-4 * c * area;
        for i in 0..3 {
            let mut gap = [0.0; 18];
            gap[6 * i + 5] = 1.0;
            for j in 0..3 {
                gap[6 * j] += 0.5 * g[j][1];
                gap[6 * j + 1] -= 0.5 * g[j][0];
            }
            for p in 0..18 {
                for q in 0..18 {
                    k[p][q] += trace * gap[p] * gap[q];
                }
            }
        }
        k
    }
}
