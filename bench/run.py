#!/usr/bin/env python3
"""Runs the load scenarios against every stack and writes raw results to results/raw/.

Usage: bench/run.py [--reps 3] [--duration 15] [--only laravel-go,go-stdlib] [--skip-queue]

CPU layout (Ryzen 9 8940HX, 12 cores / 24 threads, SMT siblings are 2k and 2k+1):
app on physical cores 0-3, PostgreSQL on 4-7, load generator on 8-11.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OHA = ROOT / "tools" / "oha"
RAW = ROOT / "results" / "raw"
APP_CPUS = os.environ.get("BENCH_APP_CPUS", "0-7")
LOAD_CPUS = os.environ.get("BENCH_LOAD_CPUS", "16-23")
TICK = os.sysconf("SC_CLK_TCK")
PG = ["psql", "-h", "127.0.0.1", "-p", "55432", "-U", "bench", "-v", "ON_ERROR_STOP=1", "-qtA"]

STACKS = {
    "laravel-go": {"port": 8101, "db": "bench_lgo"},
    "laravel-rust": {"port": 8102, "db": "bench_lrs"},
    # Same code base and same CLI worker as Octane: the queue is measured once, under laravel-php-octane.
    "laravel-php-fpm": {"port": 8103, "db": "bench_php", "containers": ["bench-php-fpm", "bench-php-nginx"], "no_queue": True},
    "laravel-php-octane": {"port": 8104, "db": "bench_php"},
    "go-stdlib": {"port": 8105, "db": "bench_std"},
}

CREATE_BODY = json.dumps({"user_id": 42, "title": "Benchmark post title", "body": "Body of a post written under load."})


def scenarios(port, duration):
    base = f"http://127.0.0.1:{port}"
    found = [
        ("health", ["-c", "64", f"{base}/health"]),
        ("show", ["-c", "64", "--rand-regex-url", f"{base}/api/posts/[1-9][0-9]{{0,3}}"]),
        ("create", ["-c", "64", "-m", "POST", "-H", "Content-Type: application/json", "-H", "Accept: application/json", "-d", CREATE_BODY, f"{base}/api/posts"]),
    ]
    for conns in (1, 8, 32, 128, 512):
        found.append((f"list-c{conns}", ["-c", str(conns), "--rand-regex-url", f"{base}/api/posts\\?page=[1-9][0-9]?"]))
    for rate in (200, 1000):
        found.append((f"list-rate{rate}", ["-c", "256", "-q", str(rate), "--latency-correction", "--rand-regex-url", f"{base}/api/posts\\?page=[1-9][0-9]?"]))
    return [(name, ["-z", f"{duration}s", "-w"] + args) for name, args in found]


def psql(db, sql):
    env = dict(os.environ, PGPASSWORD="bench")
    return subprocess.run(PG + ["-d", db, "-c", sql], env=env, check=True, capture_output=True, text=True).stdout.strip()


def queue_tables(db):
    names = psql(db, "select tablename from pg_tables where schemaname='public' and tablename ilike '%job%'").split()
    return [n for n in names if "fail" not in n and "batch" not in n]


def reset_db(db):
    for table in queue_tables(db):
        psql(db, f'TRUNCATE "{table}"')
    psql(db, "DELETE FROM posts WHERE id > 20000; SELECT setval('posts_id_seq', 20000); UPDATE users SET updated_at = created_at WHERE updated_at <> created_at")
    psql(db, "VACUUM ANALYZE posts")
    psql(db, "VACUUM ANALYZE users")


class Sampler:
    """Samples CPU ticks and anonymous RSS of a process set, and PostgreSQL's cgroup CPU."""

    def __init__(self, root_pid, containers):
        self.root_pid = root_pid
        self.containers = containers
        self.peak_rss_kb = 0
        self.rss_series = []
        self._stop = threading.Event()

    def pids(self):
        found = set()
        if self.root_pid:
            children = {}
            for entry in Path("/proc").iterdir():
                if entry.name.isdigit():
                    try:
                        ppid = int((entry / "stat").read_text().rsplit(")", 1)[1].split()[1])
                    except (OSError, IndexError, ValueError):
                        continue
                    children.setdefault(ppid, []).append(int(entry.name))
            stack = [self.root_pid]
            while stack:
                pid = stack.pop()
                found.add(pid)
                stack.extend(children.get(pid, []))
        for name in self.containers:
            cgroup = container_cgroup(name)
            if cgroup:
                found.update(int(p) for p in (cgroup / "cgroup.procs").read_text().split())
        return found

    def cpu_seconds(self):
        total = 0
        for pid in self.pids():
            try:
                fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            except OSError:
                continue
            total += int(fields[11]) + int(fields[12])  # utime + stime
        return total / TICK

    def rss_kb(self):
        total = 0
        for pid in self.pids():
            try:
                for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                    if line.startswith("RssAnon:"):
                        total += int(line.split()[1])
            except OSError:
                continue
        return total

    def _loop(self):
        start = time.time()
        while not self._stop.wait(0.25):
            rss = self.rss_kb()
            self.peak_rss_kb = max(self.peak_rss_kb, rss)
            self.rss_series.append((round(time.time() - start, 2), rss))

    def start(self):
        self.peak_rss_kb = 0
        self.rss_series = []
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join()


