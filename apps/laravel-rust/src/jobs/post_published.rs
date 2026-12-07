use laravel::model::update;
use laravel::queue::{Queueable, job};

use crate::models::{Post, User};

#[derive(Queueable)]
pub struct PostPublished {
    pub post_id: i64,
}

#[job]
impl PostPublished {
    async fn handle(self) -> laravel::Result<()> {
        let post = Post::find_or_fail(self.post_id).await?;

        update!(User::query().filter(User::id.eq(post.user_id)) {
            updated_at: laravel::now(),
        })
        .await?;

        Ok(())
    }
}
