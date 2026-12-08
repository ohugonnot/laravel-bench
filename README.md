# laravel-bench

*[Version française](README.fr.md)*

The same small blog API written five times: **Laravel Go** (beta), **Laravel Rust** (beta), **Laravel PHP** behind php-fpm and behind Octane, and **plain Go** with `net/http` and `pgx`. Every stack talks to the same PostgreSQL data and is measured the same way: requests per second, latency, CPU per request (app and database), memory, queue throughput, code to write, build times.

The question behind it: Laravel's announcement promises "an order-of-magnitude jump in performance over Laravel PHP" and "very similar real-world speed and throughput" to Laravel Rust. Is that true on an API that reads and writes a database, and what does the framework cost next to no framework at all?

## Results

Medians of 3 repetitions, full table in [results/SUMMARY.md](results/SUMMARY.md).

| | Laravel Go | Laravel Rust | Laravel PHP Octane | Laravel PHP-FPM | Plain Go |
|---|---|---|---|---|---|
| Post list, peak req/s | 7,367 | 8,247 | 1,606 | 618 | 11,414 |
| Post list p99 at 200 req/s | 1.9 ms | 1.6 ms | 7.1 ms | 15.8 ms | 1.3 ms |
| App CPU per list request at 200 req/s | 1.05 ms | 0.40 ms | 2.82 ms | 7.81 ms | 0.38 ms |
| `/health` req/s | 91,258 | 182,515 | 10,082 | 3,809 | 210,430 |
| Peak memory | 88 MiB | 84 MiB | 301 MiB | 177 MiB | 37 MiB |
| Queue, jobs/s with one worker | 305 | 252 | 140 | 140 | 373 |
| Clean release build | 15.5 s | 62.1 s | n/a | n/a | 6.0 s |

<img src="results/charts/en/list-scaling.svg" alt="Requests per second on the post list by number of concurrent connections" width="100%">

<img src="results/charts/en/cpu-per-request.svg" alt="CPU milliseconds per list request at 200 requests per second" width="100%">

<img src="results/charts/en/radar.svg" alt="Multi-criteria radar per stack" width="100%">

More charts in [results/charts/en](results/charts/en) (French versions in [results/charts/fr](results/charts/fr)).

### What the numbers say

