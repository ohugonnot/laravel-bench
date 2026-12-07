# go-stdlib (port 8105, database bench_std)

## Versions

Go 1.27.4 (`GOTOOLCHAIN=go1.27.4`, set in build.sh), `github.com/jackc/pgx/v5` v5.13.0 (pgxpool, `MaxConns` from `DB_MAX_CONNECTIONS`, default 20). Nothing else: `net/http` with Go 1.22 route patterns, `encoding/json`, `log/slog`. go.sum lists only pgx's own dependencies.

## Layout (single package `main`, about 700 lines with tests)

- `main.go`: `app serve | worker | migrate | enqueue N`, pool setup, graceful shutdown on SIGINT/SIGTERM. Config by env with defaults: `DATABASE_URL` (`postgres://bench:bench@127.0.0.1:55432/bench_std`), `ADDR` (`:8105`). The pool is created in `run` and passed down; there is no package-level state.
- `server.go`: routes, handlers, SQL, JSON helpers. `validate.go`: the POST rules. `queue.go`: jobs table, enqueue, worker.
- `validate_test.go`, `server_test.go`: validation table test, and handler error paths (404, 422, bad JSON) with a nil pool because those paths answer before touching the database. `go test ./...` passes.
- `.sh` scripts: `build.sh` (static binary `app`, CGO off), `run.sh` (runs `./app migrate`, then `exec ./app serve`, so the PID is the server), `worker.sh`, `enqueue.sh N` (both migrate first, so they work on a fresh database).

## Choices

- Queue: table `jobs(id, payload jsonb, attempts, available_at, created_at)` created by `./app migrate` (`CREATE TABLE IF NOT EXISTS`). `POST /api/posts` inserts the post and the job in one transaction. The worker claims the oldest ready job with `FOR UPDATE SKIP LOCKED LIMIT 1`, runs it and deletes it in the same transaction, so a crash re-delivers it (at-least-once). A failing job is retried after 10 s, and dropped after 3 attempts (no failed_jobs table: it would be one more table to write).
- Validation messages copy Laravel's wording loosely; only the keys (`message`, `errors.<field>`) matter. The `users` existence check is a query done before the transaction. Titles are counted in characters (runes), like Laravel. Unlike Laravel, strings are not trimmed and a malformed JSON body gives 400 (Laravel would give 422 required errors).
- List: the page is selected first in a CTE, then joined to `users` with a correlated `count(*)` per row of the page. The first version put the count in a plain SELECT with OFFSET: PostgreSQL then ran it for every skipped row too (1,980 times at page 99, 5.05 ms instead of 0.92 ms in EXPLAIN ANALYZE), and the list saturated PostgreSQL. `ORDER BY` column taken from an allow-list map (the only place a column name is interpolated on purpose). Show: two queries (post + author, then comments + authors).
- Timestamps: columns are `timestamp(0)` without zone; pgx returns them as UTC, `encoding/json` prints `2026-01-02T03:04:05Z`. Inserts use `now() AT TIME ZONE 'UTC'` so the result does not depend on the server timezone.
- `/health` answers `ok` as text/plain without touching the pool.
- The 404 JSON body is `{"message": "Not Found."}` for a non-numeric, zero or unknown id. Routes that match nothing still get the stock `net/http` plain-text 404 (not in the contract).

## Observed probe outputs (`/probe/naive-sort`)

The handler concatenates `col` into `ORDER BY` with no guard. A failed query returns 500 through the same error helper as every handler (logged, generic body); no recover.

| col | status | body | process survived |
|-----|--------|------|------------------|
| `votes` | 200 | `{"id":500}` | yes |
| `vots` | 500 | `{"message":"Server Error"}` (log: `column "vots" does not exist`, 42703) | yes |
| `id; DROP TABLE x` | 500 | `{"message":"Server Error"}` (log: syntax error at or near "LIMIT", 42601) | yes |
| `id; SELECT 1; --` | 500 | `{"message":"Server Error"}` (log: `cannot insert multiple commands into a prepared statement`) | yes |

The string is injectable in principle (the column is raw SQL). It stays harmless here only because pgx uses the extended protocol by default, which refuses several statements in one query. With `QueryExecModeSimpleProtocol` the stacked statement would run. The mux recovers a panicking handler per connection, but nothing panicked.

## Verification

`python3 bench/contract.py http://127.0.0.1:8105` prints OK on a fresh `bench_std` (a successful POST adds post 20001, so reset the database between contract runs). `./enqueue.sh 1000` then `./worker.sh` drained `jobs` to 0 within seconds (the worker has no stop-when-empty mode: it polls every 500 ms until killed) and updated `users.updated_at` for all 1000 users.
