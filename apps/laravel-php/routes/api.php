<?php

use App\Http\Controllers\HealthController;
use App\Http\Controllers\PostController;
use App\Http\Controllers\ProbeController;
use Illuminate\Support\Facades\Route;

Route::get('/health', HealthController::class);

Route::prefix('api')->group(function () {
    Route::get('/posts', [PostController::class, 'index']);
    Route::get('/posts/{id}', [PostController::class, 'show'])->whereNumber('id');
    Route::post('/posts', [PostController::class, 'store']);
});

Route::get('/probe/naive-sort', [ProbeController::class, 'naiveSort']);
