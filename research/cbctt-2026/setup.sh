#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
WITH_TUNING=1
if [[ ${1:-} == --without-tuning ]]; then WITH_TUNING=0; fi
for tool in g++ make git curl python3; do
    command -v "$tool" >/dev/null || { echo "Missing $tool; run system-deps.sh as root" >&2; exit 1; }
done
test -f /usr/include/boost/program_options.hpp || {
    echo 'Missing Boost.Program_options; run system-deps.sh as root' >&2; exit 1;
}
mkdir -p "$ROOT/vendor" "$ROOT/build/bin" "$ROOT/downloads"
mapfile -t PINS < <(python3 - "$ROOT/sources.lock.json" <<'PY'
import json, sys
x = json.load(open(sys.argv[1]))
for k in ('solver', 'easylocal'):
    print(x[k]['url'])
    print(x[k]['commit'])
print(x['irace']['url'])
print(x['irace']['sha256'])
PY
)
checkout() {
    local target=$1 url=$2 revision=$3
    if [[ ! -d "$target/.git" ]]; then
        git init "$target"
        git -C "$target" remote add origin "$url"
        git -C "$target" fetch --depth 1 origin "$revision"
        git -C "$target" checkout --detach FETCH_HEAD
    fi
    [[ $(git -C "$target" rev-parse HEAD) == "$revision" ]] || {
        echo "Revision mismatch at $target; preserve and review that checkout before retrying" >&2; exit 1;
    }
    # A checkout created by Windows Git can contain CRLF; compare canonical text.
    git -c core.autocrlf=true -C "$target" diff --quiet -- . ':(exclude)instances'
    git -c core.autocrlf=true -C "$target" diff --cached --quiet -- . ':(exclude)instances'
}
checkout "$ROOT/vendor/cb-ctt" "${PINS[0]}" "${PINS[1]}"
checkout "$ROOT/vendor/easylocal-3" "${PINS[2]}" "${PINS[3]}"
python3 "$ROOT/dataset_paths.py" --install "$ROOT/vendor/cb-ctt"
# Keep source code in vendor; instances live only in data-collected.
git -c core.autocrlf=true -C "$ROOT/vendor/cb-ctt" sparse-checkout set --no-cone '/*' '!/instances/'
# The author's no_output branch is header-only for this solver. Its Makefile
# links only Boost.Program_options; no global EasyLocal installation is needed.
make -C "$ROOT/vendor/cb-ctt/src" -j"${BUILD_JOBS:-2}" "EASYLOCAL=$ROOT/vendor/easylocal-3"
cp "$ROOT/vendor/cb-ctt/src/ctt.exe" "$ROOT/build/bin/ctt"
if [[ $WITH_TUNING == 1 ]]; then
    command -v Rscript >/dev/null || { echo 'Missing R; run system-deps.sh as root' >&2; exit 1; }
    archive="$ROOT/downloads/irace_4.2.0.tar.gz"
    if [[ ! -f "$archive" ]]; then
        curl -fL --connect-timeout 20 --max-time 180 "${PINS[4]}" -o "$archive"
    fi
    printf '%s  %s\n' "${PINS[5]}" "$archive" | sha256sum -c -
    Rscript "$ROOT/install-irace.R" "$ROOT"
fi
python3 "$ROOT/record_environment.py"
echo "Scheduling solver ready: $ROOT/build/bin/ctt"
