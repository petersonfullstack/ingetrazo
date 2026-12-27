#!/bin/bash
# build.sh <clone of civilcraft> <node_modules with delaunator, robust-predicates> <esbuild>
set -e
here=$(cd "$(dirname "$0")" && pwd); win() { cygpath -m "$1" 2>/dev/null || echo "$1"; }
"$3" "$(win "$here/host.js")" --bundle --format=iife --global-name=civil --target=es2015 --legal-comments=none \
  "--alias:app=$(win "$1")/app" "--alias:delaunator=$(win "$2")/delaunator" "--alias:robust-predicates=$(win "$2")/robust-predicates" \
  "--outfile=$(win "$here/civil.js")" --log-level=warning
cat "$here/before.js" "$here/civil.js" > "$here/civil.tmp" && mv "$here/civil.tmp" "$here/civil.js"
