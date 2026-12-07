<?php

namespace App\Http\Controllers;

use App\Http\Requests\ListPostsRequest;
use App\Http\Requests\StorePostRequest;
use App\Http\Resources\CreatedPostResource;
use App\Http\Resources\PostDetailResource;
use App\Http\Resources\PostResource;
use App\Jobs\PostPublished;
use App\Models\Post;
use Illuminate\Support\Facades\DB;

class PostController extends Controller
{
    private const PER_PAGE = 20;

    public function index(ListPostsRequest $request)
    {
        $page = (int) $request->validated('page', 1);
        $sort = $request->validated('sort', 'published_at');

        $posts = Post::published()
            ->with('author:id,name')
            ->withCount('comments')
            ->orderByDesc($sort)
            ->orderByDesc('id')
            ->forPage($page, self::PER_PAGE)
            ->get();

        return PostResource::collection($posts)->additional(['page' => $page]);
    }

    public function show(int $id)
    {
        $post = Post::with(['author:id,name', 'comments' => fn ($query) => $query->orderBy('id'), 'comments.author:id,name'])
            ->findOrFail($id);

        return new PostDetailResource($post);
    }

    public function store(StorePostRequest $request)
    {
        $post = DB::transaction(function () use ($request) {
            $post = Post::create($request->validated() + ['votes' => 0, 'published_at' => now()]);
            PostPublished::dispatch($post);

            return $post;
        });

        return (new CreatedPostResource($post))->response()->setStatusCode(201);
    }
}
