// SPDX-License-Identifier: GPL-3.0-or-later
//! ConstructCraft's engine behind IngeTrazo (core/bim_engine.py): one
//! project open, asked for things in lines of JSON on standard input and
//! answering on standard output.
//!
//! An answer is two little-endian `u32` — the length of a JSON text and that
//! of the numbers after it — then both. In the text, `{"$buf": offset, "t":
//! "f64" | "i32", "n": count}` stands for an array among the numbers.

mod pack;

use cc_core::{ElementId, ElementKind, MepData, ScheduleField, TypeData, ViewId, ViewKind};
use cc_engine::{Session, i18n};
use pack::{Buffers, drawing, other_side, parts};
use serde_json::{Value, json};
use std::collections::{BTreeMap, hash_map::DefaultHasher};
use std::hash::{Hash, Hasher};
use std::io::{BufRead, Write};

struct Host {
    session: Session,
    /// What each element looked like when it was last sent.
    sent: BTreeMap<ElementId, u64>,
    /// Undo depth when the step being made began.
    began: usize,
}

type Answer = Result<Value, String>;

fn text<'a>(q: &'a Value, key: &str) -> Result<&'a str, String> {
    q.get(key).and_then(Value::as_str).ok_or_else(|| format!("`{key}` is missing"))
}

fn view_id(q: &Value) -> Result<ViewId, String> {
    q.get("view").and_then(Value::as_u64).map(ViewId).ok_or_else(|| "`view` is missing".to_string())
}

impl Host {
    fn new() -> Self {
        Self { session: Session::default(), sent: BTreeMap::new(), began: 0 }
    }

    fn answer(&mut self, q: &Value, out: &mut Buffers) -> Answer {
        match text(q, "do")? {
            "language" => {
                let lang = i18n::Language::from_code(text(q, "code")?).unwrap_or(i18n::Language::En);
                i18n::set_language(lang);
                Ok(json!(i18n::parse_messages(lang.source())))
            }
            "new" => {
                self.session = Session::default();
                self.sent.clear();
                Ok(Value::Null)
            }
            "open" => {
                let (session, repairs) =
                    Session::open(std::path::Path::new(text(q, "path")?)).map_err(|e| e.to_string())?;
                self.session = session;
                self.sent.clear();
                Ok(json!(repairs))
            }
            "save" => {
                cc_core::save(&self.session.doc.project, std::path::Path::new(text(q, "path")?))
                    .map_err(|e| e.to_string())?;
                Ok(Value::Null)
            }
            "run" => {
                let args = q.get("args").cloned().unwrap_or_else(|| json!({}));
                self.session.execute(text(q, "command")?, args).map_err(|e| e.to_string())
            }
            "begin" => {
                self.session.doc.break_merge();
                self.began = self.session.doc.undo_depth();
                Ok(Value::Null)
            }
            // Whether a step remains: what changed nothing leaves none.
            "commit" => {
                let made = self.session.doc.undo_depth() > self.began
                    && self.session.doc.squash_since(self.began, text(q, "name")?);
                self.session.doc.break_merge();
                Ok(json!(made))
            }
            "rollback" => {
                self.session.undo_to(self.began);
                Ok(Value::Null)
            }
            "undo" => Ok(json!(self.session.doc.undo())),
            "redo" => Ok(json!(self.session.doc.redo())),
            "changes" => Ok(self.changes(out)),
            "shape" => Ok(self.shape(q["id"].as_u64().ok_or("`id` is missing")?, out)),
            "bars" => self.bars(q, out),
            "project" => Ok(self.project()),
            "commands" => Ok(json!(
                self.session
                    .commands()
                    .iter()
                    .map(|c| json!({"name": c.name, "about": c.description, "schema": c.input_schema}))
                    .collect::<Vec<_>>()
            )),
            "drawing" => {
                let id = view_id(q)?;
                let d = self.session.drawing(id).ok_or("the view has no drawing")?;
                let mut answer = drawing(&d, out);
                if let Some(view) = self.session.project().view(id) {
                    answer["scale"] = json!(view.scale);
                    // Where the drawing stands in the model: a plan lies on it.
                    if let Some(f) = cc_views::view_frame(view) {
                        answer["frame"] = json!({
                            "origin": f.origin.to_array(), "right": f.right.to_array(), "up": f.up.to_array(),
                        });
                    } else if matches!(view.kind, ViewKind::FloorPlan { .. } | ViewKind::CeilingPlan { .. }) {
                        answer["frame"] = json!({"origin": [0.0, 0.0, 0.0], "right": [1.0, 0.0, 0.0], "up": [0.0, 1.0, 0.0]});
                    }
                }
                Ok(answer)
            }
            "schedule" => {
                let id = view_id(q)?;
                let t = self.session.schedule(id).ok_or("the view is no table")?;
                Ok(pack::table(&t))
            }
            // What the fields a table may have are called, in the order
            // `schedule_get` lists them: the key of its text, or the name of
            // the project's parameter.
            "fields" => {
                let id = view_id(q)?;
                let p = self.session.project();
                let Some(ViewKind::Schedule { category, .. }) = p.view(id).map(|v| &v.kind) else {
                    return Err("the view is no table".into());
                };
                Ok(json!(
                    ScheduleField::available_in(p, *category)
                        .into_iter()
                        .map(|f| match f.parameter().and_then(|id| p.parameter(id)) {
                            Some(own) => json!({"name": own.name}),
                            None => json!({"key": f.key()}),
                        })
                        .collect::<Vec<_>>()
                ))
            }
            "sheet" => {
                let id = view_id(q)?;
                let s = self.session.sheet(id).ok_or("the view is no sheet")?;
                Ok(pack::sheet(&s, out))
            }
            other => Err(format!("`{other}` is not known")),
        }
    }

