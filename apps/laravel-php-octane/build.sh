#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
../laravel-php/prepare.sh
# Downloads the FrankenPHP binary into apps/laravel-php/frankenphp; skipped when already there.
[ -x ../laravel-php/frankenphp ] || (cd ../laravel-php && php artisan octane:install --server=frankenphp --no-interaction)
