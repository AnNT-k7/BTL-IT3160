#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
export R_LIBS_USER="$ROOT/r-library"
exec "$ROOT/r-library/irace/bin/irace" "$@"
