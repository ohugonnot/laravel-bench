use laravel::db;
use laravel::model::create;
use laravel::prelude::*;
use laravel::time::Timestamp;
use laravel::validation::invalid;
use serde::Serialize;

use crate::jobs::PostPublished;
use crate::models::{Comment, Post, User};

const PER_PAGE: u64 = 20;

#[laravel::query]
pub struct ListPosts {
    #[default = 1]
    #[validate(min_value(1))]
    page: u64,
    sort: Option<String>,
}

#[laravel::input(fills = Post)]
#[validate(anyone)]
pub struct NewPost {
    #[validate(required, exists(User::id))]
    user_id: i64,
    #[validate(required, min_length(3), max_length(200))]
    title: String,
    #[validate(required, min_length(1), max_length(10000))]
    body: String,
}

#[derive(Serialize)]
pub struct Author {
    id: i64,
    name: String,
}

impl From<&User> for Author {
    fn from(user: &User) -> Self {
        Self { id: user.id, name: user.name.clone() }
    }
}

#[derive(Serialize)]
pub struct PostSummary {
    id: i64,
    title: String,
    votes: i32,
    published_at: Option<Timestamp>,
    author: Author,
    comments_count: u64,
}

#[derive(Serialize)]
pub struct PostPage {
    page: u64,
    data: Vec<PostSummary>,
}

#[derive(Serialize)]
pub struct NewPostCreated {
    id: i64,
    user_id: i64,
    title: String,
    body: String,
    votes: i32,
    published_at: Option<Timestamp>,
}

#[derive(Serialize)]
pub struct PostDetail {
    id: i64,
    title: String,
    body: String,
    votes: i32,
    published_at: Option<Timestamp>,
    author: Author,
    comments: Vec<CommentDetail>,
}

#[derive(Serialize)]
pub struct CommentDetail {
    id: i64,
    body: String,
    created_at: Option<Timestamp>,
    author: Author,
}

pub async fn index(Query(input): Query<ListPosts>) -> laravel::Result<Json<PostPage>> {
    let page = input.page;

    // Query<T> silently drops a bad value, so the sort check is done here to answer 422.
    let published = Post::query().filter(Post::published_at.is_not_null());
    let sorted = match input.sort.as_deref() {
        Some("votes") => published.order_by(Post::votes.desc()),
        Some("published_at") | None => published.order_by(Post::published_at.desc()),
        Some(_) => invalid!(sort => "The selected sort is invalid."),
    };

    let posts = sorted
        .order_by(Post::id.desc())
        .with(Post::author)
        .with_count(Post::comments)
        .for_page(page, PER_PAGE)
        .get()
        .await?;

    let data = posts
        .iter()
        .map(|post| PostSummary {
            id: post.id,
            title: post.title.clone(),
            votes: post.votes,
            published_at: post.published_at,
            author: Author::from(&*post.author),
            comments_count: post.comments.count(),
        })
        .collect();

    Ok(Json(PostPage { page, data }))
}

pub async fn show(mut post: Post) -> laravel::Result<Json<PostDetail>> {
    post.load((
        Post::author,
        Post::comments
            .query(|comments| comments.order_by(Comment::id))
            .with(Comment::author),
    ))
    .await?;

    let comments = post
        .comments
        .iter()
        .map(|comment| CommentDetail {
            id: comment.id,
            body: comment.body.clone(),
            created_at: comment.created_at,
            author: Author::from(&*comment.author),
        })
        .collect();

    Ok(Json(PostDetail {
        id: post.id,
        title: post.title.clone(),
        body: post.body.clone(),
        votes: post.votes,
        published_at: post.published_at,
        author: Author::from(&*post.author),
        comments,
    }))
}

pub async fn store(Valid(input): Valid<NewPost>) -> laravel::Result<(StatusCode, Json<NewPostCreated>)> {
    let post = db::transaction(async |_tx| {
        let post = create!(Post { published_at: laravel::now(), ..input }).await?;

        PostPublished { post_id: post.id }.dispatch().await?;

        Ok(post)
    })
    .await?;

    Ok((StatusCode::CREATED, Json(NewPostCreated {
        id: post.id,
        user_id: post.user_id,
        title: post.title,
        body: post.body,
        votes: post.votes,
        published_at: post.published_at,
    })))
}
