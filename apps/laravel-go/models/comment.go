package models

import "time"

type Comment struct {
	ID        int64      `json:"id"`
	PostID    int64      `json:"-"`
	UserID    int64      `json:"-"`
	Body      string     `json:"body"`
	CreatedAt *time.Time `json:"created_at"`
	UpdatedAt *time.Time `json:"-"`

	Author *User `json:"author,omitzero" model:"belongs_to,foreign_key=user_id"`
}