def container_cgroup(name):
    try:
        cid = subprocess.run(["docker", "inspect", "-f", "{{.Id}}", name], capture_output=True, text=True, check=True).stdout.strip()
    except subprocess.CalledProcessError:
        return None
    path = Path(f"/sys/fs/cgroup/system.slice/docker-{cid}.scope")
    return path if path.exists() else None


def pg_cpu_seconds():
    for line in (container_cgroup("bench-pg") / "cpu.stat").read_text().splitlines():
        if line.startswith("usage_usec"):
            return int(line.split()[1]) / 1e6
    return 0.0


def wait_http(url, timeout=120):
    start = time.time()
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1) as resp:
                if resp.status == 200:
                    return time.time() - start
        except OSError:
            pass
        time.sleep(0.01)
    raise RuntimeError(f"{url} not ready after {timeout}s")


def port_free(port):
    out = subprocess.run(["ss", "-ltnH", f"sport = :{port}"], capture_output=True, text=True).stdout
    return not out.strip()


def start_process(stack, script, log, extra=()):
    env = dict(os.environ, CPUSET=APP_CPUS, GOTOOLCHAIN="go1.27.4", PATH=f"{Path.home()}/.cargo/bin:" + os.environ["PATH"])
    return subprocess.Popen(["taskset", "-c", APP_CPUS, f"./{script}", *extra], cwd=ROOT / "apps" / stack, env=env,
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


def stop_process(proc, conf):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=20)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    for name in conf.get("containers", []):
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    deadline = time.time() + 30
    while not port_free(conf["port"]) and time.time() < deadline:
        time.sleep(0.2)


