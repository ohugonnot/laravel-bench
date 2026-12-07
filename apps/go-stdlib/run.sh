#!/usr/bin/env bash
# The server is the process: exec replaces this shell.
set -euo pipefail
cd "$(dirname "$0")"
./app migrate
exec ./app serve
