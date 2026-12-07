package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"strconv"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

const pageSize = 20

type server struct {
	pool *pgxpool.Pool
}

func newRouter(pool *pgxpool.Pool) http.Handler {
	s := &server{pool: pool}

	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", s.health)
	mux.HandleFunc("GET /api/posts", s.listPosts)
	mux.HandleFunc("GET /api/posts/{id}", s.showPost)
	mux.HandleFunc("POST /api/posts", s.createPost)
	mux.HandleFunc("GET /probe/naive-sort", s.naiveSort)
	return mux
}

type author struct {
	ID   int64  `json:"id"`
	Name string `json:"name"`
}

type listedPost struct {
	ID            int64      `json:"id"`
	Title         string     `json:"title"`
	Votes         int32      `json:"votes"`
	PublishedAt   *time.Time `json:"published_at"`
	Author        author     `json:"author"`
	CommentsCount int64      `json:"comments_count"`
}

type comment struct {
	ID        int64     `json:"id"`
	Body      string    `json:"body"`
	CreatedAt time.Time `json:"created_at"`
	Author    author    `json:"author"`
}

type postDetail struct {
	ID          int64      `json:"id"`
	Title       string     `json:"title"`
	Body        string     `json:"body"`
	Votes       int32      `json:"votes"`
	PublishedAt *time.Time `json:"published_at"`
	Author      author     `json:"author"`
	Comments    []comment  `json:"comments"`
}

type createdPost struct {
	ID          int64     `json:"id"`
	UserID      int64     `json:"user_id"`
	Title       string    `json:"title"`
	Body        string    `json:"body"`
	Votes       int32     `json:"votes"`
	PublishedAt time.Time `json:"published_at"`
}

func (s *server) health(w http.ResponseWriter, _ *http.Request) {
	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	_, _ = w.Write([]byte("ok"))
}

// listSortColumns is the allow-list that makes interpolating the column into ORDER BY safe.
var listSortColumns = map[string]string{
	"published_at": "published_at",
	"votes":        "votes",
}

func (s *server) listPosts(w http.ResponseWriter, r *http.Request) {
	query := r.URL.Query()

	page := 1
	if raw := query.Get("page"); raw != "" {
		parsed, err := strconv.Atoi(raw)
		if err != nil || parsed < 1 {
			writeValidationError(w, fieldErrors{"page": {"The page field must be a positive integer."}})
			return
		}
		page = parsed
	}

	sortKey := "published_at"
	if query.Has("sort") {
		sortKey = query.Get("sort")
	}
	column, ok := listSortColumns[sortKey]
	if !ok {
		writeValidationError(w, fieldErrors{"sort": {"The selected sort is invalid."}})
		return
	}

	// Page first, then count: a count in the outer SELECT would also run for every row OFFSET skips.
	rows, err := s.pool.Query(r.Context(), fmt.Sprintf(`
		WITH page AS (
			SELECT id, user_id, title, votes, published_at
			FROM posts
			WHERE published_at IS NOT NULL
			ORDER BY %[1]s DESC, id DESC
			LIMIT %[2]d OFFSET $1
		)
		SELECT page.id, page.title, page.votes, page.published_at, u.id, u.name,
		       (SELECT count(*) FROM comments c WHERE c.post_id = page.id)
		FROM page
		JOIN users u ON u.id = page.user_id
		ORDER BY page.%[1]s DESC, page.id DESC`, column, pageSize), (page-1)*pageSize)
	if err != nil {
		writeServerError(w, r, fmt.Errorf("list posts: %w", err))
		return
	}
	defer rows.Close()

	posts := make([]listedPost, 0, pageSize)
	for rows.Next() {
		var p listedPost
		if err := rows.Scan(&p.ID, &p.Title, &p.Votes, &p.PublishedAt, &p.Author.ID, &p.Author.Name, &p.CommentsCount); err != nil {
			writeServerError(w, r, fmt.Errorf("scan post: %w", err))
			return
		}
		posts = append(posts, p)
	}
	if err := rows.Err(); err != nil {
		writeServerError(w, r, fmt.Errorf("list posts: %w", err))
		return
	}

	writeJSON(w, http.StatusOK, map[string]any{"page": page, "data": posts})
}

func (s *server) showPost(w http.ResponseWriter, r *http.Request) {
	id, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
	if err != nil || id < 1 {
		writeNotFound(w)
		return
	}

	post, err := s.loadPost(r.Context(), id)
	if errors.Is(err, pgx.ErrNoRows) {
		writeNotFound(w)
		return
	}
	if err != nil {
		writeServerError(w, r, err)
		return
	}
	writeJSON(w, http.StatusOK, post)
}

