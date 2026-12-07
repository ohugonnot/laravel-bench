#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
exec ./target/release/laravel-rust-bench posts:enqueue "${1:?usage: enqueue.sh N}"
