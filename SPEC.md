# Bench spec: the same app, five ways

One small blog API, written idiomatically in each stack, against the same PostgreSQL data.

| id | stack | port | database |
|----|-------|------|----------|
| `laravel-go` | Laravel Go (go.laravel.com, beta) | 8101 | `bench_lgo` |
| `laravel-rust` | Laravel Rust (laravel-rust crate, beta) | 8102 | `bench_lrs` |
| `laravel-php-fpm` | Laravel PHP, php-fpm + nginx (Docker, host network) | 8103 | `bench_php` |
| `laravel-php-octane` | Laravel PHP, Octane + FrankenPHP | 8104 | `bench_php` |
| `go-stdlib` | Go `net/http` + `pgx`, no framework | 8105 | `bench_std` |

## Rules for every implementation

- **Idiomatic first.** Write the code the framework's docs teach: its router, its validation, its ORM with eager loading, its queue. Do not hand-write SQL in a framework app unless its docs say that is the way. The point is to measure what a normal developer gets.
- **Production mode.** Release builds, debug off, caches warmed (PHP: `composer install --no-dev -o`, `config:cache`, `route:cache`, opcache on).
- **Database.** `DB_HOST=127.0.0.1 DB_PORT=55432 DB_USERNAME=bench DB_PASSWORD=bench`, database from the table above. Connection pool max 20 where the stack has a pool (`DB_MAX_CONNECTIONS`). See results/extra for 20 against 64.
- **Shared tables are already there** (`users`, `posts`, `comments`, created by `db/schema.sql`). Do **not** create or migrate them. A stack may migrate only its own extra tables (jobs, failed_jobs, cache, sessions...).
- **No auth, no sessions, no CSRF, no Inertia** on these routes: plain JSON API.
- Each app lives in `apps/<id>/` with:
  - `build.sh`: builds for production (idempotent).
  - `run.sh`: starts the HTTP server in the foreground on its port. Must honour `exec` so the PID is the server (or document the process tree).
  - `worker.sh`: starts one queue worker in the foreground.
  - `enqueue.sh N`: dispatches N `PostPublished` jobs (post_id = 1..N cycling) through the framework's queue API, then exits.
  - `NOTES.md`: version used, every idiomatic choice, every gotcha met, every place where the framework fought you. Short and factual.
  - `FILES.txt`: the files you created or changed by hand (paths relative to `apps/<id>/`), so we can count the code a developer writes.
- `bench/contract.py <base_url>` must pass.

## Endpoints

All JSON responses: `Content-Type: application/json`. Timestamps: RFC 3339 UTC (`2026-01-02T03:04:05Z`, fractional seconds allowed).

### `GET /health`
`200`, body `ok` (text/plain). Framework floor: no DB.

### `GET /api/posts?page=N`
Published posts (`published_at IS NOT NULL`), ordered `published_at DESC, id DESC`, 20 per page, `page` defaults to 1. Optional `sort=votes` or `sort=published_at` (both DESC, then `id DESC`); any other `sort` value → `422`.

```json
{"page": 1, "data": [
  {"id": 1, "title": "...", "votes": 3, "published_at": "...",
   "author": {"id": 7, "name": "..."}, "comments_count": 10}
]}
```
Use the framework's eager loading for the author and its count/aggregate feature for `comments_count`. No N+1.

### `GET /api/posts/{id}`
```json
{"id": 1, "title": "...", "body": "...", "votes": 3, "published_at": "...",
 "author": {"id": 7, "name": "..."},
 "comments": [{"id": 1, "body": "...", "created_at": "...", "author": {"id": 9, "name": "..."}}]}
```
Comments ordered by `id ASC`, with their authors eager loaded. Unknown or non-numeric id → `404` with JSON `{"message": "..."}`. `published_at` may be `null`.

### `POST /api/posts`
Body `{"user_id": 1, "title": "...", "body": "..."}`.
Validation: `title` required string 3..200 chars; `body` required string 1..10000 chars; `user_id` required integer that exists in `users`.
Invalid → `422` `{"message": "...", "errors": {"title": ["..."]}}`.
Valid → in one DB transaction insert the post (`votes = 0`, `published_at = now`), dispatch the queued job `PostPublished` (it carries the post id only) on the framework's **database** queue driver, commit, then `201`:
```json
{"id": 123, "user_id": 1, "title": "...", "body": "...", "votes": 0, "published_at": "..."}
```

### Job `PostPublished`
Loads the post, then `UPDATE users SET updated_at = now() WHERE id = post.user_id`. Nothing else.

### `GET /probe/naive-sort?col=X` (robustness probe)
Deliberately naive: pass `col` straight to the query builder's order-by on posts, `LIMIT 1`, return the first post's id as `{"id": ...}`. **No allow-list, no validation, no recover/try-catch of your own.** We want to observe what the framework does with a bad column name (`vots`) or a hostile one (`id; DROP TABLE x`). Write it the way a hurried developer would.

## go-stdlib extras
Allowed deps: `pgx/v5` only (driver + pool). Everything else (routing via Go 1.22 patterns, validation, JSON, queue) by hand. Queue = a `jobs` table written in the same transaction, polled by the worker with `FOR UPDATE SKIP LOCKED`. Keep it small and honest: this is the "no framework" cost we want to count.
