#!/usr/bin/env python3
"""Static measures: hand-written code, dependencies, artifact size, clean and incremental build times.
Writes results/static.json. Run it when no load test is running: builds use every core."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPS = ROOT / "apps"
SCC = ROOT / "tools" / "scc"
ENV = dict(os.environ, GOTOOLCHAIN="go1.27.4", PATH=f"{Path.home()}/.cargo/bin:" + os.environ["PATH"])
SOURCE = re.compile(r"\.(go|rs|php)$")

# app dir, file holding the hand-written list, the file touched for the incremental build
CODEBASES = {
    "laravel-go": ("laravel-go", "handlers/posts/index.go"),
    "laravel-rust": ("laravel-rust", "src/http/handlers/posts.rs"),
    "laravel-php": ("laravel-php", None),
    "go-stdlib": ("go-stdlib", "server.go"),
}


def sh(cmd, cwd, env=ENV):
    return subprocess.run(cmd, cwd=cwd, env=env, shell=True, check=True, capture_output=True, text=True).stdout


def hand_written(app_dir):
    listed = [line.strip() for line in (app_dir / "FILES.txt").read_text().splitlines()]
    files = [f for f in listed if SOURCE.search(f) and (app_dir / f).is_file()]
    tests = [f for f in files if f.endswith("_test.go") or "/tests/" in f or f.startswith("tests/")]
    code = [f for f in files if f not in tests]

    def count(paths):
        if not paths:
            return 0
        out = sh(f"{SCC} --no-cocomo -f json " + " ".join(paths), app_dir)
        return sum(lang["Code"] for lang in json.loads(out))

    return {"files": len(code), "code_lines": count(code), "test_files": len(tests), "test_lines": count(tests)}


def timed(cmd, cwd, env=ENV):
    start = time.time()
    subprocess.run(cmd, cwd=cwd, env=env, shell=True, check=True, capture_output=True)
    return round(time.time() - start, 1)


def go_builds(app_dir, touch):
    with tempfile.TemporaryDirectory() as cache:
        env = dict(ENV, GOCACHE=cache)
        build = 'go build -trimpath -ldflags="-s -w" -o /tmp/bench-static-bin .'
        clean = timed(build, app_dir, env)
        (app_dir / touch).touch()
        incremental = timed(build, app_dir, env)
    size = os.path.getsize("/tmp/bench-static-bin")
    os.remove("/tmp/bench-static-bin")
    modules = len(sh("go list -m all", app_dir).split("\n")) - 2
    return {"clean_build_s": clean, "incremental_build_s": incremental, "artifact_mb": round(size / 1e6, 1), "dependencies": modules}


def rust_builds(app_dir, touch):
    target = Path(tempfile.mkdtemp())
    try:
        # The app config sets build.build-dir to a shared cache: point it at the temp dir too.
        env = dict(ENV, CARGO_TARGET_DIR=str(target), CARGO_BUILD_BUILD_DIR=str(target / "build"))
        clean = timed("cargo build --release -q", app_dir, env)
        (app_dir / touch).touch()
        incremental = timed("cargo build --release -q", app_dir, env)
        size = os.path.getsize(target / "release" / "laravel-rust-bench")
    finally:
        shutil.rmtree(target)
    lock = (app_dir / "Cargo.lock").read_text()
    crates = lock.count("[[package]]") - 1
    return {"clean_build_s": clean, "incremental_build_s": incremental, "artifact_mb": round(size / 1e6, 1), "dependencies": crates}


def php_builds(app_dir):
    lock = json.loads((app_dir / "composer.lock").read_text())
    with tempfile.TemporaryDirectory() as copy:
        shutil.copytree(app_dir, copy, dirs_exist_ok=True, ignore=shutil.ignore_patterns("vendor", "node_modules", "frankenphp"))
        clean = timed("composer install --no-dev -o -q && php artisan config:cache -q && php artisan route:cache -q", copy)
    vendor_mb = int(sh("du -sb vendor", app_dir).split()[0]) / 1e6
    image_mb = int(sh("docker image inspect -f '{{.Size}}' bench-php-fpm:8.6", app_dir)) / 1e6
    franken_mb = os.path.getsize(app_dir / "frankenphp") / 1e6
    return {"clean_build_s": clean, "incremental_build_s": 0.0, "dependencies": len(lock["packages"]),
            "vendor_mb": round(vendor_mb, 1), "fpm_image_mb": round(image_mb, 1), "frankenphp_binary_mb": round(franken_mb, 1)}


def main():
    report = {}
    for name, (folder, touch) in CODEBASES.items():
        app_dir = APPS / folder
        entry = {"hand_written": hand_written(app_dir)}
        if name in ("laravel-go", "go-stdlib"):
            entry.update(go_builds(app_dir, touch))
        elif name == "laravel-rust":
            entry.update(rust_builds(app_dir, touch))
        else:
            entry.update(php_builds(app_dir))
        report[name] = entry
        print(name, json.dumps(entry), flush=True)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "static.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
