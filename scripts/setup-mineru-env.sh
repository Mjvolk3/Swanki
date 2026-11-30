#!/usr/bin/env bash
# scripts/setup-mineru-env.sh
# [[scripts.setup-mineru-env]]
#
# Create (or update) the isolated `swanki-mineru` conda env for MinerU 4.x OCR,
# then download and verify the model weights into
# $SWANKI_DATA/models/mineru/home. Idempotent.
#
#   bash scripts/setup-mineru-env.sh            # tier standard (also serves advanced)
#   MINERU_TIER=basic bash scripts/setup-mineru-env.sh
set -euo pipefail

ENV_NAME="${MINERU_ENV_NAME:-swanki-mineru}"
TIER="${MINERU_TIER:-standard}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REQ_FILE="${REPO_ROOT}/env/swanki-mineru-requirements.txt"

if [[ -z "${SWANKI_DATA:-}" ]]; then
  echo "ERROR: SWANKI_DATA is not set; source your .env first." >&2
  exit 1
fi

# Resolve a conda/mamba frontend.
if command -v mamba >/dev/null 2>&1; then
  CONDA="mamba"
elif command -v conda >/dev/null 2>&1; then
  CONDA="conda"
else
  echo "ERROR: neither mamba nor conda found on PATH." >&2
  exit 1
fi

if "${CONDA}" env list | grep -qE "^${ENV_NAME}\s"; then
  echo "Env '${ENV_NAME}' already exists; updating deps."
else
  echo "Creating env '${ENV_NAME}' (python=3.11)."
  "${CONDA}" create -y -n "${ENV_NAME}" python=3.11
fi

"${CONDA}" run -n "${ENV_NAME}" pip install -r "${REQ_FILE}"

# Same environment swanki/ocr/mineru.py gives the worker: weights and config
# under SWANKI_DATA (never ~/.mineru), telemetry off, and no xet -- the xet CDN
# is unreachable from gilahyper and a download over it retries forever.
export MINERU_HOME="${SWANKI_DATA}/models/mineru/home"
export HF_HOME="${SWANKI_DATA}/models/mineru/hf_cache"
export MINERU_MODEL_SOURCE=huggingface
export MINERU_MODEL_SMALL_BACKEND=torch
export MINERU_MODEL_VLM_ENGINE=llama-cpp
export MINERU_TELEMETRY_DISABLED=1
export HF_HUB_DISABLE_TELEMETRY=1
export HF_HUB_DISABLE_XET=1
mkdir -p "${MINERU_HOME}" "${HF_HOME}"

"${CONDA}" run -n "${ENV_NAME}" mineru-kit models download --tier "${TIER}" --source huggingface
"${CONDA}" run -n "${ENV_NAME}" mineru-kit models verify --tier "${TIER}"

echo
echo "MinerU $("${CONDA}" run -n "${ENV_NAME}" python -c 'import mineru.version as v; print(v.__version__)') ready."
echo "Models: ${MINERU_HOME}/models"
echo "Run a paper: swanki ... ocr=mineru   (tier: swanki/conf/ocr/mineru.yaml)"
