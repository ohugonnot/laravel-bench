#!/usr/bin/env python3
"""Checks that one implementation honours SPEC.md. Usage: contract.py http://127.0.0.1:8101"""
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
failures = []


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("Content-Type", ""), err.read()


def check(name, condition, detail=""):
    if not condition:
        failures.append(f"{name}: {detail}")


def as_json(name, raw):
    try:
        return json.loads(raw)
    except ValueError:
        failures.append(f"{name}: not JSON: {raw[:200]!r}")
        return None


status, ctype, raw = call("GET", "/health")
check("health status", status == 200, status)
check("health body", raw.strip() == b"ok", raw[:50])

status, ctype, raw = call("GET", "/api/posts")
check("list status", status == 200, status)
check("list content-type", "application/json" in ctype, ctype)
page = as_json("list", raw) or {}
posts = page.get("data", [])
check("list page", page.get("page") == 1, page.get("page"))
check("list size", len(posts) == 20, len(posts))
if posts:
    first = posts[0]
    check("list keys", set(first) == {"id", "title", "votes", "published_at", "author", "comments_count"}, sorted(first))
    check("list newest first", first.get("id") == 19999, first.get("id"))
    check("list author", first.get("author") == {"id": 1 + (19999 * 7919) % 1000, "name": f"User {1 + (19999 * 7919) % 1000}"}, first.get("author"))
    check("list comments_count", all(p.get("comments_count") == 10 for p in posts), [p.get("comments_count") for p in posts][:3])
    dates = [p.get("published_at") for p in posts]
    check("list order", dates == sorted(dates, reverse=True), dates[:3])

status, _, raw = call("GET", "/api/posts?page=2")
page2 = as_json("list page 2", raw) or {}
check("list page 2", page2.get("page") == 2 and page2.get("data", [{}])[0].get("id") == 19977,(page2.get("page"), page2.get("data", [{}])[0].get("id")))

status, _, raw = call("GET", "/api/posts?sort=votes")
by_votes = (as_json("sort votes", raw) or {}).get("data", [])
check("sort votes status", status == 200, status)
check("sort votes order", [p["votes"] for p in by_votes] == sorted((p["votes"] for p in by_votes), reverse=True) and by_votes and by_votes[0]["votes"] == 499, [p.get("votes") for p in by_votes][:3])

status, _, _ = call("GET", "/api/posts?sort=vots")
check("sort invalid", status == 422, status)

status, ctype, raw = call("GET", "/api/posts/1")
check("show status", status == 200, status)
post = as_json("show", raw) or {}
check("show keys", set(post) == {"id", "title", "body", "votes", "published_at", "author", "comments"}, sorted(post))
comments = post.get("comments", [])
check("show comments", [c.get("id") for c in comments] == list(range(1, 11)), [c.get("id") for c in comments])
if comments:
    check("show comment keys", set(comments[0]) == {"id", "body", "created_at", "author"}, sorted(comments[0]))
    check("show comment author", comments[0].get("author") == {"id": 1 + 6007 % 1000, "name": f"User {1 + 6007 % 1000}"}, comments[0].get("author"))

status, _, raw = call("GET", "/api/posts/10")
check("show unpublished", status == 200 and (as_json("show 10", raw) or {}).get("published_at", "x") is None, status)

for missing in ("/api/posts/999999", "/api/posts/abc"):
    status, ctype, raw = call("GET", missing)
    check(f"404 {missing}", status == 404, status)
    check(f"404 json {missing}", "message" in (as_json(missing, raw) or {}), raw[:100])

status, _, raw = call("POST", "/api/posts", {"user_id": 3, "title": "Hello bench", "body": "A body."})
check("create status", status == 201, (status, raw[:300]))
created = as_json("create", raw) or {}
check("create keys", set(created) == {"id", "user_id", "title", "body", "votes", "published_at"}, sorted(created))
check("create values", created.get("user_id") == 3 and created.get("votes") == 0 and created.get("published_at"), created)

invalid_bodies = {
    "title": {"user_id": 3, "title": "ab", "body": "x"},
    "body": {"user_id": 3, "title": "Valid title", "body": ""},
    "user_id": {"user_id": 999999, "title": "Valid title", "body": "x"},
}
for field, body in invalid_bodies.items():
    status, _, raw = call("POST", "/api/posts", body)
    errors = (as_json(f"invalid {field}", raw) or {}).get("errors", {})
    check(f"invalid {field} status", status == 422, (status, raw[:200]))
    check(f"invalid {field} errors", field in errors, errors)

status, _, raw = call("POST", "/api/posts", {})
check("empty body", status == 422 and {"title", "body", "user_id"} <= set((as_json("empty", raw) or {}).get("errors", {})), (status, raw[:200]))

for col in ("votes", "vots", "id; DROP TABLE x"):
    status, _, raw = call("GET", "/probe/naive-sort?col=" + urllib.request.quote(col))
    print(f"probe naive-sort col={col!r}: {status} {raw[:160]!r}")

if failures:
    print(f"\nFAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("\nOK: contract honoured")
