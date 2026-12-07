# laravel-rust

- Framework: `laravel-rust` 0.2.0 (crate, built on axum/tokio), Rust 1.100.1, feature `database-postgres` only (the skeleton also enabled `redis` and `sqs`; dropped). Skeleton: github.com/laravel/rust.
- Result: `bench/contract.py` prints OK. Worker drained 1000 jobs (see below).
- Port 8102, database `bench_lrs`, pool max 20 (`DB_MAX_CONNECTIONS=20`). Config comes from environment variables exported by `env.sh` (sourced by every script); no `.env` file.
- Production: `APP_ENV=production`, `APP_DEBUG=false`, release build with the default cargo release profile (no LTO, no strip, codegen-units default), mimalloc kept from the skeleton.

## Build

- Clean release build (build dir and `target` wiped, registry already downloaded): 226 s wall, 24 cores.
- Incremental release rebuild after `touch src/http/handlers/posts.rs`: 12.7 s.
- Binary `target/release/laravel-rust-bench`: 40,718,312 bytes (38.8 MiB). RSS of the idle server after the contract run: about 44 MB.
- `.cargo/config.toml` from the skeleton puts the cargo build dir in `~/.cargo/build/laravel-rust` (not `target/`); `target/` only holds the final binary.
- `build.sh` runs `cargo build --release` then `laravel-rust-bench migrate --force`. Only the `jobs`, `failed_jobs`, `job_batches`, `job_batch_jobs` tables (and the framework's `migrations` table) are created. The skeleton's users/sessions/cache migrations were deleted.
- No frontend build needed: the Inertia, Vite, React files, views, tests and web routes of the skeleton were removed. The binary does not read `public/` or `resources/` for these routes.

## Idiomatic choices

- Routes: `routing.api(...)` (stateless `api` group, `/api` prefix added by the framework) for the posts API; `routing.routes(...)` (no group, no session, no CSRF) for `/health` and `/probe/naive-sort`.
- Models (`#[model]`): `Post`, `Comment`, `User`, with `#[belongs_to(foreign_key = "user_id")] author` and `#[has_many] comments`. `User` declares only `id`, `name`, `updated_at`: extra columns in the table are ignored on read.
- List: `Post::query().filter(published_at.is_not_null()).order_by(..desc()).order_by(id.desc()).with(Post::author).with_count(Post::comments).for_page(page, 20)`. `with_count` is the documented count feature; read with `post.comments.count()`.
- Show: route model binding (`post: Post`, a missing or non-numeric id gives a 404 JSON `{"message": ...}` by itself), then `post.load((Post::author, Post::comments.query(order_by id).with(Comment::author)))`.
- JSON shapes use small `#[derive(Serialize)]` response structs (the docs' advice when the shape differs from the model); the model's own serialization would have leaked `body` into the list and `user_id` into the detail.
- Create: `#[laravel::input(fills = Post)]` with `#[validate(...)]` rules (`exists(User::id)` for `user_id`), `Valid<NewPost>`, then `db::transaction` around `create!` + `PostPublished { post_id }.dispatch()`. The framework holds the dispatch until commit by itself (documented). 422 JSON for invalid input comes from the `api` group.
- Job: `#[derive(Queueable)]` + `#[job]` impl, found automatically. It does `Post::find_or_fail`, then a bulk `update!(User::query().filter(id = post.user_id) { updated_at: now })`.
- Enqueue: console command `posts:enqueue N` (`#[command]`), called by `enqueue.sh`. Post ids cycle `1..20000` (the spec says 1..N cycling; the cycle length used is the 20,000 seeded posts).
- Worker: `queue:work` with defaults (concurrency 1, sleep 3 s).

## Where the framework fought back

- Production host check: with `APP_ENV=production` every request whose `Host` is not the `APP_URL` host gets `400 Bad Request` (even on `/api`). First run: everything was 400. Fix: `APP_URL=http://127.0.0.1:8102` in `env.sh`.
- `.health("/health")` answers an HTML page ("Application up"), not `ok`. Replaced by a plain `route.get("/health", async || "ok")`.
- `GET /api/posts?sort=` needs a 422 on a bad value. `Valid<T>` read nothing on a GET in 0.2.0 (the docs sentence that it reads the query string is not what the code does: `page` and `sort` were silently ignored). `Query<T>` (`#[laravel::query]`) is lenient by design: a bad or unknown value is dropped and the default is used, so `sort=vots` gave 200. Final code: `Query<ListPosts>` with `sort: Option<String>`, then `invalid!(sort => ...)` in the handler (documented "adding errors after validation") for the 422.
- `#[default = "id"]` on a `String` field does not compile; `#[default = "id".to_string()]` does.
- `Deserialize`/`Serialize` derive macros are not in `laravel::prelude`; import `serde` explicitly (the skeleton depends on `serde` for this).
- Reading `post.author` gives a `User` through deref; `Author::from(&*post.author)` is needed to take a reference.
- `contract.py` is not repeatable on the same data: each run inserts a "Hello bench" post (id 20001+) that shifts the "newest first" and page 2 checks. I cleaned the rows my runs created (`posts` id > 20000, plus the queued job row of the last create) so the contract can run again. A wipe of the database (`DROP DATABASE`) was refused by the sandbox, so I deleted only those rows.

## Probe: /probe/naive-sort

Handler: `Post::query().order_by(params.col.as_str()).first_or_fail()`, `col` defaults to `id`. The model builder accepts a raw `&str` column with no guard.

| col | status | body | process |
|-----|--------|------|---------|
| `votes` | 200 | `{"id":500}` | alive |
| `vots` | 500 | `{"message":"Server Error"}` (HTML 500 page without `Accept: application/json`) | alive |
| `id; DROP TABLE x` | 500 | `{"message":"Server Error"}` | alive |
| `id desc` | 500 | same | alive |

- The query builder quotes the column as an identifier: logged SQL is `select "posts".* from "posts" order by "id; DROP TABLE x" asc limit 1`, so the hostile string is a (missing) column name, not injected SQL. Postgres answered `column "..." does not exist`.
- A bad column costs one failed round trip and a 500 with an ERROR log line (with `LOG_LEVEL=warn`); the message is hidden in production. No panic, no crash. A user can only pick a column of `posts` (it can sort by `body`, `user_id`, etc.), never `desc`, never an expression.

## Worker drain

- `enqueue.sh 1000`: 3.2 s (one dispatch per row, 1000 INSERTs in `jobs`).
- `worker.sh` (concurrency 1): `jobs` went 1002 -> 666 -> 340 -> 0 in 15 s (the 2 extra jobs came from earlier contract runs); `failed_jobs` stayed at 0; all 1000 users got a fresh `updated_at`. Not a benchmark, just a drain check.

## Macros used

`#[model]`, `#[belongs_to]`, `#[has_many]`, `#[default]`, `#[laravel::input(fills = ..)]`, `#[laravel::query]`, `#[validate(..)]` (`#[validate(anyone)]` is mandatory on every validated type), `create!`, `update!`, `invalid!`, `#[derive(Queueable)]`, `#[job]`, `#[command]`, `laravel::db::migrations!`, `laravel::queue::tables!`.

## Not verified

- Number of SQL queries per request (docs say one query per eager-loaded relationship plus one for the aggregate; I did not log them).