- **"An order of magnitude over Laravel PHP"**: true against php-fpm (11.9x on the list, 24x on `/health`). Against Octane, the way Laravel PHP is served when speed matters, it is 4.6x on the list and 2.7x on CPU per request.
- **"Very similar to Laravel Rust"**: on throughput, yes (Laravel Go reaches 89 % of Laravel Rust on the list). On CPU, no: Laravel Go burns 2.6 times Laravel Rust's application CPU per request, about as far from Rust as Octane is from Laravel Go (2.7x).
- **Where Laravel Go's CPU goes** (pprof under list load, build with `-tags pprof`): about a third in the ORM scanning rows through reflection. `reflect.Type.Implements` alone takes 12.9 %: it runs for every scanned column and its answer is never cached ([db/values.go#L167](https://github.com/laravel/go-framework/blob/v0.2.0/db/values.go#L167)). A regular expression that looks for `FOR UPDATE` in every query, to route reads to replicas, takes 4.4 % on a setup without replicas ([db/replicas.go#L240](https://github.com/laravel/go-framework/blob/v0.2.0/db/replicas.go#L240)). These figures are for v0.2.0: both hot spots are fixed on the `0.x` branch by [PR #473](https://github.com/laravel/go-framework/pull/473), merged on 2026-12-05 and not yet released.
- **php-fpm opens a PostgreSQL connection per request** with Laravel's default config: 5,399 sessions for 5,366 requests, and PostgreSQL burns 6.2 ms of CPU per list request against 0.9 ms behind Octane. Persistent PDO connections more than double php-fpm's throughput ([results/extra](results/extra/README.md)).
- **Hand-written SQL is not faster by default.** The first plain-Go list query put a correlated `count(*)` subquery in the `SELECT` with `OFFSET`: PostgreSQL ran it for every skipped row too, 1,980 times for page 99 instead of 20. Paginating first, then counting, fixed it ([apps/go-stdlib/NOTES.md](apps/go-stdlib/NOTES.md)). Laravel PHP's `withCount` generates the same correlated subquery (1,980 executions at page 99 in `EXPLAIN ANALYZE`). Laravel Go and Laravel Rust both send three simple queries instead: the posts, their authors (`IN (...)`), and a comment count `GROUP BY post_id` (PostgreSQL statement log, page 99).
- **A bad column in an order-by** (`/probe/naive-sort`): Laravel Go panics inside the ORM and the framework turns the panic into a 500. This is documented: [docs/models.md](https://github.com/laravel/go-framework/blob/v0.2.0/docs/models.md) asks you to check user-supplied column names against an allow-list, which the probe skips on purpose; Laravel Rust and Laravel PHP quote the column as an identifier and PostgreSQL rejects it; plain Go interpolates it raw, and only pgx's extended protocol stops stacked statements.

## What is measured

The contract is in [SPEC.md](SPEC.md). In short:

| Endpoint | What it does |
|---|---|
| `GET /health` | returns `ok`, no database: the framework's floor |
| `GET /api/posts?page=N` | 20 published posts, author eager loaded, `comments_count`, random page 1-99 |
| `GET /api/posts/{id}` | one post, its author, its comments and their authors |
| `POST /api/posts` | validation, one transaction, one job pushed on the database queue |
| `GET /probe/naive-sort?col=X` | a deliberately naive order-by, to see what the framework does with a bad column |

Each implementation is idiomatic: router, validation, ORM with eager loading and queue from the framework's docs. Production mode everywhere (release builds, debug off, PHP caches and opcache). `bench/contract.py` checks that the five stacks answer the same data before anything is measured.

Load scenarios ([oha](https://github.com/hatoo/oha) 1.17.0, 15 s each after a warm-up):

- `health`, `show`, `create` at 64 connections;
- `list` at 1, 8, 32, 128 and 512 connections (closed loop: as fast as the server answers);
- `list` at a fixed 200 and 1000 requests per second with latency correction (open loop: what a user would see at that traffic).

Queue: 20,000 jobs enqueued, then drained by a single worker.

Each repetition runs every stack once, interleaved, so thermal drift spreads over all of them. Results are medians of 3 repetitions; `results/raw/` keeps every run.

## How it is measured

- **Hardware**: one laptop, AMD Ryzen 9 8940HX (12 cores, 24 threads), 16 GB RAM, Windows 11 + WSL2 (kernel 6.18), Docker 29.4, on mains power.
- **CPU pinning**: the app on CPUs 0-7, PostgreSQL 18.6 (Docker) on 8-15, the load generator on 16-23. Each gets four physical cores and their SMT siblings, so they never compete for the same core.
- **CPU per request**: `utime + stime` of the app's whole process tree (`/proc/<pid>/stat`), or of the container's cgroup for php-fpm, divided by successful requests. PostgreSQL CPU comes from its container's `cpu.stat`.
- **Memory**: anonymous RSS (`RssAnon`) summed over the process tree, sampled every 200 ms. File-backed pages (the binary, shared libraries) are left out.
- **Versions**: Go 1.27.4, go.laravel.com v0.2.0, Rust 1.100.1, laravel-rust 0.2.0, PHP 8.6.0, Laravel 13.45.0, Octane 2.26.0 with FrankenPHP 1.14.1, php-fpm with nginx 1.29, PostgreSQL 18.6.
- **Pools**: 20 database connections where the stack has a pool. Octane runs 8 workers, php-fpm 16 (`pm = static`).

## Limits

- One machine, one run of the campaign. WSL2 adds a virtualisation layer; absolute numbers will differ on a server, ratios are what matters.
- No TLS, no reverse proxy except nginx for php-fpm, client and server on the same host.
- A laptop is noisy. On the list at 32 connections, plain Go ranges from 10,238 to 13,149 req/s across repetitions. Laravel Go's first `/health` run gave 18,178 req/s against 91,258 and 102,572 afterwards: the laptop was in a slower state, and a fixed CPU loop timed before each run now records it ([results/extra](results/extra/README.md)). Medians are reported, every run is kept.
- The dataset is small (20,000 posts, 200,000 comments) and fits in PostgreSQL's cache: this measures the stacks, not the disk.
- Both Laravel Go and Laravel Rust are first betas. These numbers describe v0.2.0, not what the frameworks will be.

## Reproduce

Needs Docker, Go 1.27, Rust stable, Python 3, `psql`, and PHP 8.6 with Composer for the PHP stacks.

```sh
make tools    # oha and scc into tools/
make db       # PostgreSQL 18 in Docker on 127.0.0.1:55432
make build    # production build of every stack
make verify   # every stack honours SPEC.md
make bench    # load campaign, about 70 minutes
make static   # build times, hand-written code, dependencies
make report   # results/SUMMARY.md and results/charts/*.svg
```

`BENCH_APP_CPUS`, `BENCH_LOAD_CPUS` and `PG_CPUS` change the CPU layout on a smaller machine. The CI workflow runs the contract for every stack on a 4-CPU runner.

## Layout

```
SPEC.md            the contract every stack implements
apps/<stack>/      one app per stack, with NOTES.md (choices, gotchas) and FILES.txt (hand-written files)
db/                schema, deterministic data, PostgreSQL in Docker
bench/             contract.py, run.py (load), static.py (builds, code), report.py (tables, charts)
results/           raw runs, summary.json, SUMMARY.md, charts
```

## License

MIT. The frameworks keep their own licenses.