    /// The elements whose solids are not as they were last sent, and those
    /// that are gone.
    fn changes(&mut self, out: &mut Buffers) -> Value {
        let (project, geometry) = self.session.project_and_geometry();
        let mut now: BTreeMap<ElementId, Vec<&cc_geom::Solid>> = BTreeMap::new();
        for solid in &geometry.solids {
            now.entry(solid.element).or_default().push(solid);
        }
        let cut = cut_walls(project, geometry, &now);
        for (id, solid) in &cut {
            now.insert(*id, vec![solid]);
        }
        let mut seen = BTreeMap::new();
        let mut changed = serde_json::Map::new();
        for (id, solids) in &now {
            let other = other_side(project, *id);
            let mark = fingerprint(solids, other.as_ref().map(|(_, look)| look));
            seen.insert(*id, mark);
            if self.sent.get(id) != Some(&mark) {
                changed.insert(id.0.to_string(), parts(other.as_ref(), solids, out));
            }
        }
        let gone: Vec<u64> = self.sent.keys().filter(|id| !seen.contains_key(id)).map(|id| id.0).collect();
        self.sent = seen;
        json!({"changed": changed, "gone": gone})
    }

    /// The solids of one element as they are drawn, sent or not.
    fn shape(&mut self, id: u64, out: &mut Buffers) -> Value {
        let (project, geometry) = self.session.project_and_geometry();
        let mut now: BTreeMap<ElementId, Vec<&cc_geom::Solid>> = BTreeMap::new();
        for solid in &geometry.solids {
            now.entry(solid.element).or_default().push(solid);
        }
        let cut = cut_walls(project, geometry, &now);
        let id = ElementId(id);
        let other = other_side(project, id);
        match (cut.iter().find(|(n, _)| **n == id), now.get(&id)) {
            (Some((_, solid)), _) => parts(other.as_ref(), &[solid], out),
            (None, Some(solids)) => parts(other.as_ref(), solids, out),
            (None, None) => json!([]),
        }
    }

