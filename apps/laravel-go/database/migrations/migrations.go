package migrations

import "go.laravel.com/db"

// users, posts and comments belong to the shared bench schema, so only the queue tables are migrated here.
var All = []db.Migration{
	{Name: "0001_01_01_000002_create_jobs_table", Run: createJobsTable},
}
