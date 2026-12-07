<?php

namespace App\Http\Resources;

use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

class PostDetailResource extends JsonResource
{
    public static $wrap = null;

    public function toArray(Request $request): array
    {
        return [
            'id' => $this->id,
            'title' => $this->title,
            'body' => $this->body,
            'votes' => $this->votes,
            'published_at' => $this->published_at,
            'author' => new UserResource($this->author),
            'comments' => CommentResource::collection($this->comments),
        ];
    }
}
