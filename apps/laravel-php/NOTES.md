# Laravel PHP code base (shared by laravel-php-fpm and laravel-php-octane)

Both contestants run this one code base against database `bench_php`. Contestant-specific notes: `../laravel-php-fpm/NOTES.md`, `../laravel-php-octane/NOTES.md`. Hand-written files: `FILES.txt`.

## Versions

- Laravel framework 13.45.0 (fresh `composer create-project laravel/laravel`), laravel/octane 2.26.0
- Local PHP CLI 8.4.26, Composer 2.7.1 (prints E_STRICT deprecation noise on PHP 8.4, harmless)

## Build (`prepare.sh`, called by both build.sh)

Writes the production env file (APP_ENV=production, APP_DEBUG=false, pgsql on 127.0.0.1:55432/bench_php, QUEUE_CONNECTION=database, LOG_CHANNEL=stderr, SESSION_DRIVER=array, CACHE_STORE=array; the APP_KEY is a throwaway), then `composer install --no-dev -o`, `optimize:clear`, `migrate --force`, `config:cache`, `route:cache`, `event:cache`. It rewrites the env file each time, so cached config always matches.

## Idiomatic choices

- Routes in `routes/api.php`. `bootstrap/app.php` uses `apiPrefix: ''` so `/health` and `/probe/*` need no `/api` and no web middleware (no session, cookies, CSRF). The `/api` prefix is added by hand on the posts group. Controllers, not closures, so `route:cache` stays cheap.
- Validation: two FormRequests (`ListPostsRequest`: `sort` in `votes,published_at`, `page` integer min 1; `StorePostRequest`: `exists:users,id` etc). Failures give Laravel's 422 `{"message", "errors"}` shape for free.
- Eloquent models `Post` / `Comment` (Laravel 13 `#[Fillable]` attribute), `User` is the skeleton one. List: `with('author:id,name')->withCount('comments')` = 2 queries (posts with a count subselect, then the authors). Show: `with(author, comments ordered by id, comments.author)` = 4 queries.
- Output: API Resources (idiomatic choice over arrays). `PostResource::collection(...)->additional(['page' => $page])` gives `{"data": [...], "page": N}`. Single resources would be wrapped in `data` by default; `public static $wrap = null` on `PostDetailResource` and `CreatedPostResource` removes it. Three post shapes (list, detail, created) mean three resources.
- Pagination: `forPage($page, 20)` rather than `paginate()`: paginate adds a COUNT query and `links`/`meta` keys the spec does not have.
- Store: `DB::transaction` around `Post::create` + `PostPublished::dispatch($post)`. The database queue driver writes to `jobs` on the default connection, so the job insert is inside the transaction without `afterCommit`. The job uses `SerializesModels`: payload holds the model class and id only; the worker reloads the post.
- Job handle: `User::whereKey($this->post->user_id)->touch()` (one UPDATE of `updated_at`).
- `bench:enqueue {n}`: loads the first n posts once, dispatches n jobs cycling over them.
- Unknown / non-numeric id: `->whereNumber('id')` on the show route. Without it `findOrFail('abc')` reaches PostgreSQL as `bigint = 'abc'` and returns 500. With it the router answers 404 `{"message": "The route api/posts/abc could not be found."}`; a missing numeric id gives `{"message": "Not Found."}`. JSON comes from the skeleton's `shouldRenderJsonWhen` (api/* or Accept: json), not from my code. Note the contract sends `Accept: application/json`; a browser GET on `/probe/...` would get an HTML error page.

## Migrations

Only the framework's own: cache (`cache`, `cache_locks`) and jobs (`jobs`, `job_batches`, `failed_jobs`). I deleted `routes/web.php` and `database/migrations/0001_01_01_000000_create_users_table.php` (it creates `users`, `password_reset_tokens`, `sessions`, and `users` already exists). The `User` model and `UserFactory` from the skeleton are untouched and unused apart from the relation target.

## Gotchas

- The contract needs a fresh database: a successful POST adds post 20001 and then "newest first == 19999" fails. Reset `bench_php` from `bench_tpl`, then run `php artisan migrate --force` (build.sh does it) before each contract run. The reset also drops the jobs tables.
- Laravel quotes identifiers: `orderBy('id; DROP TABLE x')` becomes `order by "id; DROP TABLE x" asc`, a plain unknown column. See probe results in the contestants' notes.
- `Content-Type` of the Laravel 404/500 JSON is `application/json`; bodies are pretty-printed in the error path (`{\n    "message": ...`), compact in Resources.
- Timestamps serialize as `2026-01-02T03:04:05.000000Z` (Carbon `toJSON`, UTC), accepted by the spec.
