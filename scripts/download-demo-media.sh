#!/usr/bin/env bash
set -euo pipefail

project_dir=$(cd -- "$(dirname -- "$0")/.." && pwd)
output_dir="$project_dir/demo-media"
mkdir -p "$output_dir"
download_dir=$(mktemp -d)
trap 'rm -rf -- "$download_dir"' EXIT

download_clip() {
  archive_path=$1
  filename=$2
  offset=$3
  if [[ -s "$output_dir/$filename.mp4" ]]; then
    printf 'Using existing %s\n' "$output_dir/$filename.mp4"
    return
  fi
  curl --fail --location --retry 2 --max-time 240 \
    "https://upload.wikimedia.org/wikipedia/commons/transcoded/$archive_path" \
    --output "$download_dir/source.webm"
  ffmpeg -hide_banner -loglevel error -y -ss "$offset" -i "$download_dir/source.webm" \
    -t 420 -c:v libx264 -preset fast -crf 24 -c:a aac -movflags +faststart \
    "$download_dir/clip.mp4"
  mv -- "$download_dir/clip.mp4" "$output_dir/$filename.mp4"
  printf 'Prepared %s\n' "$output_dir/$filename.mp4"
}

download_clip \
  'b/b6/FOIA_Advisory_Committee_Meeting.webm/FOIA_Advisory_Committee_Meeting.webm.240p.vp9.webm' \
  foia-advisory-2024 00:07:50
download_clip \
  '7/7c/Seventh_Meeting_of_the_National_Space_Council.webm/Seventh_Meeting_of_the_National_Space_Council.webm.240p.vp9.webm' \
  national-space-council-2020 00:56:00

full_meeting="$output_dir/wichita-falls-council-2024.mp4"
if [[ ! -s "$full_meeting" ]]; then
  curl --fail --location --retry 2 --max-time 240 \
    'https://archive.org/download/cowftx-Special_City_Council_Meeting_December_23_2024/Special_City_Council_Meeting_December_23_2024.mp4' \
    --output "$download_dir/full-meeting.mp4"
  mv -- "$download_dir/full-meeting.mp4" "$full_meeting"
  printf 'Prepared %s\n' "$full_meeting"
else
  printf 'Using existing %s\n' "$full_meeting"
fi
