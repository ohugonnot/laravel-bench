#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
../laravel-php/prepare.sh
docker build -t bench-php-fpm:8.6 .
docker pull -q nginx:1.29-alpine >/dev/null
