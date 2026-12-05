#!/usr/bin/env bash
# Export docs/architecture/architecture.drawio to an animated, editable SVG.
#
# Uses the headless draw.io image (it runs as root inside the container) and
# inlines the icon images so the SVG renders on GitHub. It then
# strips draw.io's per-label PNG fallbacks: browsers render the HTML labels, and
# the fallbacks would make the SVG ~12x larger. The diagram stays embedded, so
# the SVG opens in draw.io for editing.
set -euo pipefail

dir="$(cd "$(dirname "$0")/../docs/architecture" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp "$dir/architecture.drawio" "$tmp/"
chmod 777 "$tmp"

docker run --rm --shm-size=1g -v "$tmp":/data rlespinasse/drawio-desktop-headless \
  -x -f svg --embed-diagram --embed-svg-images -o /data/architecture.drawio.svg /data/architecture.drawio

python3 -I - "$tmp/architecture.drawio.svg" "$dir/architecture.drawio.svg" <<'PY'
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
svg = open(src, encoding="utf-8").read()
svg, n = re.subn(r'<image [^>]*?xlink:href="data:image/png[^"]*"[^>]*?/>', "", svg)
if "@keyframes" not in svg:
    sys.exit("export lost the flow animation")
open(dst, "w", encoding="utf-8").write(svg)
print(f"wrote {dst}: {len(svg)} bytes, {n} label fallbacks removed")
PY
