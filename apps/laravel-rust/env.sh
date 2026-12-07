# Sourced by run.sh, worker.sh and enqueue.sh. Real environment variables beat .env, so no .env file is needed.
export PATH="$HOME/.cargo/bin:$PATH"
export APP_ENV=production
export APP_DEBUG="${APP_DEBUG:-false}"
export APP_URL=http://127.0.0.1:8102
export APP_KEY="${APP_KEY:-base64:K65cAe6sAjRBPvQqETHEfsLn4iMMjHLWKt9neoRPXR4=}"
export DATABASE_URL="postgres://bench:bench@127.0.0.1:55432/bench_lrs"
export DB_CONNECTION=postgres
export DB_MAX_CONNECTIONS=20
export QUEUE_CONNECTION=database
export SERVER_HOST=127.0.0.1
export SERVER_PORT=8102
export LOG_LEVEL=warn
