#!/usr/bin/env bash
set -euo pipefail
if [[ $(id -u) != 0 ]]; then
    echo 'Run with sudo, or wsl -d <distribution> -u root --exec bash system-deps.sh' >&2
    exit 1
fi
apt-get -o Acquire::ForceIPv4=true -o Acquire::Retries=2 update -q
DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends \
    build-essential libboost-program-options-dev git curl ca-certificates python3 r-base-core \
    libuv1-dev pkg-config
