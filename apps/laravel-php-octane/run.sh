#!/usr/bin/env bash
# exec chain: php artisan (Octane) spawns the frankenphp binary as a child and stops it on SIGTERM/SIGINT.
# The listening process is the child frankenphp, not this PID.
set -euo pipefail
cd "$(dirname "$0")/../laravel-php"
exec php artisan octane:frankenphp --workers=8 --max-requests=10000 --port=8104
