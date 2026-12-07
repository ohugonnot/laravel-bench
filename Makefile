.PHONY: tools db build verify bench static report all

tools:   ## oha (load generator) and scc (line counter) into tools/
	mkdir -p tools
	curl -fsSL -o tools/oha https://github.com/hatoo/oha/releases/download/v1.17.0/oha-linux-amd64 && chmod +x tools/oha
	GOBIN=$(CURDIR)/tools GOTOOLCHAIN=go1.27.4 go install github.com/boyter/scc/v3@v3.7.0

db:      ## PostgreSQL 18 in Docker on 127.0.0.1:55432, one database per stack
	db/up.sh --reset

build:   ## production build of every stack
	for app in laravel-go laravel-rust laravel-php-fpm laravel-php-octane go-stdlib; do (cd apps/$$app && ./build.sh) || exit 1; done

verify:  ## every stack honours SPEC.md
	python3 bench/verify.py

bench:   ## load campaign, about 70 minutes
	python3 bench/run.py --reps 3 --duration 15

static:  ## build times, hand-written code, dependencies (no load test must run)
	python3 bench/static.py

report:  ## results/SUMMARY.md, results/summary.json, results/charts/*.svg
	python3 bench/report.py

all: db build verify bench static report
