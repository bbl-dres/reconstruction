#!/bin/sh
# sh render.sh a.glb[,b.glb] views.json OUTDIR [view ...]   (run in Git Bash; paths relative to this folder; two Blenders at a time, first come first served)
D=$(cd "$(dirname "$0")" && pwd -W); export BLENDER_USER_RESOURCES="$D/out/blender-profile"; mkdir -p "$BLENDER_USER_RESOURCES" "$D/$3" "$D/out/queue"; cd "$D"; G=$1; J=$2; O="$D/$3"; shift 3
T="$D/out/queue/$(date +%s%N)-$$"; : > "$T"; L=""; trap 'rm -f "$T"; [ -n "$L" ] && rmdir "$L"' EXIT; trap 'exit 1' INT TERM; n=0
while :; do
  touch "$T"; find "$D/out/queue" -type f -mmin +1 -delete 2>/dev/null
  if [ "$(ls "$D/out/queue" | head -1)" = "$(basename "$T")" ]; then for s in "$D/out/render.lock" "$D/out/render2.lock"; do mkdir "$s" 2>/dev/null && { L=$s; break; }; done; fi
  [ -n "$L" ] && break; sleep 1; n=$((n+1)); [ $n -gt 900 ] && { echo "waited 15 minutes for a render slot"; exit 1; }
done; rm -f "$T"; case "$L" in *render2.lock) export RENDER_CPU=1;; esac; py -c "import kit; kit.room_for(3)"
"${BLENDER:-C:/Program Files/Blender Foundation/Blender 5.2/blender.exe}" -b --factory-startup -P render_bl.py -- "$G" "$J" "$O" "$@" 2>&1 | grep -i "BOUNDS\|error\|Traceback" | grep -v HIPEW
