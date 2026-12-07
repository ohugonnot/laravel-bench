# laravel-php-fpm (port 8103, database bench_php)

Shared code base, idiomatic choices and gotchas: `../laravel-php/NOTES.md`. This file covers what is specific to php-fpm + nginx.

## Versions

- Laravel 13.45.0, PHP 8.6.0 (`php:8.6-fpm` image, extension added: pdo_pgsql; OPcache is built in since PHP 8.5), nginx 1.29-alpine. Same PHP as the FrankenPHP binary used by Octane.
- The queue worker and `enqueue.sh` run `frankenphp php-cli` (PHP 8.6.0), like Octane. The queue is measured once, under laravel-php-octane.

## Setup

- `build.sh`: `../laravel-php/prepare.sh` (composer, caches, migrations), then `docker build -t bench-php-fpm:8.6 .`, then pulls the nginx image.
- `run.sh`: two containers, both `--network host` and `--cpuset-cpus "$CPUSET"` (default `0-7`): `bench-php-fpm` (php-fpm on 127.0.0.1:9103) and `bench-php-nginx` (nginx on :8103). Names are fixed because the harness samples their cgroups. Process tree: run.sh -> docker CLI -> containers; run.sh stays in the foreground, exits when either container stops, and a trap (EXIT/INT/TERM) removes both containers. Checked with SIGTERM: both gone.
- The code base is mounted read-only at its host path (`-v $APP:$APP:ro`) in both containers. Same path on purpose: `config:cache` and `route:cache` bake absolute host paths. Nothing needs to write (logs go to stderr), so no writable mount was needed.
- php-fpm: `pm = static`, `pm.max_children = 16` (16 workers confirmed with `docker top`), `catch_workers_output = yes` so PHP errors reach `docker logs`. `pm.max_requests` is left at 0.
- opcache: `validate_timestamps=0`, 256 MB, 20000 files, realpath cache 4 MB. `php.ini-production` copied as php.ini. No preload. JIT not configured (off by default).
- nginx: the documented Laravel config (`try_files` + `location ~ \.php$`), `access_log off`, `worker_processes auto` (follows the cpuset). Host path is injected by `sed` into a temp copy of `nginx.conf.template` at run time. No fastcgi keepalive to php-fpm (not part of the stock config), so each request opens a new FastCGI connection on loopback.
- Each request opens its own PostgreSQL connection (no persistent PDO, the Laravel default), up to 16 at once.

## Observed probe outputs (`/probe/naive-sort`, Accept: application/json)

| col | status | body | process survived |
|-----|--------|------|------------------|
| `votes` | 200 | `{"id":500}` | yes |
| `vots` | 500 | `{"message": "Server Error"}` | yes, workers keep answering (repeated 5 times then `/health` 200) |
| `id; DROP TABLE x` | 500 | `{"message": "Server Error"}` | yes |

The error goes to the log as `QueryException ... order by "vots" asc limit 1`. Laravel quotes the identifier, so the hostile value is just another missing column and no second statement is ever sent. The 500 body hides the SQL because APP_DEBUG=false.

## Verification

`python3 bench/contract.py http://127.0.0.1:8103` prints OK on a fresh `bench_php`. `./enqueue.sh 1000` then `./worker.sh --stop-when-empty` drained `jobs` to 0 in about 25 s (1000 jobs, one worker, `failed_jobs` empty). `worker.sh` forwards its arguments to `queue:work`; without arguments it runs until stopped.
