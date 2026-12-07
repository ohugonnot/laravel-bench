#!/usr/bin/env bash
# Starts PostgreSQL 18 pinned to physical cores 4-7 (PG_CPUS overrides) and (re)creates one database per stack from a template.
set -euo pipefail
cd "$(dirname "$0")"

if ! docker ps --format '{{.Names}}' | grep -qx bench-pg; then
  docker rm -f bench-pg >/dev/null 2>&1 || true
  docker run -d --name bench-pg --cpuset-cpus="${PG_CPUS:-8-15}" --memory=4g -p 127.0.0.1:55432:5432 \
    -e POSTGRES_USER=bench -e POSTGRES_PASSWORD=bench -e POSTGRES_DB=postgres \
    postgres:18 -c max_connections=400 -c shared_buffers=1GB -c effective_cache_size=3GB \
    -c synchronous_commit=on -c log_min_messages=warning >/dev/null
  until docker exec bench-pg pg_isready -U bench -q; do sleep 0.5; done
  sleep 1
fi

psql_() { PGPASSWORD=bench psql -h 127.0.0.1 -p 55432 -U bench -v ON_ERROR_STOP=1 -q "$@"; }

if [[ "${1:-}" == "--reset" ]] || ! psql_ -d postgres -tAc "select 1 from pg_database where datname='bench_tpl'" | grep -q 1; then
  psql_ -d postgres -c "DROP DATABASE IF EXISTS bench_tpl WITH (FORCE)"
  psql_ -d postgres -c "CREATE DATABASE bench_tpl"
  psql_ -d bench_tpl -f schema.sql
fi

for db in bench_lgo bench_lrs bench_php bench_std; do
  if [[ "${1:-}" == "--reset" ]] || ! psql_ -d postgres -tAc "select 1 from pg_database where datname='$db'" | grep -q 1; then
    psql_ -d postgres -c "DROP DATABASE IF EXISTS $db WITH (FORCE)"
    psql_ -d postgres -c "CREATE DATABASE $db TEMPLATE bench_tpl"
  fi
done
echo "bench-pg ready on 127.0.0.1:55432"
