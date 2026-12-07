#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
exec ./app posts:enqueue "${1:?usage: enqueue.sh N}"
