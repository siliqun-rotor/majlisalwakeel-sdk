#!/usr/bin/env bash
# Unpacks every built package in a folder and runs the public-surface guard over each.
#   scripts/check_artifacts.sh dist
set -euo pipefail

dist="${1:?usage: check_artifacts.sh <folder with .tgz, .whl and .tar.gz>}"
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$dist/unpacked"
rm -rf "$out"
count=0

for file in "$dist"/*.tgz "$dist"/*.tar.gz "$dist"/*.whl; do
  [ -e "$file" ] || continue
  target="$out/$(basename "$file")"
  mkdir -p "$target"
  case "$file" in
    *.whl) python3 -m zipfile -e "$file" "$target" ;;
    *) tar -xzf "$file" -C "$target" ;;
  esac
  echo "== $(basename "$file")"
  python3 "$root/guard/public_surface_guard.py" --root "$target"
  count=$((count + 1))
done

if [ "$count" -lt 3 ]; then
  echo "expected a .tgz, a .whl and a .tar.gz in $dist, found $count package(s)" >&2
  exit 1
fi
