<?php

namespace App\Http\Resources;

use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

class PostResource extends JsonResource
{
    public function toArray(Request $request): array
    {
        return [
            'id' => $this->id,
            'title' => $this->title,
            'votes' => $this->votes,
            'published_at' => $this->published_at,
            'author' => new UserResource($this->author),
            'comments_count' => $this->comments_count,
        ];
    }
}