func (s *server) loadPost(ctx context.Context, id int64) (postDetail, error) {
	post := postDetail{Comments: []comment{}}
	err := s.pool.QueryRow(ctx, `
		SELECT p.id, p.title, p.body, p.votes, p.published_at, u.id, u.name
		FROM posts p JOIN users u ON u.id = p.user_id
		WHERE p.id = $1`, id).
		Scan(&post.ID, &post.Title, &post.Body, &post.Votes, &post.PublishedAt, &post.Author.ID, &post.Author.Name)
	if err != nil {
		return post, fmt.Errorf("load post %d: %w", id, err)
	}

	rows, err := s.pool.Query(ctx, `
		SELECT c.id, c.body, c.created_at, u.id, u.name
		FROM comments c JOIN users u ON u.id = c.user_id
		WHERE c.post_id = $1
		ORDER BY c.id`, id)
	if err != nil {
		return post, fmt.Errorf("load comments of post %d: %w", id, err)
	}
	defer rows.Close()

	for rows.Next() {
		var c comment
		if err := rows.Scan(&c.ID, &c.Body, &c.CreatedAt, &c.Author.ID, &c.Author.Name); err != nil {
			return post, fmt.Errorf("scan comment: %w", err)
		}
		post.Comments = append(post.Comments, c)
	}
	return post, rows.Err()
}

func (s *server) createPost(w http.ResponseWriter, r *http.Request) {
	var input createPostInput
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20)).Decode(&input); err != nil {
		var typeErr *json.UnmarshalTypeError
		if errors.As(err, &typeErr) {
			writeValidationError(w, fieldErrors{typeErr.Field: {"The " + typeErr.Field + " field has the wrong type."}})
			return
		}
		writeJSON(w, http.StatusBadRequest, map[string]string{"message": "Invalid JSON body."})
		return
	}

	errs := input.validate()
	if input.UserID != nil {
		exists, err := s.userExists(r.Context(), *input.UserID)
		if err != nil {
			writeServerError(w, r, err)
			return
		}
		if !exists {
			errs.add("user_id", "The selected user_id is invalid.")
		}
	}
	if len(errs) > 0 {
		writeValidationError(w, errs)
		return
	}

	created, err := s.insertPost(r.Context(), input)
	if err != nil {
		writeServerError(w, r, err)
		return
	}
	writeJSON(w, http.StatusCreated, created)
}

func (s *server) userExists(ctx context.Context, id int64) (bool, error) {
	var exists bool
	err := s.pool.QueryRow(ctx, `SELECT EXISTS (SELECT 1 FROM users WHERE id = $1)`, id).Scan(&exists)
	if err != nil {
		return false, fmt.Errorf("check user %d: %w", id, err)
	}
	return exists, nil
}

// insertPost writes the post and its PostPublished job in one transaction.
func (s *server) insertPost(ctx context.Context, input createPostInput) (createdPost, error) {
	post := createdPost{UserID: *input.UserID, Title: *input.Title, Body: *input.Body}

	tx, err := s.pool.Begin(ctx)
	if err != nil {
		return post, fmt.Errorf("begin: %w", err)
	}
	defer tx.Rollback(ctx) //nolint:errcheck // no-op after commit

	err = tx.QueryRow(ctx, `
		INSERT INTO posts (user_id, title, body, votes, published_at, created_at, updated_at)
		VALUES ($1, $2, $3, 0, now() AT TIME ZONE 'UTC', now() AT TIME ZONE 'UTC', now() AT TIME ZONE 'UTC')
		RETURNING id, votes, published_at`, post.UserID, post.Title, post.Body).
		Scan(&post.ID, &post.Votes, &post.PublishedAt)
	if err != nil {
		return post, fmt.Errorf("insert post: %w", err)
	}
	if err := insertPostPublished(ctx, tx, post.ID); err != nil {
		return post, err
	}
	if err := tx.Commit(ctx); err != nil {
		return post, fmt.Errorf("commit: %w", err)
	}
	return post, nil
}

// naiveSort interpolates the column on purpose: this is what a hurried dev writes without a query builder.
func (s *server) naiveSort(w http.ResponseWriter, r *http.Request) {
	var id int64
	err := s.pool.QueryRow(r.Context(), "SELECT id FROM posts ORDER BY "+r.URL.Query().Get("col")+" LIMIT 1").Scan(&id)
	if err != nil {
		writeServerError(w, r, fmt.Errorf("naive sort: %w", err))
		return
	}
	writeJSON(w, http.StatusOK, map[string]int64{"id": id})
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	payload, err := json.Marshal(body)
	if err != nil {
		slog.Error("encode response", "err", err)
		http.Error(w, `{"message":"Server Error"}`, http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_, _ = w.Write(payload)
}

func writeNotFound(w http.ResponseWriter) {
	writeJSON(w, http.StatusNotFound, map[string]string{"message": "Not Found."})
}

func writeValidationError(w http.ResponseWriter, errs fieldErrors) {
	writeJSON(w, http.StatusUnprocessableEntity, map[string]any{
		"message": "The given data was invalid.",
		"errors":  errs,
	})
}

func writeServerError(w http.ResponseWriter, r *http.Request, err error) {
	slog.Error("request failed", "method", r.Method, "path", r.URL.Path, "err", err)
	writeJSON(w, http.StatusInternalServerError, map[string]string{"message": "Server Error"})
}
