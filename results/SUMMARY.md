# Results

Medians of the repetitions. Hardware and method: see README.md.

## HTTP

| | Laravel Go | Laravel Rust | Laravel PHP Octane | Laravel PHP-FPM | Plain Go |
|---|---|---|---|---|---|
| Startup (s) | 0.04 | 0.02 | 0.41 | 0.63 | 0.02 |
| Idle RAM (MiB) | 3.5 | 15.3 | 122.9 | 137.6 | 1.6 |
| Peak RAM (MiB) | 88.5 | 83.6 | 300.9 | 177.4 | 37.3 |
| /health req/s | 91,258 | 182,515 | 10,082 | 3,809 | 210,430 |
| list c=1 req/s | 792 | 1,004 | 271 | 70 | 1,405 |
| list c=8 req/s | 4,391 | 5,197 | 1,606 | 480 | 7,386 |
| list c=32 req/s | 6,600 | 8,247 | 1,351 | 618 | 11,414 |
| list c=128 req/s | 7,367 | 7,986 | 1,566 | 574 | 11,224 |
| list c=512 req/s | 6,352 | 8,074 | 1,454 | 330 | 10,183 |
| list c=32 p99 (ms) | 13.5 | 9.2 | 76.8 | 71.9 | 5.6 |
| list @200 req/s p99 (ms) | 1.9 | 1.6 | 7.1 | 15.8 | 1.3 |
| list @1000 req/s served | 1,000 | 1,000 | 1,000 | 547 | 1,000 |
| list @1000 req/s p99 (ms) | 1.8 | 1.4 | 134.1 | 6,926.8 | 1.2 |
| list app CPU ms/req (@200 req/s) | 1.05 | 0.40 | 2.82 | 7.81 | 0.38 |
| list PostgreSQL CPU ms/req (@200 req/s) | 0.34 | 0.32 | 0.93 | 6.19 | 0.43 |
| show req/s | 4,156 | 6,451 | 1,169 | 487 | 11,179 |
| create req/s | 3,600 | 3,622 | 1,125 | 445 | 3,486 |
| queue jobs/s (1 worker) | 305 | 252 | 140 | 140 | 373 |
| hand-written code lines | 323 | 281 | 268 | 268 | 544 |
| clean build (s) | 15.5 | 62.1 | 2.1 | 2.1 | 6.0 |
| dependencies | 115 | 404 | 80 | 80 | 15 |

## Radar scores (10 = best, minus 5 per factor of 10 behind)

| | Throughput | Latency | CPU | Memory | Jobs | Code | Build |
|---|---|---|---|---|---|---|---|
| Laravel Go | 9.0 | 9.2 | 8.6 | 8.1 | 9.6 | 9.6 | 10.0 |
| Laravel Rust | 9.3 | 9.6 | 10.0 | 8.3 | 9.1 | 9.9 | 5.5 |
| Laravel PHP Octane | 5.7 | 6.3 | 6.4 | 5.5 | 7.9 | 10.0 | 10.0 |
| Laravel PHP-FPM | 3.7 | 4.6 | 3.6 | 6.6 | 7.9 | 10.0 | 10.0 |
| Plain Go | 10.0 | 10.0 | 9.8 | 10.0 | 10.0 | 8.5 | 10.0 |
