// SPDX-License-Identifier: GPL-3.0-or-later
//! The analysis behind IngeTrazo (core/calc_engine.py): one structure is
//! given, solved and read back, asked for in lines of JSON on standard input
//! and answered on standard output as rust/ingetrazo_bim answers: two
//! little-endian `u32`, the length of a JSON text and that of the numbers
//! after it, then both. While it works it sends `{"doing": …}` ahead of the
//! answer. To stop it, end the process.

mod element;
mod mesh;
mod model;
#[cfg(test)]
mod proofs;
mod solve;

use model::{Analysis, Model, Refusal};
use rayon::prelude::*;
use serde_json::{Value, json};
use solve::{Frame, Solved, Station};
use std::io::{BufRead, Write};
use std::sync::atomic::{AtomicUsize, Ordering};

#[derive(Default)]
struct Numbers(Vec<u8>);

impl Numbers {
    fn f64(&mut self, all: impl IntoIterator<Item = f64>) -> Value {
        while self.0.len() % 8 != 0 {
            self.0.push(0);
        }
        let from = self.0.len();
        for v in all {
            self.0.extend_from_slice(&v.to_le_bytes());
        }
        json!({"$buf": from, "t": "f64", "n": (self.0.len() - from) / 8})
    }
    fn i32(&mut self, all: impl IntoIterator<Item = usize>) -> Value {
        let from = self.0.len();
        for v in all {
            self.0.extend_from_slice(&(v as i32).to_le_bytes());
        }
        json!({"$buf": from, "t": "i32", "n": (self.0.len() - from) / 4})
    }
}

fn send(answer: &Value, numbers: &[u8]) -> bool {
    let text = answer.to_string();
    let mut out = std::io::stdout().lock();
    out.write_all(&(text.len() as u32).to_le_bytes())
        .and_then(|()| out.write_all(&(numbers.len() as u32).to_le_bytes()))
        .and_then(|()| out.write_all(text.as_bytes()))
        .and_then(|()| out.write_all(numbers))
        .and_then(|()| out.flush())
        .is_ok()
}

#[derive(Default)]
struct Host {
    frame: Option<Frame>,
    solved: Vec<Vec<Solved>>,
}

impl Host {
    fn answer(&mut self, q: &Value, out: &mut Numbers) -> Result<Value, Refusal> {
        match q["do"].as_str().unwrap_or("") {
            "analyse" => {
                let model: Model =
                    serde_json::from_value(q["model"].clone()).map_err(|e| Refusal {
                        code: "words",
                        about: e.to_string(),
                    })?;
                self.analyse(model, out)
            }
            "bar" => self.bar(q, out),
            "version" => Ok(json!(version())),
            other => Err(Refusal {
                code: "words",
                about: other.to_string(),
            }),
        }
    }

    fn analyse(&mut self, model: Model, out: &mut Numbers) -> Result<Value, Refusal> {
        self.frame = None;
        self.solved.clear();
        send(&json!({"doing": "mesh"}), &[]);
        let frame = Frame::new(model)?;
        let all: usize = frame.model.analyses.iter().map(|a| a.sets.len()).sum();
        let count = AtomicUsize::new(0);
        let mut answers = Vec::new();
        for how in &frame.model.analyses {
            send(
                &json!({"doing": "solve", "analysis": how.id, "done": count.load(Ordering::Relaxed), "all": all}),
                &[],
            );
            let solved = frame.run(how, &|set| {
                let done = count.fetch_add(1, Ordering::Relaxed) + 1;
                send(&json!({"doing": "solve", "analysis": how.id, "set": set, "done": done, "all": all}), &[]);
            })?;
            let sets: Vec<Value> = solved
                .iter()
                .map(|s| {
                    let reacted = frame.reacted(s);
                    json!({
                        "id": s.id, "turns": s.turns, "applied": s.applied, "reacted": reacted,
                        "reactions": out.f64(s.reactions.iter().flatten().copied()),
                        "moved": out.f64(s.u.iter().copied()),
                        "slabs": slabs(&frame, how, s, out),
                    })
                })
                .collect();
            let periods = match &how.periods {
                Some(set) => {
                    let modes = frame.periods(how, set, 6)?;
                    json!(
                        modes
                            .iter()
                            .map(|m| json!({"period": m.period, "mass": m.mass}))
                            .collect::<Vec<_>>()
                    )
                }
                None => Value::Null,
            };
            answers.push(json!({"id": how.id, "sets": sets, "periods": periods}));
            self.solved.push(solved);
        }
        let mesh = &frame.mesh;
        let answer = json!({
            "analyses": answers,
            "unknowns": frame.unknowns(),
            "version": version(),
            "warnings": frame.warnings().iter().map(|w| json!({"code": w.code, "about": w.about})).collect::<Vec<_>>(),
            "points": out.f64(mesh.at.iter().flatten().copied()),
            "triangles": out.i32(mesh.triangles.iter().flat_map(|t| t.nodes)),
            "slab": out.i32(mesh.triangles.iter().map(|t| t.slab)),
        });
        self.frame = Some(frame);
        Ok(answer)
    }

