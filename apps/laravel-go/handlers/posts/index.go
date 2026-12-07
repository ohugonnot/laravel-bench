package posts

import (
	"time"

	"go.laravel.com/model"
	"go.laravel.com/validation"
	"go.laravel.com/validation/rule"
	"go.laravel.com/web"

	"app/models"
)

const perPage = 20

type ListPosts struct {
	Sort string `json:"sort"`
}

func (f *ListPosts) Rules() validation.Rules {
	return validation.For(f,
		rule.Field(&f.Sort, rule.In("votes", "published_at")),
	)
}

type postSummary struct {
	ID            int64        `json:"id"`
	Title         string       `json:"title"`
	Votes         int64        `json:"votes"`
	PublishedAt   *time.Time   `json:"published_at"`
	Author        *models.User `json:"author"`
	CommentsCount *int         `json:"comments_count"`
}

func Index(r *web.Request) *web.Response {
	// r.Query would silently drop an invalid sort and answer 200, the spec wants a 422.
	form := ListPosts{Sort: r.URL.Query().Get("sort")}
	invalid, err := validation.Validate(r, &form)
	if err != nil {
		return web.Fail(err)
	}
	if len(invalid) > 0 {
		return web.InvalidErrors(invalid)
	}

	posts := model.Query[models.Post]().
		WhereNotNull("published_at").
		With("author").
		WithCount("comments")

	if form.Sort == "votes" {
		posts = posts.OrderByDesc("votes")
	} else {
		posts = posts.OrderByDesc("published_at")
	}

	page, err := posts.OrderByDesc("id").SimplePaginate(r, r.Page(perPage))
	if err != nil {
		return web.Fail(err)
	}

	summaries := make([]postSummary, 0, perPage)
	for _, post := range page.Items() {
		summaries = append(summaries, postSummary{
			ID:            post.ID,
			Title:         post.Title,
			Votes:         post.Votes,
			PublishedAt:   post.PublishedAt,
			Author:        post.Author,
			CommentsCount: post.CommentsCount,
		})
	}

	return web.JSON(map[string]any{"page": page.CurrentPage(), "data": summaries})
}
