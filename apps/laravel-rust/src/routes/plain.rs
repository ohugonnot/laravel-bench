use laravel::prelude::*;

use crate::http::handlers::probe;

pub fn routes(route: &mut Router) {
    route.get("/health", async || "ok");
    route.get("/probe/naive-sort", probe::naive_sort);
}
