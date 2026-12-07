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

## Where the CPU goes: Laravel Go, Laravel Rust and plain Go profiled the same way

`bench/profile.sh` runs one stack under [samply](https://github.com/mstange/samply), list at 200 req/s (5 s warm-up, then 30 s), same CPU layout. Binaries were rebuilt with symbols (Go without `-s -w`, Rust with line tables and frame pointers). The profiles are in [profiles/](profiles); open one with `samply load profiles/laravel-go.json.gz`. `bench/profile_cat.py` sums the CPU of the samples whose stack holds a matching frame.

| | Laravel Go | Laravel Rust | Plain Go |
|---|---|---|---|
| CPU over the whole profile | 8.83 s | 3.23 s | 2.88 s |
| Reading rows into models | 1.76 s (`db.scanAll`) | 0.32 s (`FromRow::from_row`, `row::read`, `AnyRow::try_get`, `Decode::decode`) | 0.10 s (`Rows.Scan`) |
| Memory: allocation and garbage collection | 1.50 s (`mallocgc`, `newobject`, `gcBgMarkWorker`, `gcAssistAlloc`, `bgsweep`) | 0.11 s (mimalloc) | 0.23 s |
| Both together (overlap counted once) | 3.06 s | 0.43 s | |

The totals keep the campaign's ratios: Laravel Go spends 2.7 times Laravel Rust's CPU (2.6 in the campaign), plain Go a little less than Laravel Rust. Reading rows costs Laravel Go 5.5 times what it costs Laravel Rust. Rows and memory together account for 2.63 s of the 5.60 s gap, close to half. The rest is spread across the framework. Rust inlines aggressively: part of its row decoding may be counted in the calling function and escape the patterns above, so the 0.32 s may be an underestimate and the 5.5 ratio somewhat high. Even at twice that, Laravel Go would still pay about 3 times more. The binaries are rebuilt copies (symbols, and frame pointers for Rust), not the exact campaign binaries. These profiles are a separate run at 200 req/s: their percentages differ from the pprof figures quoted for Laravel Go under full load.

## A pool of 20 connections capped Laravel Go and Laravel Rust

The campaign caps every connection pool at 20 (`DB_MAX_CONNECTIONS`, see SPEC.md). At full load, Laravel Go and Laravel Rust then stop before their 8 cores: requests wait for a free connection, and PostgreSQL is not saturated either. Both frameworks default to 10: [go.laravel.com v0.2.0 config/database.go:107](https://github.com/laravel/go-framework/blob/v0.2.0/config/database.go#L107), laravel-rust-core 0.2.0 `src/config/database.rs` line 303.

[`bench/pool_ab.py`](../../bench/pool_ab.py) runs each stack with 20 then 64 connections, alternated so a drift of the machine favours neither size: list at 128 connections for 15 s after a 10 s warm-up, three rounds, two runs ([pool-ab-run1.json](pool-ab-run1.json), [pool-ab.json](pool-ab.json)). Best of the six measurements per cell, because on this laptop an outside slowdown only ever lowers a result:

| Stack | Pool 20 | Pool 64 | Gain |
|---|---|---|---|
| Laravel Go | 6,682 req/s (5.8 cores, PostgreSQL 2.9) | 8,111 req/s (7.2 cores, PostgreSQL 4.0) | +21 % |
| Laravel Rust | 7,436 req/s (3.7 cores, PostgreSQL 3.1) | 13,221 req/s (5.7 cores, PostgreSQL 5.8) | +78 % |
| Go without framework | 13,789 req/s (3.5 cores, PostgreSQL 7.3) | 14,241 req/s (3.5 cores, PostgreSQL 8.0) | +3 % |

- At 20, Laravel Go reaches 90 % of Laravel Rust, as in the campaign (89 %). At 64, 61 %.
- Laravel Go nearly fills its 8 cores at 64: it is now limited by its own CPU cost per request.
- Plain Go gains nothing: PostgreSQL is already saturated at 20.
- Laravel Rust at 64 is not stable: two runs out of six reach 12,400 to 13,200 req/s, the others stay between 7,200 and 8,800 with PostgreSQL burning the same CPU. I did not find the cause, so the gap at 64 is a ceiling seen twice, not a median.

Measurements are redone when the CPU calibration before or after them is slow (`CALIBRATION_MAX` in the script). The first run had no such check: its second round shows the host slowing down (calibration up to 1.54 s against 0.33 s idle), and slowdowns shorter than a calibration still slip through.

[pool-64-campaign/](pool-64-campaign) is a full campaign rerun with 64 connections, after a reboot. Not used: with an unchanged configuration, php-fpm's PostgreSQL CPU per request went from 6.19 ms to 16 ms, and Octane fell from 1,570 to 727 req/s across repetitions. Rerunning `db/up.sh` recreates the databases and drops the jobs tables of Laravel Rust and Laravel PHP: run their migrations again before a campaign.
