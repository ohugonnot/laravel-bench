use laravel::console::{Console, command};

use crate::jobs::PostPublished;

/// Dispatch PostPublished jobs for posts 1..=count, cycling over the first posts.
#[command("posts:enqueue")]
async fn enqueue_post_published(
    /// How many jobs to dispatch.
    count: i64,
    console: &mut Console,
) -> laravel::Result<()> {
    for index in 0..count {
        PostPublished { post_id: index % 20_000 + 1 }.dispatch().await?;
    }

    console.success(format!("Dispatched {count} jobs."));

    Ok(())
}
