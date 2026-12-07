package routes

import (
	"go.laravel.com/config"
	"go.laravel.com/routing"
	"go.laravel.com/web"

	"app/handlers/probe"
)

func Bare(route *routing.Router, cfg *config.Config) {
	route.Get("/health", func(*web.Request) *web.Response { return web.Text("ok") })
	route.Get("/probe/naive-sort", probe.NaiveSort)
}
