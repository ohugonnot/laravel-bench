package main

import "unicode/utf8"

type createPostInput struct {
	UserID *int64  `json:"user_id"`
	Title  *string `json:"title"`
	Body   *string `json:"body"`
}

type fieldErrors map[string][]string

func (e fieldErrors) add(field, message string) {
	e[field] = append(e[field], message)
}

// validate checks the rules that need no database. The users-exists rule lives in the handler.
func (in createPostInput) validate() fieldErrors {
	errs := fieldErrors{}

	if in.UserID == nil {
		errs.add("user_id", "The user_id field is required.")
	}

	switch {
	case in.Title == nil || *in.Title == "":
		errs.add("title", "The title field is required.")
	case utf8.RuneCountInString(*in.Title) < 3:
		errs.add("title", "The title field must be at least 3 characters.")
	case utf8.RuneCountInString(*in.Title) > 200:
		errs.add("title", "The title field must not be greater than 200 characters.")
	}

	switch {
	case in.Body == nil || *in.Body == "":
		errs.add("body", "The body field is required.")
	case utf8.RuneCountInString(*in.Body) > 10000:
		errs.add("body", "The body field must not be greater than 10000 characters.")
	}

	return errs
}
