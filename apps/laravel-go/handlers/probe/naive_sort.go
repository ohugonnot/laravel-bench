package probe

import (
	"go.laravel.com/model"
	"go.laravel.com/web"

	"app/models"
)

func NaiveSort(r *web.Request) *web.Response {
	post, err := model.Query[models.Post]().OrderBy(r.URL.Query().Get("col")).First(r)
	if err != nil {
		return web.Fail(err)
	}

	return web.JSON(map[string]int64{"id": post.ID})
}
