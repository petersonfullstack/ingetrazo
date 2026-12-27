// SPDX-License-Identifier: Apache-2.0
// What the calls of host.js and of the host-*.js share: the grounds that were sent, by name.
import * as tin from 'app/tin.js';
import { buildAlignment } from 'app/alignment.js';

export const U = 'm';
export const xyz = (p) => [p.x, p.y, p.z];
export const xy = (p) => ({ x: p[0], y: p[1] });
export const P3 = (a) => ({ x: a[0], y: a[1], z: a[2] });
export const faces = (pts, tris) => tin.surfaceFromFaces({ pts: pts.map(P3), faces: tris }).surface;
export const grounds = new Map();   // name → surface: what was sent once is asked about many times
export const alignmentOf = (r) => buildAlignment({ pis: r.pis, start: Number(r.start) || 0 });
/** A map as pairs, for JSON. */
export const listed = (m) => Object.fromEntries([...m]);