    /// The forces and the movement along bars: `members` (all when absent),
    /// for each set of an analysis, rows of x, N, Vy, Vz, T, My, Mz, ux, uy, uz.
    fn bar(&self, q: &Value, out: &mut Numbers) -> Result<Value, Refusal> {
        let words = |about: &str| Refusal {
            code: "words",
            about: about.to_string(),
        };
        let frame = self.frame.as_ref().ok_or_else(|| words("analyse"))?;
        let a = frame
            .model
            .analyses
            .iter()
            .position(|a| q["analysis"] == a.id)
            .ok_or_else(|| words("analysis"))?;
        let how: &Analysis = &frame.model.analyses[a];
        let count = q["count"].as_u64().unwrap_or(20) as usize;
        let named: Option<Vec<&str>> = q["members"]
            .as_array()
            .map(|m| m.iter().filter_map(Value::as_str).collect());
        let asked: Vec<usize> = (0..frame.model.members.len())
            .filter(|k| {
                let id = frame.model.members[*k].id.as_str();
                named.as_ref().is_none_or(|n| n.contains(&id))
            })
            .collect();
        let sets: Vec<&Solved> = self.solved[a]
            .iter()
            .filter(|s| q["set"].as_str().is_none_or(|x| x == s.id))
            .collect();
        // By set, by bar.
        let rows: Vec<Vec<Vec<Station>>> = sets
            .par_iter()
            .map(|s| {
                let loads = frame.laid(how, s);
                asked
                    .par_iter()
                    .map(|k| frame.stations_under(&loads, how, s, *k, count))
                    .collect()
            })
            .collect();
        let mut answer = serde_json::Map::new();
        for (i, k) in asked.iter().enumerate() {
            let mut of = serde_json::Map::new();
            for (s, rows) in sets.iter().zip(&rows) {
                of.insert(
                    s.id.clone(),
                    out.f64(
                        rows[i]
                            .iter()
                            .flat_map(|r| std::iter::once(r.x).chain(r.f).chain(r.u)),
                    ),
                );
            }
            answer.insert(frame.model.members[*k].id.clone(), Value::Object(of));
        }
        Ok(Value::Object(answer))
    }
}

/// The version, and a number that changes with what works the answer out: a
/// result of it before it was put right is out of date, whoever forgets to
/// raise the first.
fn version() -> String {
    let source = [
        include_str!("element.rs"),
        include_str!("mesh.rs"),
        include_str!("model.rs"),
        include_str!("solve.rs"),
    ];
    let bytes = source
        .iter()
        .flat_map(|s| s.bytes())
        .filter(|b| *b != b'\r');
    let mark = bytes.fold(0xcbf2_9ce4_8422_2325_u64, |h, b| {
        (h ^ u64::from(b)).wrapping_mul(0x100_0000_01b3)
    });
    format!("{}-{mark:016x}", env!("CARGO_PKG_VERSION"))
}

/// Forces in the slabs: slab, point, and mx my mxy qx qy nx ny nxy.
fn slabs(frame: &Frame, how: &Analysis, s: &Solved, out: &mut Numbers) -> Value {
    if frame.mesh.triangles.is_empty() {
        return Value::Null;
    }
    let rows = frame.moments(how, s);
    json!({
        "slab": out.i32(rows.iter().map(|r| r.0)),
        "point": out.i32(rows.iter().map(|r| r.1)),
        "m": out.f64(rows.iter().flat_map(|r| r.2)),
    })
}

fn main() {
    // The sets are what is shared among the processors.
    faer::set_global_parallelism(faer::Par::Seq);
    let mut host = Host::default();
    for line in std::io::stdin().lock().lines() {
        let Ok(line) = line else { break };
        let mut out = Numbers::default();
        let answer = match serde_json::from_str::<Value>(&line) {
            Ok(q) => {
                std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| host.answer(&q, &mut out)))
                    .unwrap_or_else(|_| {
                        Err(Refusal {
                            code: "inside",
                            about: String::new(),
                        })
                    })
            }
            Err(e) => Err(Refusal {
                code: "words",
                about: e.to_string(),
            }),
        };
        let reply = match answer {
            Ok(v) => json!({"ok": v}),
            Err(e) => {
                out.0.clear();
                json!({"error": {"code": e.code, "about": e.about}})
            }
        };
        if !send(&reply, &out.0) {
            break;
        }
    }
}
