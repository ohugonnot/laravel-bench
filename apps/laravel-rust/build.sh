#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
cargo build --release
# Creates only the framework's own tables (jobs, failed_jobs, batches); users/posts/comments stay untouched.
./target/release/laravel-rust-bench migrate --force
