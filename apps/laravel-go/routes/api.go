package routes

import (
	"go.laravel.com/config"
	"go.laravel.com/routing"

	"app/handlers/posts"
)

func API(route *routing.Router, cfg *config.Config) {
	route.Get("/posts", posts.Index)
	route.Get("/posts/{post}", posts.Show).Where("post", routing.Number)
	route.Post("/posts", posts.Store)
}
