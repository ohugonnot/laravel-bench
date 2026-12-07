# Sourced by run.sh, worker.sh and enqueue.sh. Process variables beat .env, so no .env file is needed.
# Throwaway key: this repo is a public benchmark, nothing here is a secret.
export APP_NAME=bench
export APP_ENV=production
export APP_DEBUG=false
export APP_KEY="${APP_KEY:-base64:YmVuY2gtbGFyYXZlbC1nby1ub3QtYS1zZWNyZXQhISE=}"
export APP_URL=http://127.0.0.1:8101
export SERVER_HOST=127.0.0.1
export SERVER_PORT=8101
export DATABASE_URL="postgres://bench:bench@127.0.0.1:55432/bench_lgo"
export DB_MAX_CONNECTIONS=20
export QUEUE_CONNECTION=database
export LOG_CHANNEL=stderr
export LOG_LEVEL=warning
