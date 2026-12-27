// SPDX-License-Identifier: GPL-3.0-or-later
//! The engine's solids, drawings, tables and sheets as answers.

use cc_core::{ElementId, ElementKind, Project};
use cc_views::{Anchor, Cell, Drawing2D, Prim, Sheet, Table};
use glam::{DVec2, DVec3};
use serde_json::{Value, json};
use std::collections::BTreeMap;

/// The numbers that go after an answer's text.
#[derive(Default)]
pub struct Buffers {
    pub bytes: Vec<u8>,
}

impl Buffers {
    pub fn f64(&mut self, values: &[f64]) -> Value {
        let at = self.bytes.len();
        self.bytes.extend(values.iter().flat_map(|v| v.to_le_bytes()));
        json!({"$buf": at, "t": "f64", "n": values.len()})
    }

    pub fn i32(&mut self, values: &[i32]) -> Value {
        // Every array starts at a multiple of eight.
        let at = self.bytes.len();
        self.bytes.extend(values.iter().flat_map(|v| v.to_le_bytes()));
        self.bytes.resize(self.bytes.len().next_multiple_of(8), 0);
        json!({"$buf": at, "t": "i32", "n": values.len()})
    }

    fn raw(&mut self, data: &[u8]) -> Value {
        let at = self.bytes.len();
        self.bytes.extend(data);
        self.bytes.resize(self.bytes.len().next_multiple_of(8), 0);
        json!({"$buf": at, "t": "u8", "n": data.len()})
    }
}

/// The corners of a face turning round its normal: some of the engine's (the
/// start of a wall) turn the other way, and looked inside out.
pub fn outward(face: &cc_geom::Face) -> Vec<DVec3> {
    let n = face.verts.len();
    let turn: DVec3 = (0..n).map(|i| face.verts[i].cross(face.verts[(i + 1) % n])).sum();
    let mut verts = face.verts.clone();
    if turn.dot(face.normal) < 0.0 {
        verts.reverse();
    }
    verts
}

/// The other side of an element made of layers — the inside of a straight
/// wall, the underside of a slab or a roof — with its last layer's material:
/// the engine dresses the whole solid in the first one's.
pub fn other_side(project: &Project, id: ElementId) -> Option<(DVec3, Value)> {
    let e = project.elements.get(&id)?;
    let way = match &e.kind {
        ElementKind::Wall(w) if w.bulge == 0.0 && w.end != w.start => (w.start - w.end).perp().normalize().extend(0.0),
        ElementKind::Floor(_) | ElementKind::Roof(_) => DVec3::NEG_Z,
        _ => return None,
    };
    let layers = project.element_type(e.type_id)?.layers();
    let (first, last) = (layers.first()?, layers.last()?);
    if first.material == last.material {
        return None;
    }
    let m = project.materials.iter().find(|m| m.name == last.material)?;
    let see_through = project.material_transparency(&m.name);
    Some((way, json!({"material": m.name, "color": m.shading_color(), "transparency": see_through})))
}

/// The solids of one element: its triangles by the material they wear.
pub fn parts(other: Option<&(DVec3, Value)>, solids: &[&cc_geom::Solid], out: &mut Buffers) -> Value {
    struct Part {
        look: Value,
        positions: Vec<f64>,
        indices: Vec<i32>,
    }
    let mut made: Vec<Value> = Vec::new();
    for solid in solids {
        let mut by_look: BTreeMap<String, Part> = BTreeMap::new();
        for (k, face) in solid.faces.iter().enumerate() {
            let look = match solid.painted.get(&k) {
                Some(l) => json!({"material": l.material, "color": l.color, "transparency": l.transparency, "painted": true}),
                None if !solid.secondary && other.is_some_and(|(way, _)| face.normal.dot(*way) > 0.7) => {
                    other.map_or(Value::Null, |(_, look)| look.clone())
                }
                None => json!({"material": solid.material, "color": solid.color, "transparency": solid.transparency}),
            };
            let part = by_look.entry(look.to_string()).or_insert_with(|| Part {
                look,
                positions: Vec::new(),
                indices: Vec::new(),
            });
            let first = (part.positions.len() / 3) as i32;
            let face = cc_geom::Face::new(outward(face), face.normal);
            part.positions.extend(face.verts.iter().flat_map(|v| [v.x, v.y, v.z]));
            for t in face.triangulate() {
                part.indices.extend(t.map(|i| first + i as i32));
            }
        }
        for part in by_look.into_values() {
            let mut look = part.look;
            look["positions"] = out.f64(&part.positions);
            look["indices"] = out.i32(&part.indices);
            look["secondary"] = json!(solid.secondary);
            made.push(look);
        }
    }
    json!(made)
}

fn element(id: Option<ElementId>) -> i32 {
    id.map_or(-1, |e| e.0 as i32)
}

fn flat(points: &[DVec2]) -> Vec<f64> {
    points.iter().flat_map(|p| [p.x, p.y]).collect()
}

