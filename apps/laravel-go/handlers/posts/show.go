package posts

import (
	"time"

	"go.laravel.com/model"
	"go.laravel.com/web"

	"app/models"
)

type postDetail struct {
	ID          int64            `json:"id"`
	Title       string           `json:"title"`
	Body        string           `json:"body"`
	Votes       int64            `json:"votes"`
	PublishedAt *time.Time       `json:"published_at"`
	Author      *models.User     `json:"author"`
	Comments    []models.Comment `json:"comments"`
}

func Show(r *web.Request) *web.Response {
	post, err := model.Query[models.Post]().
		With("author").
		WithQuery("comments", func(q *model.Builder[models.Comment]) *model.Builder[models.Comment] {
			return q.OrderBy("id").With("author")
		}).
		FromRoute(r, "post")
	if err != nil {
		return web.Fail(err)
	}

	return web.JSON(postDetail{
		ID:          post.ID,
		Title:       post.Title,
		Body:        post.Body,
		Votes:       post.Votes,
		PublishedAt: post.PublishedAt,
		Author:      post.Author,
		Comments:    post.Comments,
	})
}
