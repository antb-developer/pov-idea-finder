// Needs TEST_DATABASE_URL pointing at a local database migrated with db/test.sh. Never production.
import postgres from "postgres";
import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { pgTypes } from "@/lib/pg";
import * as posts from "@/lib/posts";

const url = process.env.TEST_DATABASE_URL;
const sql = url ? postgres(url, { max: 1, onnotice: () => {}, types: pgTypes }) : (null as unknown as postgres.Sql);
const dbIt = url && !url.includes("supabase") ? it : it.skip;
const QUOTE = "Integrity is the one asset you can never buy back once you sell it.";

afterAll(async () => {
  await sql?.end();
});

beforeEach(async () => {
  if (!url) return;
  await sql`TRUNCATE post_images, posts, refinements, digests, ideas, scrape_runs, raw_items, sources, pipeline_runs RESTART IDENTITY CASCADE`;
});

async function idea(quote: string | null): Promise<number> {
  const [{ id: s }] = await sql`INSERT INTO sources (slug, name, kind, category) VALUES ('x','X','media','business') RETURNING id`;
  const [{ id: r }] = await sql`INSERT INTO raw_items (source_id, url, url_hash, title) VALUES (${s}, 'https://x/1', ${"a".repeat(64)}, 't') RETURNING id`;
  const [{ id }] = await sql`
    INSERT INTO ideas (raw_item_id, kind, idea_date, headline, speaker, quote, news_fact, fact_quote, hook,
                       most_people, shift_line, caption, score, prompt_version, model)
    VALUES (${r}, ${quote ? "direct" : "indirect"}, current_date, 'H', 'Greg Abel', ${quote}, 'f', 'fq', 'Hook?', 'x', 'y',
            'c', 4, 'v', 'm') RETURNING id`;
  return id;
}

const FORM: posts.PostInput = {
  format: "slides", hook: "What can you {never} buy back?", most_people: "", shift_line: "Integrity outlasts fortunes",
  caption: "Caption", hashtags: ["mindset"],
};

describe("format recommendation", () => {
  it("needs a quote for slides and prefers one image for a short quote", () => {
    expect(posts.recommendFormat({ quote: null }).format).toBe("single");
    expect(posts.recommendFormat({ quote: "Stay hungry, stay foolish." }).format).toBe("single");
    expect(posts.recommendFormat({ quote: QUOTE }).format).toBe("slides");
  });

  it("counts words without the yellow braces", () => {
    expect(posts.wordCount("{Integrity} outlasts {every fortune}")).toBe(4);
  });
});

describe("approved posts", () => {
  dbIt("store the idea's verified quote, never one from the form", async () => {
    const id = await idea(QUOTE);
    const postId = await posts.createPost(sql, id, { ...FORM, quote: "Made up" } as posts.PostInput);
    const [row] = await sql`SELECT texts, status FROM posts WHERE id = ${postId}`;
    expect(row.texts.quote).toBe(QUOTE);
    expect(row.status).toBe("pending");
  });

  dbIt("refuse slides without a quote and lines that are too long", async () => {
    const id = await idea(null);
    await expect(posts.createPost(sql, id, FORM)).rejects.toThrow(/single post/);
    await expect(
      posts.createPost(sql, id, { ...FORM, format: "single", most_people: "x", shift_line: "w ".repeat(13) }),
    ).rejects.toThrow(/13 words/);
    expect(await posts.createPost(sql, id, { ...FORM, format: "single", most_people: "x" })).toBeGreaterThan(0);
  });

  dbIt("serve rendered images", async () => {
    const id = await idea(QUOTE);
    const postId = await posts.createPost(sql, id, FORM);
    await sql`INSERT INTO post_images (post_id, n, png) VALUES (${postId}, 1, ${Buffer.from([137, 80, 78, 71])})`;
    await sql`UPDATE posts SET status = 'done' WHERE id = ${postId}`;
    expect((await posts.postImage(sql, postId, 1))?.png.length).toBe(4);
    expect(await posts.postImage(sql, postId, 2)).toBeNull();
    expect((await posts.postsForIdea(sql, id))[0].images).toBe(1);
  });
});
