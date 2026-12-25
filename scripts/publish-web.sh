#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"/../frontend
root=$(realpath ../..)
# Publish a built tree as a unit. Existing players may still need a previous async chunk.
npm run build
dest="$root/releases/$(git rev-parse --short HEAD)-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$dest"
cp -a dist/. "$dest/"
if [[ -d "$root/releases/current/assets" ]]; then
  find "$root/releases/current/assets" -type f -mmin -1440 -exec cp --update=none -p {} "$dest/assets/" \;
fi
ln -s "$(basename "$dest")" "$root/releases/.next-$$"
mv -Tf "$root/releases/.next-$$" "$root/releases/current"
