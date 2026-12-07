package main

import (
	"strings"
	"testing"
)

func ptr[T any](v T) *T { return &v }

func TestValidate(t *testing.T) {
	tests := []struct {
		name      string
		input     createPostInput
		badFields []string
	}{
		{"valid", createPostInput{ptr(int64(1)), ptr("abc"), ptr("x")}, nil},
		{"empty", createPostInput{}, []string{"user_id", "title", "body"}},
		{"title too short", createPostInput{ptr(int64(1)), ptr("ab"), ptr("x")}, []string{"title"}},
		{"title counts characters", createPostInput{ptr(int64(1)), ptr("éé"), ptr("x")}, []string{"title"}},
		{"title too long", createPostInput{ptr(int64(1)), ptr(strings.Repeat("a", 201)), ptr("x")}, []string{"title"}},
		{"empty body", createPostInput{ptr(int64(1)), ptr("abc"), ptr("")}, []string{"body"}},
		{"body too long", createPostInput{ptr(int64(1)), ptr("abc"), ptr(strings.Repeat("a", 10001))}, []string{"body"}},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			errs := tt.input.validate()
			if len(errs) != len(tt.badFields) {
				t.Fatalf("got errors %v, want fields %v", errs, tt.badFields)
			}
			for _, field := range tt.badFields {
				if len(errs[field]) == 0 {
					t.Errorf("no error for %q: %v", field, errs)
				}
			}
		})
	}
}
