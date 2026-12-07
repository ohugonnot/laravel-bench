package jobs

import (
	"context"

	"go.laravel.com/date"
	"go.laravel.com/db"
	"go.laravel.com/model"

	"app/models"
)

type PostPublished struct {
	PostID int64
}

func (j PostPublished) Handle(ctx context.Context) error {
	post, err := model.Find[models.Post](ctx, j.PostID)
	if err != nil {
		return err
	}

	_, err = model.Query[models.User]().
		WhereEq("id", post.UserID).
		Update(ctx, db.Values{"updated_at": date.Now(ctx)})

	return err
}
