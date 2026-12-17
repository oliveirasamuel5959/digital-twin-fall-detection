#!/usr/bin/env bash
# Sample CPU and memory of the stack's containers into <bench-dir>/resources.csv (spec/09 I6).
# Usage: ./scripts/sample-docker-stats.sh data/bench/<name>/ [interval-seconds]; stop with Ctrl-C.
set -euo pipefail

out="${1:?usage: $0 <bench-dir> [interval-seconds]}"
interval="${2:-5}"
cd_root="$(dirname "$0")/.."
mkdir -p "$out"
file="${out%/}/resources.csv"
[ -s "$file" ] || echo "epoch_s,container,cpu_percent,mem_usage" > "$file"

echo "sampling every ${interval}s into $file" >&2
while true; do
  # Only this project's containers; memory is "<used> / <limit>".
  ids="$(cd "$cd_root" && docker compose ps -q)"
  if [ -n "$ids" ]; then
    now="$(date +%s)"
    # shellcheck disable=SC2086
    docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' $ids \
      | sed "s/^/${now},/" >> "$file"
  fi
  sleep "$interval"
done
