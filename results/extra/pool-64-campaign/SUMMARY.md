# Results

Medians of the repetitions. Hardware and method: see README.md.

## HTTP

| | Laravel Go | Laravel Rust | Laravel PHP Octane | Laravel PHP-FPM | Plain Go |
|---|---|---|---|---|---|
| Startup (s) | 0.04 | 0.02 | 0.43 | 0.53 | 0.02 |
| Idle RAM (MiB) | 3.4 | 15.3 | 124.1 | 137.6 | 1.4 |
| Peak RAM (MiB) | 109.6 | 95.4 | 261.2 | 176.9 | 50.5 |
| /health req/s | 62,982 | 134,547 | 10,614 | 4,133 | 241,052 |
| list c=1 req/s | 812 | 1,016 | 269 | 68 | 1,411 |
| list c=8 req/s | 4,648 | 4,478 | 1,433 | 291 | 7,349 |
| list c=32 req/s | 8,993 | 6,812 | 1,186 | 329 | 10,399 |
| list c=128 req/s | 7,589 | 9,061 | 1,019 | 487 | 7,941 |
| list c=512 req/s | 7,094 | 8,837 | 1,440 | 249 | 9,824 |
| list c=32 p99 (ms) | 8.9 | 21.4 | 165.9 | 479.4 | 16.1 |
| list @200 req/s p99 (ms) | 1.9 | 1.7 | 5.7 | 834.5 | 1.5 |
| list @1000 req/s served | 1,000 | 1,000 | 1,000 | 320 | 1,000 |
| list @1000 req/s p99 (ms) | 2.3 | 1.4 | 5.9 | 10,505.4 | 1.1 |
| list app CPU ms/req (@200 req/s) | 1.01 | 0.40 | 2.69 | 19.95 | 0.38 |
| list PostgreSQL CPU ms/req (@200 req/s) | 0.34 | 0.34 | 0.91 | 16.04 | 0.47 |
| show req/s | 6,434 | 10,188 | 1,126 | 530 | 20,731 |
| create req/s | 4,667 | 5,241 | 1,204 | 464 | 8,784 |
| queue jobs/s (1 worker) | 306 | 319 | 124 | 124 | 492 |
| hand-written code lines | 323 | 281 | 268 | 268 | 544 |
| clean build (s) | 15.5 | 62.1 | 2.1 | 2.1 | 6.0 |
| dependencies | 115 | 404 | 80 | 80 | 15 |

## Radar scores (10 = best, minus 5 per factor of 10 behind)

| | Throughput | Latency | CPU | Memory | Jobs | Code | Build |
|---|---|---|---|---|---|---|---|
| Laravel Go | 9.7 | 9.6 | 8.7 | 8.3 | 9.0 | 9.6 | 10.0 |
| Laravel Rust | 9.7 | 9.8 | 10.0 | 8.6 | 9.1 | 9.9 | 5.5 |
| Laravel PHP Octane | 5.7 | 7.2 | 6.6 | 6.4 | 7.0 | 10.0 | 10.0 |
| Laravel PHP-FPM | 3.4 | 0.0 | 1.6 | 7.3 | 7.0 | 10.0 | 10.0 |
| Plain Go | 10.0 | 10.0 | 9.7 | 10.0 | 10.0 | 8.5 | 10.0 |
