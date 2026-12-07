package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
)

const usage = "usage: app serve | worker | migrate | enqueue N"

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	if err := run(ctx, os.Args[1:]); err != nil {
		slog.Error("fatal", "err", err)
		os.Exit(1)
	}
}

func run(ctx context.Context, args []string) error {
	if len(args) == 0 {
		return errors.New(usage)
	}

	pool, err := openPool(ctx, getenv("DATABASE_URL", "postgres://bench:bench@127.0.0.1:55432/bench_std"))
	if err != nil {
		return err
	}
	defer pool.Close()

	switch args[0] {
	case "serve":
		return serve(ctx, pool, getenv("ADDR", ":8105"))
	case "worker":
		return runWorker(ctx, pool)
	case "migrate":
		return migrate(ctx, pool)
	case "enqueue":
		if len(args) != 2 {
			return errors.New(usage)
		}
		n, err := strconv.Atoi(args[1])
		if err != nil || n < 1 {
			return fmt.Errorf("enqueue: %q is not a positive number", args[1])
		}
		return enqueue(ctx, pool, n)
	default:
		return errors.New(usage)
	}
}

func openPool(ctx context.Context, url string) (*pgxpool.Pool, error) {
	cfg, err := pgxpool.ParseConfig(url)
	if err != nil {
		return nil, fmt.Errorf("parse database url: %w", err)
	}
	maxConns, err := strconv.Atoi(getenv("DB_MAX_CONNECTIONS", "20"))
	if err != nil || maxConns < 1 {
		return nil, fmt.Errorf("DB_MAX_CONNECTIONS must be a positive integer")
	}
	cfg.MaxConns = int32(maxConns)

	pool, err := pgxpool.NewWithConfig(ctx, cfg)
	if err != nil {
		return nil, fmt.Errorf("open pool: %w", err)
	}
	return pool, nil
}

func serve(ctx context.Context, pool *pgxpool.Pool, addr string) error {
	srv := &http.Server{
		Addr:              addr,
		Handler:           newRouter(pool),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	serveErr := make(chan error, 1)
	go func() { serveErr <- srv.ListenAndServe() }()
	slog.Info("listening", "addr", addr)

	select {
	case err := <-serveErr:
		return err
	case <-ctx.Done():
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	return srv.Shutdown(shutdownCtx)
}

func getenv(key, fallback string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return fallback
}
