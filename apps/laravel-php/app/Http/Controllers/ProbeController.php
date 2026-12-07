<?php

namespace App\Http\Controllers;

use App\Models\Post;
use Illuminate\Http\Request;

class ProbeController extends Controller
{
    public function naiveSort(Request $request)
    {
        return ['id' => Post::orderBy($request->query('col'))->limit(1)->value('id')];
    }
}
