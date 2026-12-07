package commands

import (
	"context"
	"strconv"

	laravel "go.laravel.com"
	"go.laravel.com/console"
	"go.laravel.com/queue"

	"app/jobs"
)

// Rows in the shared posts table.
const postCount = 20000

// EnqueuePostPublished dispatches PostPublished jobs, cycling over the post ids.
type EnqueuePostPublished struct{}

func (*EnqueuePostPublished) Name() string        { return "posts:enqueue" }
func (*EnqueuePostPublished) Description() string { return "Dispatch N PostPublished jobs" }

func (*EnqueuePostPublished) Arguments() []laravel.Argument {
	return []laravel.Argument{{Name: "N", Description: "How many jobs to dispatch", Required: true}}
}

func (*EnqueuePostPublished) Run(ctx context.Context, c *console.Console) error {
	count, err := strconv.Atoi(c.Args[0])
	if err != nil {
		return err
	}

	for i := range count {
		if _, err := queue.Dispatch(ctx, jobs.PostPublished{PostID: int64(i%postCount) + 1}); err != nil {
			return err
		}
	}

	c.Successf("Dispatched %d jobs.", count)

	return nil
}
