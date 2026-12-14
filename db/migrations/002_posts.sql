-- 002_posts: "Make post". The owner approves the text in the panel; a workflow renders the PNGs.

CREATE TABLE posts (
    id          BIGSERIAL PRIMARY KEY,
    idea_id     BIGINT NOT NULL REFERENCES ideas(id),
    format      TEXT NOT NULL CHECK (format IN ('slides', 'single')),
    texts       JSONB NOT NULL,      -- slides: {hook, shift_line, quote, speaker, speaker_role}; single: {most_people, shift_line}
    caption     TEXT NOT NULL CHECK (length(caption) <= 2200),       -- Instagram's caption limit
    hashtags    TEXT[] NOT NULL DEFAULT '{}',
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'error')),
    error       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    done_at     TIMESTAMPTZ
);
CREATE INDEX posts_idea_idx ON posts (idea_id, created_at DESC);
CREATE INDEX posts_pending_idx ON posts (status) WHERE status = 'pending';

CREATE TABLE post_images (
    post_id  BIGINT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    n        SMALLINT NOT NULL CHECK (n BETWEEN 1 AND 10),
    png      BYTEA NOT NULL,
    PRIMARY KEY (post_id, n)
);

ALTER TABLE posts       ENABLE ROW LEVEL SECURITY;
ALTER TABLE post_images ENABLE ROW LEVEL SECURITY;
