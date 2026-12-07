package posts

import (
	"context"
	"net/http"
	"time"

	"go.laravel.com/date"
	"go.laravel.com/db"
	"go.laravel.com/model"
	"go.laravel.com/queue"
	"go.laravel.com/validation"
	"go.laravel.com/validation/rule"
	"go.laravel.com/web"

	"app/jobs"
	"app/models"
)

type StorePost struct {
	UserID int64  `json:"user_id"`
	Title  string `json:"title"`
	Body   string `json:"body"`
}

func (f *StorePost) Rules() validation.Rules {
	return validation.For(f,
		rule.Field(&f.UserID, rule.Required, model.Exists[models.User]()),
		rule.Field(&f.Title, rule.Required, rule.Min(3), rule.Max(200)),
		rule.Field(&f.Body, rule.Required, rule.Max(10000)),
	)
}

type createdPost struct {
	ID          int64      `json:"id"`
	UserID      int64      `json:"user_id"`
	Title       string     `json:"title"`
	Body        string     `json:"body"`
	Votes       int64      `json:"votes"`
	PublishedAt *time.Time `json:"published_at"`
}

func Store(r *web.Request) *web.Response {
	form, err := r.Validate[StorePost]()
	if err != nil {
		return web.Fail(err)
	}

	publishedAt := date.Now(r)
	post := models.Post{UserID: form.UserID, Title: form.Title, Body: form.Body, PublishedAt: &publishedAt}

	err = db.Transaction(r, func(ctx context.Context) error {
		if err := model.Create(ctx, &post); err != nil {
			return err
		}

		_, err := queue.Dispatch(ctx, jobs.PostPublished{PostID: post.ID})

		return err
	})
	if err != nil {
		return web.Fail(err)
	}

	return web.JSON(createdPost{
		ID:          post.ID,
		UserID:      post.UserID,
		Title:       post.Title,
		Body:        post.Body,
		Votes:       post.Votes,
		PublishedAt: post.PublishedAt,
	}).WithStatus(http.StatusCreated)
}
