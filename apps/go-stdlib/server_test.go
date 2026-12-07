package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

// These paths answer before touching the database, so a nil pool is enough.
func TestErrorPaths(t *testing.T) {
	router := newRouter(nil)

	tests := []struct {
		name, method, target, body string
		wantStatus                 int
		wantBody                   string
	}{
		{"health", "GET", "/health", "", 200, "ok"},
		{"non-numeric id", "GET", "/api/posts/abc", "", 404, `"message"`},
		{"zero id", "GET", "/api/posts/0", "", 404, `"message"`},
		{"invalid sort", "GET", "/api/posts?sort=vots", "", 422, `"sort"`},
		{"invalid page", "GET", "/api/posts?page=x", "", 422, `"page"`},
		{"empty create body", "POST", "/api/posts", `{}`, 422, ""},
		{"wrong type", "POST", "/api/posts", `{"user_id":"x","title":"abc","body":"b"}`, 422, `"user_id"`},
		{"broken json", "POST", "/api/posts", `{`, 400, `"message"`},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, httptest.NewRequest(tt.method, tt.target, strings.NewReader(tt.body)))

			if rec.Code != tt.wantStatus {
				t.Fatalf("status %d, want %d: %s", rec.Code, tt.wantStatus, rec.Body)
			}
			if !strings.Contains(rec.Body.String(), tt.wantBody) {
				t.Errorf("body %q lacks %q", rec.Body, tt.wantBody)
			}
		})
	}
}
