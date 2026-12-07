package models

import "time"

type Post struct {
	ID          int64      `json:"id"`
	UserID      int64      `json:"user_id"`
	Title       string     `json:"title"`
	Body        string     `json:"body"`
	Votes       int64      `json:"votes" db:",default"`
	PublishedAt *time.Time `json:"published_at"`
	CreatedAt   *time.Time `json:"-"`
	UpdatedAt   *time.Time `json:"-"`

	Author        *User     `json:"author,omitzero" model:"belongs_to,foreign_key=user_id"`
	Comments      []Comment `json:"comments,omitzero" model:"has_many"`
	CommentsCount *int      `json:"comments_count,omitzero" model:"count"`
}
