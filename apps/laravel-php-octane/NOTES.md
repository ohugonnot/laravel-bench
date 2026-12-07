# laravel-php-octane (port 8104, database bench_php)

Shared code base, idiomatic choices and gotchas: `../laravel-php/NOTES.md`. This file covers what is specific to Octane + FrankenPHP.

## Versions

- Laravel 13.45.0, laravel/octane 2.26.0, FrankenPHP v1.14.1 (Caddy 2.11.9) running **PHP 8.6.0**
- FrankenPHP embeds PHP 8.6.0; laravel-php-fpm uses the `php:8.6-fpm` image so both run the same PHP. The queue worker and `enqueue.sh` run `frankenphp php-cli` (PHP 8.6.0).

## Setup

- `build.sh`: `../laravel-php/prepare.sh`, then `php artisan octane:install --server=frankenphp --no-interaction` unless `apps/laravel-php/frankenphp` already exists. The install downloads a 187 MB binary into `apps/laravel-php/frankenphp` (gitignored) and publishes `config/octane.php` (stock, untouched).
- `run.sh`: `exec php artisan octane:frankenphp --workers=8 --max-requests=10000 --port=8104`, on the host. Process tree: `php artisan` (the PID of run.sh) spawns `frankenphp run -c vendor/laravel/octane/...Caddyfile` (the process that listens, about 68 threads). SIGTERM to the artisan PID stops both cleanly (checked). Octane binds 127.0.0.1 by default.
- FrankenPHP ships pdo_pgsql and opcache enabled; `opcache.validate_timestamps` is 1 in its CLI, which does not matter for long-lived workers.
- Database connections are per worker (8), kept open between requests.
- HTTP/2 and HTTP/3 warnings at startup are expected (plain HTTP, no TLS).
- Octane logs (including Laravel error traces) go to the terminal that runs `run.sh`: with `--workers=8` and the naive-sort probe, a 500 prints a full stack trace per hit.

## Observed probe outputs (`/probe/naive-sort`, Accept: application/json)

| col | status | body | process survived |
|-----|--------|------|------------------|
| `votes` | 200 | `{"id":500}` | yes |
| `vots` | 500 | `{"message": "Server Error"}` | yes, same workers keep serving |
| `id; DROP TABLE x` | 500 | `{"message": "Server Error"}` | yes |

Same behavior as php-fpm: Laravel quotes the column (`order by "id; DROP TABLE x" asc`), so it is an unknown column, not injection.

## Verification

`python3 bench/contract.py http://127.0.0.1:8104` prints OK on a fresh `bench_php`. `./enqueue.sh 1000` then `./worker.sh --stop-when-empty` drained `jobs` to 0. `worker.sh` forwards its arguments to `queue:work`; without arguments it runs until stopped.

fpm and Octane share one database: reset `bench_php` between contract runs (see `../laravel-php/NOTES.md`).
