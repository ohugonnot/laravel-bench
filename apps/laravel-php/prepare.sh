#!/usr/bin/env bash
# Production build shared by laravel-php-fpm and laravel-php-octane (one code base, one database).
set -euo pipefail
cd "$(dirname "$0")"

# Throwaway key: this repo is a public benchmark, nothing here is a secret.
cat > .env <<'ENV'
APP_NAME=bench
APP_ENV=production
APP_KEY=base64:YmVuY2gtbGFyYXZlbC1waHAtbm90LWEtc2VjcmV0ISE=
APP_DEBUG=false
APP_URL=http://127.0.0.1

LOG_CHANNEL=stderr
LOG_LEVEL=error

DB_CONNECTION=pgsql
DB_HOST=127.0.0.1
DB_PORT=55432
DB_DATABASE=bench_php
DB_USERNAME=bench
DB_PASSWORD=bench

QUEUE_CONNECTION=database
SESSION_DRIVER=array
CACHE_STORE=array
OCTANE_SERVER=frankenphp
ENV

composer install --no-dev -o --no-interaction 2>&1 | grep -v 'Deprecation Notice' || true
php artisan optimize:clear --no-interaction
php artisan migrate --force --no-interaction
php artisan config:cache
php artisan route:cache
php artisan event:cache
