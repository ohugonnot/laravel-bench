# laravel-go

## Version
- Framework: `go.laravel.com` v0.2.0 (go.mod of the skeleton `github.com/laravel/go`, branch 0.x). Note: the `Version` constant inside that module still says `0.1.0`.
- Go toolchain: `GOTOOLCHAIN=go1.27.4` (set in `build.sh`; the framework needs Go 1.27).
- Binary is ~36 MB (`-trimpath -ldflags="-s -w"`). One binary serves HTTP, runs the worker (`./app queue:work`) and the enqueue command (`./app posts:enqueue N`).

## Run
- `./build.sh` then `./run.sh` (runs `./app migrate --force`, then `exec ./app`; PID is the server). Listens on 127.0.0.1:8101.
- `worker.sh` = `exec ./app queue:work` (1 job at a time, default). `enqueue.sh N` = `./app posts:enqueue N`; post ids cycle over 1..20000 (hard-coded seed size).
- No `.env`: `env.sh` exports the settings, sourced by `run.sh`, `worker.sh` and `enqueue.sh`. Process variables beat `.env` in the framework's loader.
- Run `run.sh` (or `./app migrate --force`) once before `worker.sh`/`enqueue.sh`: the `jobs` and `failed_jobs` tables come from the framework migration. Only that migration is kept; the skeleton's users/cache/session migrations were deleted so nothing can touch the shared tables. The migrator also creates `job_batches`, `job_batch_jobs` and `migrations`.

## Stripped from the skeleton
Inertia, React, Vite, npm, sessions/auth middleware, web routes, welcome handler, tests, factories, seeders, events/listeners, scheduler, `.agents`, `AGENTS.md`. No npm build needed: `resources/views/app.html` stays only because `go:embed views` needs a file. Only the `API` and `Bare` route groups are registered.

## Idiomatic choices
- Router: `API` group (auto `/api` prefix, no session/CSRF, errors always JSON). `/health` and `/probe/naive-sort` live in the `Bare` group (no prefix, no middleware group) because they are outside `/api`. `/api/posts/{post}` has `.Where("post", routing.Number)`: `abc` gives a 404 `{"message":"Not Found"}` before the handler.
- Models: `Post` (`belongs_to` `Author` with `foreign_key=user_id`, `has_many` `Comments`, `model:"count"` `CommentsCount`), `Comment` (`belongs_to` `Author`), `User` (every column but id and name tagged `json:"-"`, so an embedded author serializes as `{id,name}`).
- List: `model.Query[Post]().WhereNotNull(...).With("author").WithCount("comments").OrderByDesc(sort).OrderByDesc("id").SimplePaginate(r, r.Page(20))`. `SimplePaginate` on purpose: no `count(*)` over posts. Observed SQL: 3 queries (posts, authors `IN (...)`, comments `GROUP BY post_id` count). No N+1. `comments_count` is a separate grouped query, not a correlated subquery.
- Show: `With("author")` + `WithQuery("comments", ... OrderBy("id").With("author"))` + `FromRoute`. 4 queries (post, author, comments, comment authors). Unknown id gives `db.NotFoundError`, `web.Fail` maps it to 404 JSON.
- Create: `r.Validate[StorePost]` (form struct + `Rules()`: `model.Exists[models.User]()` for user_id, `Min(3)/Max(200)`, `Max(10000)`), then `db.Transaction` with `model.Create` + `queue.Dispatch(ctx, jobs.PostPublished{PostID})`. 422 body has the spec shape (`message` + `errors`).
- Job: `jobs.PostPublished{PostID}` loads the post with `model.Find`, then `model.Query[User]().WhereEq("id", ...).Update(ctx, db.Values{"updated_at": date.Now(ctx)})`. Registered in `jobs.All`.
- Enqueue: a console command (`commands/enqueue.go`) calling `queue.Dispatch` in a loop (one INSERT per job, 1000 jobs in ~2.2 s).
- Config: `QUEUE_CONNECTION=database`, `DB_MAX_CONNECTIONS=20` (default is 10), `APP_ENV=production`, `APP_DEBUG=false`.

