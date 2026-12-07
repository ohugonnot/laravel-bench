<?php

namespace App\Console\Commands;

use App\Jobs\PostPublished;
use App\Models\Post;
use Illuminate\Console\Attributes\Description;
use Illuminate\Console\Attributes\Signature;
use Illuminate\Console\Command;

#[Signature('bench:enqueue {n : Number of jobs}')]
#[Description('Dispatch n PostPublished jobs for post ids 1, 2, ... cycling over the posts table')]
class BenchEnqueue extends Command
{
    public function handle(): int
    {
        $count = (int) $this->argument('n');
        $posts = Post::orderBy('id')->limit($count)->get();

        if ($posts->isEmpty()) {
            $this->error('No posts.');

            return self::FAILURE;
        }

        for ($i = 0; $i < $count; $i++) {
            PostPublished::dispatch($posts[$i % $posts->count()]);
        }

        $this->info("Dispatched {$count} jobs.");

        return self::SUCCESS;
    }
}
