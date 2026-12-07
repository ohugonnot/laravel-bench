#!/usr/bin/env python3
"""Starts each stack on a clean database, runs the contract, stops it. Usage: bench/verify.py [stack ...]"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import run  # noqa: E402

failed = []
for stack in sys.argv[1:] or list(run.STACKS):
    conf = run.STACKS[stack]
    run.reset_db(conf["db"])
    log = open(f"/tmp/verify-{stack}.log", "w")
    proc = run.start_process(stack, "run.sh", log)
    try:
        run.wait_http(f"http://127.0.0.1:{conf['port']}/health")
        out = subprocess.run([sys.executable, str(Path(__file__).parent / "contract.py"), f"http://127.0.0.1:{conf['port']}"],
                             capture_output=True, text=True)
        print(f"{stack}: {out.stdout.strip().splitlines()[-1]}")
        if out.returncode:
            failed.append(stack)
            print(out.stdout)
    finally:
        run.stop_process(proc, conf)
        run.reset_db(conf["db"])
sys.exit(1 if failed else 0)