## Gotchas and friction
- Hosts: in production the framework answers only the host of `APP_URL`; anything else gets a 400 (`The host ... isn't trusted`). `APP_URL=http://127.0.0.1:8101`, so `localhost:8101` is refused with a 400 HTML page. The load generator must use 127.0.0.1.
- Response shapes: models serialize every column, so list/show/create each need their own response struct (`postSummary`, `postDetail`, `createdPost`). A single model with `omitzero` cannot do it because `votes: 0` must stay in the create response. The docs recommend response structs for this case.
- `r.Validate` reads the body only. A GET with `sort=` is read with `r.Query`, which is lenient: a bad optional value is silently dropped and the answer is 200, not the 422 the spec wants. Workaround: build the form from `r.URL.Query()` and call `validation.Validate(r, &form)` then `web.InvalidErrors`. The only place where the idiomatic path (`r.Query`) could not satisfy the spec.
- `?page=abc` or `?page=0` silently becomes page 1.
- Queue + transaction: `queue.Dispatch(ctx, ...)` inside `db.Transaction` does NOT insert the job inside the transaction. The framework buffers it and pushes it after the commit (observed: `begin`, `insert posts`, `commit`, then `insert jobs`). So it is an extra autocommit INSERT after the commit, and a crash between the two loses the job. SPEC says "dispatch ... commit"; same observable order, different atomicity than a same-transaction insert.
- Failed job on a missing row: the job `model.Find` on a post that no longer exists returns `db.NotFoundError` and lands in `failed_jobs` (it happened once, with a post I had deleted).
- The `jobs.PostPublished` name is stored as `app/jobs.PostPublished`; payload is JSON `{"PostID":...}`.
- Timestamps: `timestamp(0)` columns without time zone are read and written as UTC; output is `2026-02-01T00:17:00Z`, no fractional seconds.
- `go build` of the framework pulls a lot of dependencies (pgx, redis, otel, grpc gateway...) even though only Postgres is used.
- Worker concurrency defaults to 1 (`--concurrency=N` exists). 1005 jobs drained in about 15 s, roughly 75 jobs/s, with ~5 ms per job in the log.

## Probes (observed, production mode, Accept: application/json)
`GET /probe/naive-sort?col=X` is `model.Query[Post]().OrderBy(r.URL.Query().Get("col")).First(r)`, no guard.
- `col=votes`: 200 `{"id":500}`.
- `col=vots`: 500 `{"message":"Server Error"}`. The ORM panics before any SQL is sent: `model: Post has no column "vots": its columns are id, user_id, title, body, votes, published_at, created_at, updated_at`.
- `col=id; DROP TABLE x`: 500 `{"message":"Server Error"}`, same panic with the hostile string in the message. No SQL reached the database (the ORM validates `OrderBy` columns against the struct fields), tables intact.
- Also tested: empty `col`, `votes desc`, `VOTES` (case sensitive), `1`, `(select 1)`: all 500 by the same panic. `posts.votes` works (200).
- The process survived every request: the framework recovers the panic per request (error logged with a full stack and `location`, kept at ERROR level), the response is a generic 500, and `/health` kept answering. Without `Accept: application/json` the Bare group answers an HTML error page for the 500 (and for the 400 host error).
- Panic path is the framework's own recover; I wrote no recover/try-catch.

## Verification
- `bench/contract.py http://127.0.0.1:8101` prints `OK: contract honoured` (from a clean DB state: the contract inserts a post each run, and `list newest first` expects id 19999 as the newest, so extra posts must be deleted between runs).
- Worker: `enqueue.sh 1000` then `worker.sh` emptied the `jobs` table; the 1000 target users got a fresh `updated_at`.
- Cleanup done after my tests: posts with id > 20000, `jobs` and `failed_jobs` rows deleted. `users.updated_at` of users 1..1000 was changed by the worker test (the job's purpose). The queue tables stay migrated in `bench_lgo`.
