#!/usr/bin/env bash
# Process tree: this script -> docker CLI -> containers bench-php-fpm (php-fpm, 127.0.0.1:9103) and
# bench-php-nginx (nginx, :8103). Stays in the foreground; Ctrl-C or SIGTERM removes both containers.
set -euo pipefail
cd "$(dirname "$0")"

CPUSET="${CPUSET:-0-7}"
APP="$(cd ../laravel-php && pwd)"
NGINX_CONF="$(mktemp)"
sed "s|__APP__|$APP|g" nginx.conf.template > "$NGINX_CONF"

cleanup() {
  docker rm -f bench-php-nginx bench-php-fpm >/dev/null 2>&1 || true
  rm -f "$NGINX_CONF"
}
trap cleanup EXIT
trap 'exit 143' INT TERM

docker rm -f bench-php-nginx bench-php-fpm >/dev/null 2>&1 || true

docker run -d --name bench-php-fpm --network host --cpuset-cpus "$CPUSET" \
  -v "$APP:$APP:ro" bench-php-fpm:8.6 >/dev/null
docker run -d --name bench-php-nginx --network host --cpuset-cpus "$CPUSET" \
  -v "$APP:$APP:ro" -v "$NGINX_CONF:/etc/nginx/nginx.conf:ro" nginx:1.29-alpine >/dev/null

docker logs -f bench-php-fpm 2>&1 &
docker logs -f bench-php-nginx 2>&1 &
echo "php-fpm + nginx up on :8103 (cpuset $CPUSET)"

# Leave as soon as either container stops.
docker wait bench-php-fpm >/dev/null &
docker wait bench-php-nginx >/dev/null &
wait -n %3 %4
