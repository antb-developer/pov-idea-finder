-- Smoke test: the guards in 001_init hold. Runs in a transaction that is rolled back.
\set ON_ERROR_STOP 1
BEGIN;
INSERT INTO sources (slug, name, kind, category) VALUES ('m', 'Media', 'media', 'india'), ('o', 'Official', 'official', 'government');
INSERT INTO raw_items (source_id, url, url_hash, title, body)
    SELECT id, 'https://o/1', repeat('a', 64), 'Official item', 'full text is fine here' FROM sources WHERE slug = 'o';
DO $$
BEGIN
    BEGIN
        INSERT INTO raw_items (source_id, url, url_hash, title, body)
            SELECT id, 'https://m/1', repeat('b', 64), 'Media item', 'article text' FROM sources WHERE slug = 'm';
        RAISE EXCEPTION 'media body was accepted';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM = 'media body was accepted' THEN RAISE; END IF;
    END;
    BEGIN
        INSERT INTO ideas (raw_item_id, kind, idea_date, headline, news_fact, fact_quote, hook, most_people,
                           shift_line, caption, score, prompt_version, model)
            SELECT id, 'direct', current_date, 'h', 'f', 'quote here', 'h?', 'x', 'y', 'c', 3, 'v', 'm'
            FROM raw_items LIMIT 1;
        RAISE EXCEPTION 'direct idea without quote was accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
SELECT 'smoke ok';
ROLLBACK;