    /// Where every bar of the sets of `hosts` lies (of all when absent): for
    /// each set its host, type, diameter, layout and, bar by bar, the points
    /// of its center line, whether it closes on itself, and its length.
    fn bars(&mut self, q: &Value, out: &mut Buffers) -> Answer {
        let hosts: Option<Vec<u64>> = q["hosts"].as_array().map(|h| h.iter().filter_map(Value::as_u64).collect());
        let (project, geometry) = self.session.project_and_geometry();
        let mut sets = serde_json::Map::new();
        for (id, g) in &geometry.rebar {
            let Some(e) = project.element(*id) else { continue };
            let host = g.host.map(|h| h.0);
            if hosts.as_ref().is_some_and(|only| host.is_none_or(|h| !only.contains(&h))) {
                continue;
            }
            let set = match &e.kind {
                ElementKind::Rebar(r) => serde_json::to_value(r).map_err(|e| e.to_string())?,
                _ => Value::Null,
            };
            let count: Vec<i32> = g.bars.iter().map(|b| b.points.len() as i32).collect();
            let points: Vec<f64> = g.bars.iter().flat_map(|b| b.points.iter().flat_map(|p| p.to_array())).collect();
            let length: Vec<f64> = g.bars.iter().map(cc_geom::rebar::Bar::length).collect();
            sets.insert(
                id.0.to_string(),
                json!({
                    "host": host, "type": e.type_id.0, "diameter": g.diameter, "grade": g.grade, "set": set,
                    "mass": g.mass_per_meter(),
                    "count": out.i32(&count),
                    "points": out.f64(&points),
                    "closed": g.bars.iter().map(|b| b.closed).collect::<Vec<_>>(),
                    "length": out.f64(&length),
                }),
            );
        }
        Ok(Value::Object(sets))
    }

    /// What the program keeps of the project beside the solids.
    fn project(&self) -> Value {
        let p = self.session.project();
        let levels: Vec<_> =
            p.levels.iter().map(|l| json!({"id": l.id.0, "name": l.name, "z": l.elevation})).collect();
        let elements: serde_json::Map<_, _> = p
            .elements
            .values()
            .map(|e| {
                let phased = e.category().is_phased();
                let row = json!({
                    "option": e.design_option.map(|o| o.0),
                    "built": phased.then(|| p.created_index(e)),
                    "razed": phased.then(|| p.demolished_index(e)).flatten(),
                    "category": cc_engine::category_name(e.category()), "type": e.type_id.0, "level": e.level.0, "mark": e.mark, "host": host(&e.kind),
                });
                (e.id.0.to_string(), row)
            })
            .collect();
        let types: Vec<_> = p
            .types
            .values()
            .map(|t| {
                json!({
                    "id": t.id.0, "category": cc_engine::category_name(t.category()), "name": t.name,
                    "sort": sort(p, &t.data),
                })
            })
            .collect();
        let materials: Vec<_> =
            p.materials.iter().map(|m| json!({"name": m.name, "color": m.shading_color()})).collect();
        json!({
            "name": p.info.name, "revision": self.session.doc.revision(),
            "undo": self.session.doc.undo_depth(),
            "levels": levels, "elements": elements, "types": types, "materials": materials,
        })
    }
}

