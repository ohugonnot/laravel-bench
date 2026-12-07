<?php

namespace App\Jobs;

use App\Models\Post;
use App\Models\User;
use Illuminate\Contracts\Queue\ShouldQueue;
use Illuminate\Foundation\Queue\Queueable;
use Illuminate\Queue\SerializesModels;

class PostPublished implements ShouldQueue
{
    use Queueable, SerializesModels;

    public function __construct(public Post $post) {}

    public function handle(): void
    {
        User::whereKey($this->post->user_id)->touch();
    }
}
