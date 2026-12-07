-- Shared tables and deterministic data, identical for every stack.
-- 1,000 users, 20,000 posts (90% published), 200,000 comments.

CREATE TABLE users (
    id                bigserial PRIMARY KEY,
    name              varchar(255) NOT NULL,
    email             varchar(255) NOT NULL UNIQUE,
    email_verified_at timestamp(0) NULL,
    password          varchar(255) NOT NULL,
    remember_token    varchar(100) NULL,
    created_at        timestamp(0) NULL,
    updated_at        timestamp(0) NULL
);

CREATE TABLE posts (
    id           bigserial PRIMARY KEY,
    user_id      bigint NOT NULL REFERENCES users (id),
    title        varchar(255) NOT NULL,
    body         text NOT NULL,
    votes        integer NOT NULL DEFAULT 0,
    published_at timestamp(0) NULL,
    created_at   timestamp(0) NULL,
    updated_at   timestamp(0) NULL
);
CREATE INDEX posts_published_at_id_idx ON posts (published_at DESC, id DESC);
CREATE INDEX posts_votes_id_idx ON posts (votes DESC, id DESC);
CREATE INDEX posts_user_id_idx ON posts (user_id);

CREATE TABLE comments (
    id         bigserial PRIMARY KEY,
    post_id    bigint NOT NULL REFERENCES posts (id),
    user_id    bigint NOT NULL REFERENCES users (id),
    body       text NOT NULL,
    created_at timestamp(0) NULL,
    updated_at timestamp(0) NULL
);
CREATE INDEX comments_post_id_idx ON comments (post_id);

-- bcrypt of "password", cost 10 (unused by the bench, keeps the row realistic)
INSERT INTO users (name, email, password, created_at, updated_at)
SELECT 'User ' || g, 'user' || g || '@example.test',
       '$2y$10$92IXUNpkjO0rOQ5byMi.Ye4oKoEa3Ro9llC/.og/at2.uheWG/igi',
       timestamp '2026-01-01' + g * interval '1 minute',
       timestamp '2026-01-01' + g * interval '1 minute'
FROM generate_series(1, 1000) g;

INSERT INTO posts (user_id, title, body, votes, published_at, created_at, updated_at)
SELECT 1 + (g * 7919) % 1000,
       'Post number ' || g || ' about something worth reading',
       repeat('Lorem ipsum dolor sit amet, consectetur adipiscing elit. ', 1 + g % 20),
       (g * 104729) % 500,
       CASE WHEN g % 10 = 0 THEN NULL ELSE timestamp '2026-02-01' + g * interval '17 minutes' END,
       timestamp '2026-02-01' + g * interval '17 minutes',
       timestamp '2026-02-01' + g * interval '17 minutes'
FROM generate_series(1, 20000) g;

INSERT INTO comments (post_id, user_id, body, created_at, updated_at)
SELECT 1 + (g - 1) / 10,
       1 + (g * 6007) % 1000,
       'Comment ' || g || ': ' || repeat('nice point. ', 1 + g % 8),
       timestamp '2026-03-01' + g * interval '1 minute',
       timestamp '2026-03-01' + g * interval '1 minute'
FROM generate_series(1, 200000) g;

ANALYZE;
