#!/usr/bin/env python3
"""Two follow-up checks behind numbers in results/extra/README.md.

  probes.py health STACK...   /health three times in one server process, twice: machine noise or the stack?
  probes.py sessions STACK... PostgreSQL sessions opened during 10 s of list traffic at 32 connections
"""
import sys
import time

import run as R


def health_rps(port):
    out = R.oha(["-z", "10s", "-w", "-c", "64", f"http://127.0.0.1:{port}/health"])
    return round(out["summary"]["requestsPerSec"])


def started(stack):
    conf = R.STACKS[stack]
    proc = R.start_process(stack, "run.sh", open(f"/tmp/probe-{stack}.log", "w"))
    R.wait_http(f"http://127.0.0.1:{conf['port']}/health")
    time.sleep(2)
    return conf, proc


def sessions(db):
    return int(R.psql(db, "select sessions from pg_stat_database where datname = current_database()"))


def main():
    mode, stacks = sys.argv[1], sys.argv[2:]
    for stack in stacks:
        if mode == "health":
            for life in (1, 2):
                state = R.machine_state()
                conf, proc = started(stack)
                rps = [health_rps(conf["port"]) for _ in range(3)]
                R.stop_process(proc, conf)
                print(stack, "process", life, state, rps, flush=True)
        elif mode == "sessions":
            conf, proc = started(stack)
            before = sessions(conf["db"])
            out = R.oha(["-z", "10s", "-c", "32", "--rand-regex-url", f"http://127.0.0.1:{conf['port']}/api/posts\\?page=[1-9][0-9]?"])
            after = sessions(conf["db"])
            R.stop_process(proc, conf)
            print(stack, "requests", out["statusCodeDistribution"].get("200", 0), "new sessions", after - before, flush=True)


if __name__ == "__main__":
    main()