/// A drawing in its order: runs of lines of one pen, runs of fills, texts
/// and pictures, in metres of the view (millimetres on a sheet).
pub fn drawing(d: &Drawing2D, out: &mut Buffers) -> Value {
    enum Run {
        Lines { pen: Value, key: String, at: Vec<f64>, of: Vec<i32> },
        Fills { at: Vec<f64>, sizes: Vec<i32>, colors: Vec<i32>, of: Vec<i32>, cut: Vec<i32> },
        One(Value),
    }
    let mut runs: Vec<Run> = Vec::new();
    for prim in &d.prims {
        match prim {
            Prim::Line { a, b, style, element: e, pen } => {
                let p = style.resolve(pen.as_ref());
                let look = json!({"width": p.width, "color": p.color, "dashes": p.dashes});
                let name = look.to_string();
                if !matches!(runs.last(), Some(Run::Lines { key, .. }) if *key == name) {
                    runs.push(Run::Lines { pen: look, key: name, at: Vec::new(), of: Vec::new() });
                }
                if let Some(Run::Lines { at, of, .. }) = runs.last_mut() {
                    at.extend([a.x, a.y, b.x, b.y]);
                    of.push(element(*e));
                }
            }
            Prim::Fill { pts, color, element: e, cut } => {
                if !matches!(runs.last(), Some(Run::Fills { .. })) {
                    runs.push(Run::Fills {
                        at: Vec::new(),
                        sizes: Vec::new(),
                        colors: Vec::new(),
                        of: Vec::new(),
                        cut: Vec::new(),
                    });
                }
                if let Some(Run::Fills { at, sizes, colors, of, cut: cuts }) = runs.last_mut() {
                    at.extend(flat(pts));
                    sizes.push(pts.len() as i32);
                    colors.extend(color.map(i32::from));
                    of.push(element(*e));
                    cuts.push(i32::from(*cut));
                }
            }
            Prim::Text { pos, text, size, anchor, angle, element: e, color, font } => {
                let anchor = match anchor {
                    Anchor::LeftBottom => "left",
                    Anchor::CenterBottom => "center",
                    Anchor::RightBottom => "right",
                    Anchor::Center => "middle",
                };
                runs.push(Run::One(json!({
                    "kind": "text", "at": [pos.x, pos.y], "text": text, "size": size, "anchor": anchor,
                    "angle": angle, "of": element(*e), "color": color,
                    "font": font.as_ref().and_then(|f| serde_json::to_value(&**f).ok()),
                })));
            }
            Prim::Image { origin, u, v, image, element: e, faded } => {
                let data = out.raw(&image.data);
                runs.push(Run::One(json!({
                    "kind": "image", "origin": [origin.x, origin.y], "u": [u.x, u.y], "v": [v.x, v.y],
                    "data": data, "of": element(*e), "faded": faded,
                })));
            }
        }
    }
    let runs: Vec<Value> = runs
        .into_iter()
        .map(|run| match run {
            Run::Lines { pen, at, of, .. } => {
                json!({"kind": "lines", "pen": pen, "at": out.f64(&at), "of": out.i32(&of)})
            }
            Run::Fills { at, sizes, colors, of, cut } => json!({
                "kind": "fills", "at": out.f64(&at), "sizes": out.i32(&sizes),
                "colors": out.i32(&colors), "of": out.i32(&of), "cut": out.i32(&cut),
            }),
            Run::One(v) => v,
        })
        .collect();
    let areas: Vec<Value> =
        d.pick_areas.iter().map(|(pts, e)| json!({"at": out.f64(&flat(pts)), "of": e.0})).collect();
    json!({"runs": runs, "areas": areas, "fit_elements": d.fit_elements, "shadows_left_out": d.shadows_left_out})
}

pub fn table(t: &Table) -> Value {
    let word = |c: &Cell| match c {
        Cell::Text(s) => s.clone(),
        Cell::Key(k) => cc_engine::i18n::tr(k),
    };
    let headers: Vec<String> = t
        .headers
        .iter()
        .enumerate()
        .map(|(i, h)| t.titles.get(i).cloned().flatten().unwrap_or_else(|| cc_engine::i18n::tr(h)))
        .collect();
    let rows: Vec<Value> = t
        .rows
        .iter()
        .map(|r| {
            json!({
                "of": r.element.0, "cells": r.cells.iter().map(word).collect::<Vec<_>>(),
                "heading": r.heading, "footer": r.footer,
            })
        })
        .collect();
    json!({
        "headers": headers, "rows": rows, "totals": t.totals,
        "caption": t.caption.map(cc_engine::i18n::tr),
        "summary": t.summary.as_deref().map(table),
    })
}

/// A sheet as its drawing, in millimetres of its paper, and where each view
/// stands on it.
pub fn sheet(s: &Sheet, out: &mut Buffers) -> Value {
    let placed: Vec<_> = s
        .viewports
        .iter()
        .map(|v| {
            json!({"view": v.view.0, "center": [v.center.x, v.center.y], "half": [v.half.x, v.half.y]})
        })
        .collect();
    json!({"paper": [s.paper.x, s.paper.y], "drawing": drawing(&s.drawing, out), "viewports": placed})
}
