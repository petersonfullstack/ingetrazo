# CivilCraft's calculations

`civil.js` holds the calculations of [CivilCraft](https://github.com/getcadcraft/civilcraft)
(commit `8b5b574b`, 2026-12-26): the triangulated ground, alignments, vertical
profiles, corridors, junctions, pads, cross sections, volumes, parcels and
LandXML. CivilCraft is © 2026 The Data Design Group, Inc., Apache License 2.0
(`LICENSE`, `NOTICE`). The names are its owner's; IngeTrazo is not made or
endorsed by them.

Changed here, as the license asks to say: the modules are joined in one file and
their syntax lowered to ECMAScript 2015 for Qt's JavaScript engine, with what that
engine lacks put before them (`before.js`), and nothing else; none of their screens
are in it. `words.json` has the messages they give, from their language files (but the
name of the program on the sheets). `host.js` is ours: it answers the calls of
`core/civil.py`. Its `site()` follows `designItems()` and
`junctionCornerPieces()` of CivilCraft's `project.js`.

Joined in it too: Delaunator 5.1.0 (ISC, © 2021 Mapbox) and robust-predicates
3.0.3 (Unlicense).

To make it again: `bash vendor/civilcraft/build.sh <clone of civilcraft> <node_modules
with delaunator and robust-predicates> <esbuild>`.
