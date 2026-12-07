#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../laravel-php"
# Same PHP 8.6 as the servers, not the host CLI.
exec ./frankenphp php-cli artisan queue:work "$@"
