#!/bin/sh
set -eu
nili=${NILI:-nili}
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Nili resolves local imports from the entry file's directory.
cp -R "$root/src" "$tmp/src"
cp "$root/examples/rest_api.nili" "$tmp/rest_api.nili"
"$nili" run "$tmp/rest_api.nili" "$@"
