#!/usr/bin/env bash
# Usage: bench/profile.sh <stack> <binary> <port> <out-prefix> [app args...]
# CPU profile of one stack under the list load at 200 req/s, same CPU layout as the campaign.
# Needs samply (cargo install samply). The binary must keep its symbols: build it without -ldflags="-s -w"
# for Go, and with CARGO_PROFILE_RELEASE_DEBUG=line-tables-only RUSTFLAGS="-C force-frame-pointers=yes" for Rust.
set -euo pipefail
stack=$1 bin=$2 port=$3 out=$4
B=$(cd "$(dirname "$0")/.." && pwd)
cd "$B/apps/$stack"
[ -f ./env.sh ] && source ./env.sh
taskset -c 0-7 samply record --save-only --unstable-presymbolicate -o "$out.json.gz" -- "$bin" "${@:5}" > "$out.app.log" 2>&1 &
pid=$!
for _ in $(seq 100); do curl -sf "http://127.0.0.1:$port/health" >/dev/null && break; sleep 0.2; done
sleep 2
url="http://127.0.0.1:$port/api/posts\\?page=[1-9][0-9]?"
taskset -c 16-23 "$B/tools/oha" --no-tui -z 5s -c 256 -q 200 --latency-correction --rand-regex-url "$url" >/dev/null
taskset -c 16-23 "$B/tools/oha" --no-tui -z 30s -c 256 -q 200 --latency-correction --rand-regex-url "$url" >/dev/null
# samply does not forward SIGINT: stop the app itself, samply writes the profile once its child exits.
pkill -INT -P "$pid"
wait "$pid" || true
