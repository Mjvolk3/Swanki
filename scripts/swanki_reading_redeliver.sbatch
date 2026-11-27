#!/usr/bin/env bash
#
# scripts/swanki_reading_redeliver.sbatch
# [[scripts.swanki_reading_redeliver]]
# https://github.com/Mjvolk3/Swanki/tree/main/scripts/swanki_reading_redeliver.sbatch
#
# Deliver a regenerated reading track without losing a paper's other tracks.
#
# A reading-only regen (`mode=audio_only audio=reading`) writes a directory that
# holds only the reading. Zotero delivery replaces a paper's whole bundle, so
# delivering that directory would drop the cards, summary and lecture. This job
# instead moves the new reading into the paper's last full output directory
# (the old reading is kept beside it under `_superseded_<timestamp>/`), re-syncs
# that directory to Zotero, then refreshes ABS. Needs no GPU.
#
#   SWANKI_REDELIVER_KEY     citation key
#   SWANKI_REDELIVER_FULL    last full output directory (holds apkg + tracks)
#   SWANKI_REDELIVER_PREFIX  audio prefix of the files in that directory
#   SWANKI_REDELIVER_REGEN   output_dir base name of the regen run; the newest
#                            `$SWANKI_DATA/<base>*` directory is used
#
#SBATCH --job-name=swanki-redeliver
#SBATCH --partition=main
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=02:00:00
#SBATCH --output=/home/michaelvolk/.swanki-queue/logs/slurm-redeliver-%j.log

set -euo pipefail

REPO="${SWANKI_REPO:-$HOME/Documents/projects/Swanki}"
CONDA_SH="${SWANKI_CONDA_SH:-$HOME/miniconda3/etc/profile.d/conda.sh}"
key="$SWANKI_REDELIVER_KEY"
full="$SWANKI_REDELIVER_FULL"
prefix="$SWANKI_REDELIVER_PREFIX"
regen_base="$SWANKI_REDELIVER_REGEN"

set +u
# shellcheck disable=SC1090
source "$CONDA_SH"
conda activate swanki
set -u
cd "$REPO"
set -a
# shellcheck disable=SC1091
source .env
set +a

regen="$(find "$SWANKI_DATA" -maxdepth 1 -name "${regen_base}*" -type d -printf '%T@ %p\n' \
            | sort -rn | head -1 | cut -d' ' -f2-)"
[ -n "$regen" ] || { echo "ERROR: no regen dir $SWANKI_DATA/${regen_base}*" >&2; exit 1; }
new_mp3="$(find "$regen" -maxdepth 1 -name '*-reading-audio.mp3' | head -1)"
[ -n "$new_mp3" ] || { echo "ERROR: no reading mp3 in $regen" >&2; exit 1; }
[ -d "$full" ] || { echo "ERROR: full output dir missing: $full" >&2; exit 1; }
echo "[redeliver] $key: $new_mp3 -> $full"

# Keep the superseded reading; nothing is deleted.
old="$full/_superseded_$(date +%Y%m%dT%H%M)"
mkdir "$old"
for item in "$prefix-reading-audio.mp3" full_read reading_chunks \
            reading-correctness-assessment.json reading-source-checks.json; do
    [ -e "$full/$item" ] && mv "$full/$item" "$old/"
done

cp "$new_mp3" "$full/$prefix-reading-audio.mp3"
for item in full_read reading_chunks reading-correctness-assessment.json \
            reading-source-checks.json; do
    [ -e "$regen/$item" ] && cp -r "$regen/$item" "$full/"
done

python - "$key" "$full" "$prefix" <<'PY'
import sys
from pathlib import Path

from pyzotero import _client as _pyz

_pyz.DEFAULT_TIMEOUT = 180

from swanki.sync.zotero import sync_to_zotero

key, full, prefix = sys.argv[1:4]
sync_to_zotero(citation_key=key, output_dir=Path(full), audio_prefix=prefix)
print(f"[redeliver] zotero bundle replaced for {key}")
PY

# ABS reads from Zotero; a per-paper flag keeps concurrent finalizers apart.
dirty="$HOME/.swanki-queue/abs-dirty-redeliver-$key"
touch "$dirty"
SWANKI_ABS_DIRTY="$dirty" sbatch --parsable --export=ALL \
    --dependency=singleton "$REPO/scripts/swanki_finalize_abs.sbatch"
echo "[redeliver] DONE $key (zotero replaced; abs finalizer submitted)"