/// The walls joined with what goes through them (a column at their end, a
/// beam, a slab), without the part it takes: the engine takes it off their
/// quantities and their plan alone.
fn cut_walls(
    project: &cc_core::Project,
    geometry: &cc_geom::ModelGeometry,
    solids: &BTreeMap<ElementId, Vec<&cc_geom::Solid>>,
) -> BTreeMap<ElementId, cc_geom::Solid> {
    let polygons = |s: &cc_geom::Solid| s.faces.iter().map(pack::outward).collect::<Vec<_>>();
    let mut out: BTreeMap<ElementId, cc_geom::Solid> = BTreeMap::new();
    for &(cutting, cut) in &project.joins {
        let Some(wall) = geometry.walls.get(&cut).filter(|w| w.curtain.is_none()) else { continue };
        let (Some(was), Some(cutters)) = (solids.get(&cut).and_then(|s| s.first()), solids.get(&cutting)) else {
            continue;
        };
        for cutter in cutters.iter().filter(|s| !s.secondary) {
            // Its joints with other walls are open: closed, to be cut.
            let whole = out.get(&cut).map(polygons).unwrap_or_else(|| {
                let mut closed = wall.clone();
                closed.start_joined = false;
                closed.end_joined = false;
                closed.face_gaps.clear();
                polygons(&closed.to_solid(was.color))
            });
            let by = polygons(cutter);
            if !cc_geom::csg::bounds_overlap(&whole, &by) {
                continue;
            }
            if let Some(rest) = cc_geom::csg::subtract(&whole, &by) {
                let mut solid = (*was).clone();
                solid.faces.clear();
                solid.painted.clear();
                solid.add_polygons(rest);
                out.insert(cut, solid);
            }
        }
    }
    out
}

/// What a type is within its category: the form of a foundation, what a
/// component is for, the material of a column or a beam.
fn sort(p: &cc_core::Project, data: &TypeData) -> Option<String> {
    match data {
        TypeData::Foundation { kind, .. } => Some(format!("{kind:?}")),
        TypeData::Component { def, .. } => Some(match def.mep {
            Some(MepData::Fixture { .. }) => "Fixture".to_string(),
            Some(MepData::PipeSupport) => "PipeSupport".to_string(),
            Some(MepData::Device { device, .. }) => format!("Device{device:?}"),
            None => "Object".to_string(),
        }),
        _ => p.structural_material(data).map(|m| format!("{m:?}")),
    }
}

/// The wall a door, a window or an opening is in.
fn host(kind: &ElementKind) -> Option<u64> {
    match kind {
        ElementKind::Door(h) | ElementKind::Window(h) | ElementKind::Niche(h) | ElementKind::WallOpening(h) => {
            Some(h.host.0)
        }
        _ => None,
    }
}

/// A number that changes when the solids do.
fn fingerprint(solids: &[&cc_geom::Solid], other: Option<&Value>) -> u64 {
    let mut h = DefaultHasher::new();
    other.map(Value::to_string).hash(&mut h);
    for s in solids {
        (s.color, s.appearance, &s.material, s.transparency.to_bits(), s.faces.len()).hash(&mut h);
        for (k, look) in &s.painted {
            (k, look.color, &look.material).hash(&mut h);
        }
        for f in &s.faces {
            f.smooth.hash(&mut h);
            for v in &f.verts {
                (v.x.to_bits(), v.y.to_bits(), v.z.to_bits()).hash(&mut h);
            }
        }
    }
    h.finish()
}

fn main() {
    let mut host = Host::new();
    let stdout = std::io::stdout();
    for line in std::io::stdin().lock().lines() {
        let Ok(line) = line else { break };
        let mut out = Buffers::default();
        // A panic in the engine answers as a refusal: the project stands.
        let answer = match serde_json::from_str::<Value>(&line) {
            Ok(q) => std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| host.answer(&q, &mut out)))
                .unwrap_or_else(|_| Err("the engine failed inside".to_string())),
            Err(e) => Err(e.to_string()),
        };
        let reply = match answer {
            Ok(v) => json!({"ok": v}),
            Err(e) => json!({"error": e}),
        }
        .to_string();
        let mut stdout = stdout.lock();
        let sent = stdout
            .write_all(&(reply.len() as u32).to_le_bytes())
            .and_then(|()| stdout.write_all(&(out.bytes.len() as u32).to_le_bytes()))
            .and_then(|()| stdout.write_all(reply.as_bytes()))
            .and_then(|()| stdout.write_all(&out.bytes))
            .and_then(|()| stdout.flush());
        if sent.is_err() {
            break;
        }
    }
}

