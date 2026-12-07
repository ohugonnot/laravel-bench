#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export GOTOOLCHAIN=go1.27.4
CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o app .
