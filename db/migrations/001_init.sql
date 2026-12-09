-- 001_init: collection, ideas, refinement, digests. Meaning of every column: docs/DATA_MODEL.md
-- Shape follows Pakka GK (sources -> raw_items -> scrape_runs), with ideas in place of topics/questions.
-- Timestamps are UTC. Enums are text + CHECK so a later migration can widen them.

-- ---------- Collection ----------

CREATE TABLE sources (
    id          BIGSERIAL PRIMARY KEY,
    slug        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('official', 'media')),     -- official text may be stored
    category    TEXT NOT NULL,                                          -- the source's main beat
    enabled     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE raw_items (
    id            BIGSERIAL PRIMARY KEY,
    source_id     BIGINT NOT NULL REFERENCES sources(id),
    url           TEXT NOT NULL,
    url_hash      CHAR(64) NOT NULL UNIQUE,                             -- sha256 of the normalised URL
    title         TEXT NOT NULL,
    summary       TEXT CHECK (length(summary) <= 600),                  -- the feed's own teaser, cut short
    published_at  TIMESTAMPTZ,
    fetched_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    body          TEXT,                                                 -- official sources only (trigger)
    status        TEXT NOT NULL DEFAULT 'new' CHECK (status IN (
                      'new', 'shortlisted', 'skipped', 'duplicate', 'processed', 'error')),
    category      TEXT,
    potential     SMALLINT CHECK (potential BETWEEN 1 AND 5),           -- shortlist score
    attempts      SMALLINT NOT NULL DEFAULT 0,
    error         TEXT
);
CREATE INDEX raw_items_status_idx ON raw_items (status);
CREATE INDEX raw_items_fetched_idx ON raw_items (fetched_at DESC);

-- Copyright guard: media articles are read for the moment, never stored, whatever the code does.
CREATE FUNCTION raw_items_no_media_body() RETURNS trigger
LANGUAGE plpgsql SET search_path = public AS $$
BEGIN
    IF NEW.body IS NOT NULL
       AND (SELECT kind FROM sources WHERE id = NEW.source_id) = 'media' THEN
        RAISE EXCEPTION 'media sources may not store article text (source_id %)', NEW.source_id;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER raw_items_no_media_body
    BEFORE INSERT OR UPDATE OF body, source_id ON raw_items
    FOR EACH ROW EXECUTE FUNCTION raw_items_no_media_body();

CREATE TABLE scrape_runs (
    id          BIGSERIAL PRIMARY KEY,
    source_id   BIGINT NOT NULL REFERENCES sources(id),
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    found       INT NOT NULL DEFAULT 0,
    inserted    INT NOT NULL DEFAULT 0,
    error       TEXT
);
CREATE INDEX scrape_runs_source_idx ON scrape_runs (source_id, started_at DESC);

-- ---------- Ideas ----------

CREATE TABLE ideas (
    id               BIGSERIAL PRIMARY KEY,
    raw_item_id      BIGINT NOT NULL REFERENCES raw_items(id),
    kind             TEXT NOT NULL CHECK (kind IN ('direct', 'indirect')),
    idea_date        DATE NOT NULL,                                     -- IST day of the digest
    headline         TEXT NOT NULL,                                     -- what happened, in our words
    speaker          TEXT,                                              -- who said it (direct: required)
    speaker_role     TEXT,
    quote            TEXT CHECK (length(quote) <= 300),                 -- exact words, checked by code
    news_fact        TEXT NOT NULL,                                     -- the fact the idea rests on
    fact_quote       TEXT NOT NULL CHECK (length(fact_quote) <= 300),   -- source sentence that states it
    hook             TEXT NOT NULL,                                     -- slide 1: hook question
    most_people      TEXT NOT NULL,                                     -- "Most people think ..."
    shift_line       TEXT NOT NULL,                                     -- the shifted line
    caption          TEXT NOT NULL,                                     -- explanation for the caption
    hashtags         TEXT[] NOT NULL DEFAULT '{}',
    score            SMALLINT NOT NULL CHECK (score BETWEEN 1 AND 5),
    sensitive        BOOLEAN NOT NULL DEFAULT FALSE,                    -- death, tragedy, politics: take care
    status           TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'use', 'maybe', 'skip', 'posted')),
    owner_notes      TEXT,
    prompt_version   TEXT NOT NULL,
    model            TEXT NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (kind = 'indirect' OR (speaker IS NOT NULL AND quote IS NOT NULL))
);
CREATE INDEX ideas_date_idx ON ideas (idea_date DESC, score DESC);
CREATE INDEX ideas_status_idx ON ideas (status);
CREATE UNIQUE INDEX ideas_item_kind_uq ON ideas (raw_item_id, kind);

-- "Refine with Claude": the owner's notes in, a reworked draft out.
CREATE TABLE refinements (
    id              BIGSERIAL PRIMARY KEY,
    idea_id         BIGINT NOT NULL REFERENCES ideas(id),
    request         TEXT NOT NULL CHECK (length(request) BETWEEN 1 AND 2000),
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'error')),
    result          JSONB,                                              -- {hook, most_people, shift_line, caption, ...}
    error           TEXT,
    prompt_version  TEXT,
    model           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    done_at         TIMESTAMPTZ
);
CREATE INDEX refinements_pending_idx ON refinements (status) WHERE status = 'pending';

-- ---------- Runs and digests ----------

CREATE TABLE pipeline_runs (
    id             BIGSERIAL PRIMARY KEY,
    stage          TEXT NOT NULL,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    items_in       INT NOT NULL DEFAULT 0,
    items_out      INT NOT NULL DEFAULT 0,
    input_tokens   BIGINT NOT NULL DEFAULT 0,
    output_tokens  BIGINT NOT NULL DEFAULT 0,
    error          TEXT
);

CREATE TABLE digests (
    id          BIGSERIAL PRIMARY KEY,
    idea_date   DATE NOT NULL UNIQUE,                                   -- one morning message per day
    idea_ids    BIGINT[] NOT NULL,
    sent_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Only the server-side roles (workers, portal) use these tables; nothing is exposed through Supabase's API.
ALTER TABLE sources        ENABLE ROW LEVEL SECURITY;
ALTER TABLE raw_items      ENABLE ROW LEVEL SECURITY;
ALTER TABLE scrape_runs    ENABLE ROW LEVEL SECURITY;
ALTER TABLE ideas          ENABLE ROW LEVEL SECURITY;
ALTER TABLE refinements    ENABLE ROW LEVEL SECURITY;
ALTER TABLE pipeline_runs  ENABLE ROW LEVEL SECURITY;
ALTER TABLE digests        ENABLE ROW LEVEL SECURITY;
