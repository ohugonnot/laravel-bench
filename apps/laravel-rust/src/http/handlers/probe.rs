use laravel::prelude::*;
use serde_json::json;

use crate::models::Post;

pub async fn naive_sort(Query(params): Query<SortParams>) -> laravel::Result<Json<serde_json::Value>> {
    let post = Post::query().order_by(params.col.as_str()).first_or_fail().await?;

    Ok(Json(json!({ "id": post.id })))
}

#[laravel::query]
pub struct SortParams {
    #[default = "id".to_string()]
    col: String,
}
