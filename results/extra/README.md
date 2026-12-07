# Follow-up checks (7 December 2026)

Run after the main campaign, same machine and CPU layout. Not part of the medians.

## php-fpm opens one PostgreSQL session per request

`python3 bench/probes.py sessions laravel-php-fpm laravel-php-octane`, list at 32 connections for 10 s, no warm-up:

| Stack | Requests served | New PostgreSQL sessions |
|---|---|---|
| Laravel PHP-FPM | 5,366 | 5,399 |
| Laravel PHP Octane | 13,578 | 9 |

Laravel's default `pgsql` connection is not persistent, and a php-fpm worker forgets everything between requests: every request pays a new connection, password authentication included. It is the likely cause of php-fpm's high PostgreSQL CPU (9.4 ms per list request at 32 connections against 1.4 ms behind Octane, same SQL).

With `'options' => [PDO::ATTR_PERSISTENT => true]` added to the `pgsql` connection in `config/database.php` (then `php artisan config:cache`), the same run serves **11,675** requests and opens **17** sessions (16 workers). The campaign keeps Laravel's default.

## Laravel Go's `/health` outliers come from the machine

Laravel Go's `/health` gave 18,178, 91,258 and 102,572 req/s over the three repetitions (oha's figures). `python3 bench/probes.py health laravel-go laravel-rust`, three 10 s runs in each of two fresh processes:

| Stack | Process 1 (calibration) | Process 2 (calibration) |
|---|---|---|
| Laravel Go | 87,183 / 76,173 / 81,115 (0.362 s) | 79,591 / 79,122 / 79,279 (0.318 s) |
| Laravel Rust | 171,810 / 160,656 / 178,941 (0.379 s) | 122,872 / 148,737 / 138,234 (0.311 s) |

Calibration is a fixed Python loop timed on CPU 0 (0.31 s when the laptop is idle). Laravel Go is steady inside a process; the low first repetition was the laptop, not the framework.

## laravel-go-rep4

An extra repetition of Laravel Go, started right after a full Rust release build (calibration 0.387 s, about 25 % slower than idle). Every number came out lower than repetitions 2 and 3, the queue included (171.6 jobs/s). Kept here as a record of how much a warm laptop moves the results.