def oha(args):
    out = subprocess.run(["taskset", "-c", LOAD_CPUS, str(OHA), "--no-tui", "--output-format", "json", *args],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def machine_state():
    """A fixed CPU loop timed on one app core, and mains power: a throttled laptop shows up here."""
    out = subprocess.run(["taskset", "-c", APP_CPUS.split("-")[0], sys.executable, "-c",
                          "import time\nt=time.perf_counter()\nn=0\nfor i in range(5_000_000): n+=i*i\nprint(time.perf_counter()-t)"],
                         capture_output=True, text=True, check=True).stdout
    power = [p.read_text().strip() for p in Path("/sys/class/power_supply").glob("*/online")]
    return {"calibration_s": round(float(out), 3), "on_mains": power[0] == "1" if power else None}


def bench_http(stack, conf, rep, duration, outdir):
    state = machine_state()
    reset_db(conf["db"])
    log = open(outdir / f"server-rep{rep}.log", "w")
    launched = time.time()
    proc = start_process(stack, "run.sh", log)
    startup = wait_http(f"http://127.0.0.1:{conf['port']}/health")
    # With containers, run.sh's own tree is only the docker CLI: count the containers alone.
    sampler = Sampler(None if conf.get("containers") else proc.pid, conf.get("containers", []))
    time.sleep(3)
    idle_rss = sampler.rss_kb()
    record = {"stack": stack, "rep": rep, "machine": state, "startup_s": round(startup, 3), "idle_rss_kb": idle_rss, "scenarios": {}}
    print(f"[{stack} rep{rep}] up in {startup:.2f}s, idle anon RSS {idle_rss / 1024:.1f} MiB", flush=True)

    oha(["-z", "10s", "-w", "-c", "32", "--rand-regex-url", f"http://127.0.0.1:{conf['port']}/api/posts\\?page=[1-9][0-9]?"])
    for name, args in scenarios(conf["port"], duration):
        if name == "create":
            reset_db(conf["db"])
        cpu0, pg0, t0 = sampler.cpu_seconds(), pg_cpu_seconds(), time.time()
        sampler.start()
        result = oha(args)
        sampler.stop()
        wall = time.time() - t0
        app_cpu, pg_cpu = sampler.cpu_seconds() - cpu0, pg_cpu_seconds() - pg0
        ok = sum(v for code, v in result["statusCodeDistribution"].items() if code.startswith("2"))
        record["scenarios"][name] = {
            "oha": {k: result[k] for k in ("summary", "latencyPercentiles", "statusCodeDistribution", "errorDistribution", "rps")},
            "ok_requests": ok,
            "wall_s": round(wall, 2),
            "app_cpu_s": round(app_cpu, 3),
            "pg_cpu_s": round(pg_cpu, 3),
            "app_cpu_ms_per_req": round(1000 * app_cpu / ok, 4) if ok else None,
            "pg_cpu_ms_per_req": round(1000 * pg_cpu / ok, 4) if ok else None,
            "app_cores_used": round(app_cpu / wall, 2),
            "peak_rss_kb": sampler.peak_rss_kb,
            "rss_series": sampler.rss_series,
        }
        p99 = result["latencyPercentiles"].get("p99") or 0
        print(f"  {name:<14} {result['summary']['requestsPerSec']:>9.0f} req/s  p99 {p99 * 1000:7.1f} ms  "
              f"ok {ok}/{sum(result['statusCodeDistribution'].values())}  app {app_cpu / wall:4.1f} cores  "
              f"pg {pg_cpu / wall:4.1f} cores  rss {sampler.peak_rss_kb / 1024:6.1f} MiB", flush=True)
    stop_process(proc, conf)
    log.close()
    record["total_s"] = round(time.time() - launched, 1)
    (outdir / f"http-rep{rep}.json").write_text(json.dumps(record, indent=1))


def bench_queue(stack, conf, rep, outdir, jobs=20000):
    reset_db(conf["db"])
    log = open(outdir / f"queue-rep{rep}.log", "w")
    env = dict(os.environ, GOTOOLCHAIN="go1.27.4", PATH=f"{Path.home()}/.cargo/bin:" + os.environ["PATH"])
    t0 = time.time()
    subprocess.run(["taskset", "-c", APP_CPUS, "./enqueue.sh", str(jobs)], cwd=ROOT / "apps" / stack, env=env,
                   stdout=log, stderr=subprocess.STDOUT, check=True)
    enqueue_s = time.time() - t0
    tables = queue_tables(conf["db"])
    count = lambda: sum(int(psql(conf["db"], f'select count(*) from "{t}"')) for t in tables)
    queued = count()
    worker = start_process(stack, "worker.sh", log)
    sampler = Sampler(worker.pid, [])
    sampler.start()
    t0, cpu0, pg0 = time.time(), sampler.cpu_seconds(), pg_cpu_seconds()
    while count() > 0 and time.time() - t0 < 600:
        time.sleep(0.2)
    drain_s = time.time() - t0
    cpu, pg = sampler.cpu_seconds() - cpu0, pg_cpu_seconds() - pg0
    sampler.stop()
    left = count()
    stop_process(worker, {"port": 0})
    log.close()
    record = {"stack": stack, "rep": rep, "jobs": jobs, "queued_seen": queued, "left": left, "enqueue_s": round(enqueue_s, 2),
              "drain_s": round(drain_s, 2), "jobs_per_s": round(queued / drain_s, 1) if drain_s else None,
              "worker_cpu_s": round(cpu, 2), "pg_cpu_s": round(pg, 2), "worker_peak_rss_kb": sampler.peak_rss_kb, "tables": tables}
    print(f"[{stack} rep{rep}] queue: enqueue {jobs} in {enqueue_s:.1f}s, drained {queued} in {drain_s:.1f}s "
          f"({record['jobs_per_s']} jobs/s), left {left}", flush=True)
    (outdir / f"queue-rep{rep}.json").write_text(json.dumps(record, indent=1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--duration", type=int, default=15)
    parser.add_argument("--only", default="")
    parser.add_argument("--skip-queue", action="store_true")
    parser.add_argument("--skip-http", action="store_true")
    parser.add_argument("--first-rep", type=int, default=1)
    opts = parser.parse_args()
    stacks = [s for s in STACKS if not opts.only or s in opts.only.split(",")]
    # Interleave stacks inside each repetition so laptop thermal drift spreads over all of them.
    for rep in range(opts.first_rep, opts.first_rep + opts.reps):
        for stack in stacks:
            outdir = RAW / stack
            outdir.mkdir(parents=True, exist_ok=True)
            if not opts.skip_http:
                bench_http(stack, STACKS[stack], rep, opts.duration, outdir)
            if not opts.skip_queue and not STACKS[stack].get("no_queue"):
                bench_queue(stack, STACKS[stack], rep, outdir)


if __name__ == "__main__":
    main()
