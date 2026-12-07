package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

const (
	postPublished = "PostPublished"
	maxAttempts   = 3
	retryDelay    = 10 * time.Second
	idlePoll      = 500 * time.Millisecond
)

// The queue is a table, so a job inserted in a request's transaction commits or vanishes with the post.
const createJobsTable = `
CREATE TABLE IF NOT EXISTS jobs (
    id           bigserial PRIMARY KEY,
    payload      jsonb NOT NULL,
    attempts     integer NOT NULL DEFAULT 0,
    available_at timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'UTC'),
    created_at   timestamp NOT NULL DEFAULT (now() AT TIME ZONE 'UTC')
)`

type job struct {
	Type   string `json:"type"`
	PostID int64  `json:"post_id"`
}

func migrate(ctx context.Context, pool *pgxpool.Pool) error {
	if _, err := pool.Exec(ctx, createJobsTable); err != nil {
		return fmt.Errorf("create jobs table: %w", err)
	}
	return nil
}

func insertPostPublished(ctx context.Context, tx pgx.Tx, postID int64) error {
	payload, err := json.Marshal(job{Type: postPublished, PostID: postID})
	if err != nil {
		return fmt.Errorf("encode job: %w", err)
	}
	if _, err := tx.Exec(ctx, `INSERT INTO jobs (payload) VALUES ($1)`, payload); err != nil {
		return fmt.Errorf("insert job: %w", err)
	}
	return nil
}

// enqueue dispatches n jobs for post ids 1, 2, ... wrapping around the posts table.
func enqueue(ctx context.Context, pool *pgxpool.Pool, n int) error {
	var postCount int
	if err := pool.QueryRow(ctx, `SELECT count(*) FROM posts`).Scan(&postCount); err != nil {
		return fmt.Errorf("count posts: %w", err)
	}
	if postCount == 0 {
		return errors.New("enqueue: no posts")
	}

	batch := &pgx.Batch{}
	for i := 0; i < n; i++ {
		payload, err := json.Marshal(job{Type: postPublished, PostID: int64(1 + i%postCount)})
		if err != nil {
			return fmt.Errorf("encode job: %w", err)
		}
		batch.Queue(`INSERT INTO jobs (payload) VALUES ($1)`, payload)
	}

	tx, err := pool.Begin(ctx)
	if err != nil {
		return fmt.Errorf("begin: %w", err)
	}
	defer tx.Rollback(ctx) //nolint:errcheck // no-op after commit

	if err := tx.SendBatch(ctx, batch).Close(); err != nil {
		return fmt.Errorf("insert jobs: %w", err)
	}
	return tx.Commit(ctx)
}

// runWorker handles one job at a time until ctx is cancelled.
func runWorker(ctx context.Context, pool *pgxpool.Pool) error {
	slog.Info("worker started")
	for ctx.Err() == nil {
		handled, err := workOnce(ctx, pool)
		switch {
		case err != nil && ctx.Err() == nil:
			slog.Error("worker", "err", err)
			sleep(ctx, time.Second)
		case !handled:
			sleep(ctx, idlePoll)
		}
	}
	return nil
}

// workOnce runs the oldest ready job inside the transaction that holds its row lock.
// A crash mid-job rolls back, so the job is picked up again (at-least-once).
func workOnce(ctx context.Context, pool *pgxpool.Pool) (bool, error) {
	tx, err := pool.Begin(ctx)
	if err != nil {
		return false, fmt.Errorf("begin: %w", err)
	}
	defer tx.Rollback(ctx) //nolint:errcheck // no-op after commit

	var (
		jobID    int64
		payload  []byte
		attempts int
	)
	err = tx.QueryRow(ctx, `
		SELECT id, payload, attempts FROM jobs
		WHERE available_at <= now() AT TIME ZONE 'UTC'
		ORDER BY id
		FOR UPDATE SKIP LOCKED
		LIMIT 1`).Scan(&jobID, &payload, &attempts)
	if errors.Is(err, pgx.ErrNoRows) {
		return false, nil
	}
	if err != nil {
		return false, fmt.Errorf("claim job: %w", err)
	}

	if err := handleJob(ctx, tx, payload); err != nil {
		// The job's own writes must not survive; record the failure on a clean transaction.
		_ = tx.Rollback(ctx)
		return true, recordFailure(ctx, pool, jobID, attempts, err)
	}

	if _, err := tx.Exec(ctx, `DELETE FROM jobs WHERE id = $1`, jobID); err != nil {
		return true, fmt.Errorf("delete job %d: %w", jobID, err)
	}
	return true, tx.Commit(ctx)
}

func handleJob(ctx context.Context, tx pgx.Tx, payload []byte) error {
	var j job
	if err := json.Unmarshal(payload, &j); err != nil {
		return fmt.Errorf("decode job: %w", err)
	}
	if j.Type != postPublished {
		return fmt.Errorf("unknown job type %q", j.Type)
	}

	var userID int64
	if err := tx.QueryRow(ctx, `SELECT user_id FROM posts WHERE id = $1`, j.PostID).Scan(&userID); err != nil {
		return fmt.Errorf("load post %d: %w", j.PostID, err)
	}
	if _, err := tx.Exec(ctx, `UPDATE users SET updated_at = now() AT TIME ZONE 'UTC' WHERE id = $1`, userID); err != nil {
		return fmt.Errorf("touch user %d: %w", userID, err)
	}
	return nil
}

func recordFailure(ctx context.Context, pool *pgxpool.Pool, jobID int64, attempts int, cause error) error {
	slog.Error("job failed", "job", jobID, "attempt", attempts+1, "err", cause)

	if attempts+1 >= maxAttempts {
		// Dropped for good: a failed_jobs table would be one more migration to write.
		if _, err := pool.Exec(ctx, `DELETE FROM jobs WHERE id = $1`, jobID); err != nil {
			return fmt.Errorf("drop job %d: %w", jobID, err)
		}
		return nil
	}
	_, err := pool.Exec(ctx,
		`UPDATE jobs SET attempts = attempts + 1, available_at = (now() AT TIME ZONE 'UTC') + make_interval(secs => $2) WHERE id = $1`,
		jobID, retryDelay.Seconds())
	if err != nil {
		return fmt.Errorf("record failure of job %d: %w", jobID, err)
	}
	return nil
}

func sleep(ctx context.Context, d time.Duration) {
	select {
	case <-ctx.Done():
	case <-time.After(d):
	}
}
