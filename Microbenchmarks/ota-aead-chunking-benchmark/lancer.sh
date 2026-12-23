#!/usr/bin/env bash
# Lance les deux expériences pour un côté :  ./lancer.sh oem   ou   ./lancer.sh tcu
# Les options suivantes vont à campagne.py :  ./lancer.sh tcu --cpu 2
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
role="${1:-}"
[[ "$role" == oem || "$role" == tcu ]] || { echo "Usage : $0 oem|tcu [options de campagne.py]" >&2; exit 2; }
shift
PY="${PYTHON:-python3}"
"$PY" test_crypto.py
for experience in gcm_ccm chunking; do
  "$PY" campagne.py --experience "$experience" --role "$role" "$@"
done
