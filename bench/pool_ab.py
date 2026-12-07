"""Pool size A/B: the stacks that have a connection pool, run with 20 then 64 connections, alternated.
Alternating keeps a slow drift of the machine from favouring either size. List at 32 and 128 connections, 15 s each.
A measurement is redone when the CPU calibration before or after it is over CALIBRATION_MAX: the laptop host slows down at times.
Usage: bench/pool_ab.py [rounds]   (writes results/extra/pool-ab.json)"""
import json
import subprocess
import sys
import time

import run as R

COMMANDS = {
    "laravel-go": "source ./env.sh; export DB_MAX_CONNECTIONS={pool}; exec ./app",
    "laravel-rust": "source ./env.sh; export DB_MAX_CONNECTIONS={pool}; exec ./target/release/laravel-rust-bench",
    "go-stdlib": "export DB_MAX_CONNECTIONS={pool}; exec ./app serve",
}
CALIBRATION_MAX = 0.40  # seconds; the idle machine gives 0.31 to 0.34


def measure_steady(stack, pool):
    for attempt in range(1, 4):
        row = measure(stack, pool) | {"attempt": attempt}
        row["machine_after"] = R.machine_state()
        if max(row["machine"]["calibration_s"], row["machine_after"]["calibration_s"]) <= CALIBRATION_MAX:
            return row
        print(f"machine disturbed, redo: {json.dumps(row)}", flush=True)
        time.sleep(30)
    return row | {"disturbed": True}


def measure(stack, pool):
    conf = R.STACKS[stack]
    proc = subprocess.Popen(["taskset", "-c", R.APP_CPUS, "bash", "-c", COMMANDS[stack].format(pool=pool)],
                            cwd=R.ROOT / "apps" / stack, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    try:
        R.wait_http(f"http://127.0.0.1:{conf['port']}/health")
        url = f"http://127.0.0.1:{conf['port']}/api/posts\\?page=[1-9][0-9]?"
        R.oha(["-z", "10s", "-w", "-c", "32", "--rand-regex-url", url])
        row = {"stack": stack, "pool": pool, "machine": R.machine_state()}
        for conns in (32, 128):
            sampler = R.Sampler(proc.pid, [])
            cpu0, pg0, t0 = sampler.cpu_seconds(), R.pg_cpu_seconds(), time.time()
            result = R.oha(["-z", "15s", "-c", str(conns), "--rand-regex-url", url])
            wall = time.time() - t0
            row[f"c{conns}"] = {"rps": round(result["summary"]["requestsPerSec"], 1),
                                "success": result["summary"]["successRate"],
                                "app_cores": round((sampler.cpu_seconds() - cpu0) / wall, 2),
                                "pg_cores": round((R.pg_cpu_seconds() - pg0) / wall, 2)}
        return row
    finally:
        R.stop_process(proc, conf)


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    rows = []
    for rnd in range(1, rounds + 1):
        for stack in COMMANDS:
            for pool in (20, 64):
                row = measure_steady(stack, pool) | {"round": rnd}
                print(json.dumps(row), flush=True)
                rows.append(row)
    (R.ROOT / "results" / "extra" / "pool-ab.json").write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
