#!/usr/bin/env bash
# Download the example meetings listed in meeting-recordings/catalog.json.
# Pass catalog numbers to choose some of them, such as: 01 02
set -euo pipefail

output_dir=$(cd -- "$(dirname -- "$0")/../meeting-recordings" && pwd)
download_dir=$(mktemp -d)
trap 'rm -rf -- "$download_dir"' EXIT

while IFS=$'\t' read -r -u 3 file url start seconds; do
  if (( $# )) && [[ " $* " != *" ${file%%-*} "* ]]; then
    continue
  fi
  if [[ -s "$output_dir/$file" ]]; then
    printf 'Already here: %s\n' "$file"
    continue
  fi
  printf 'Downloading %s\n' "$file"
  curl --fail --location --retry 2 --max-time 900 --no-progress-meter "$url" --output "$download_dir/source"
  if (( start )); then
    ffmpeg -nostdin -hide_banner -loglevel error -y -ss "$start" -i "$download_dir/source" \
      -t "$seconds" -c:v libx264 -preset fast -crf 24 -c:a aac -movflags +faststart \
      "$download_dir/clip.mp4"
    mv -- "$download_dir/clip.mp4" "$download_dir/source"
  fi
  mv -- "$download_dir/source" "$output_dir/$file"
done 3< <(python3 -c '
import json, sys
for e in json.load(open(sys.argv[1], encoding="utf-8")):
    print(e["file"], e["download"], e.get("start", 0), e["seconds"], sep="\t")
' "$output_dir/catalog.json")
