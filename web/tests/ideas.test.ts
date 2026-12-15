// Needs TEST_DATABASE_URL pointing at a local database migrated with db/test.sh. Never production.
import postgres from "postgres";
import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { copyForClaude } from "@/lib/copy";
import * as ideas from "@/lib/ideas";
import { pgTypes } from "@/lib/pg";

const url = process.env.TEST_DATABASE_URL;
const sql = url ? postgres(url, { max: 1, onnotice: () => {}, types: pgTypes }) : (null as unknown as postgres.Sql);
const dbIt = url && !url.includes("supabase") ? it : it.skip;

afterAll(async () => {
  await sql?.end();
});

async function makeIdea(kind: "direct" | "indirect" = "direct", score = 4): Promise<number> {
  const [{ id: sourceId }] = await sql`
    INSERT INTO sources (slug, name, kind, category) VALUES ('ex', 'Example News', 'media', 'business')
    ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id`;
  const n = Math.floor(Math.random() * 1e9);
  const [{ id: itemId }] = await sql`
    INSERT INTO raw_items (source_id, url, url_hash, title, status)
    VALUES (${sourceId}, ${`https://e.com/${n}`}, ${String(n).padStart(64, "0")}, 'Tributes', 'processed') RETURNING id`;
  const [{ id }] = await sql`
    INSERT INTO ideas (raw_item_id, kind, idea_date, headline, speaker, quote, news_fact, fact_quote, hook,
                       most_people, shift_line, caption, score, prompt_version, model)
    VALUES (${itemId}, ${kind}, '2026-12-09', 'Buffett has died at 96', ${kind === "direct" ? "Greg Abel" : null},
            ${kind === "direct" ? "Integrity is the one asset you can never buy back." : null}, 'He died at 96.',
            'had died at the age of 96', 'What do you keep?', 'money is the legacy', 'Integrity is', 'Caption.',
            ${score}, 'ideas.v1', 'sonnet')
    RETURNING id`;
  return id;
}

beforeEach(async () => {
  if (!url) return;
  await sql`TRUNCATE post_images, posts, refinements, digests, ideas, scrape_runs, raw_items, sources, pipeline_runs RESTART IDENTITY CASCADE`;
});

describe("ideas", () => {
  dbIt("lists the best first and filters by status", async () => {
    const low = await makeIdea("indirect", 2);
    const high = await makeIdea("direct", 5);
    expect((await ideas.listIdeas(sql, { status: "new" })).map((i) => i.id)).toEqual([high, low]);
    await ideas.setStatus(sql, high, "use");
    expect((await ideas.listIdeas(sql, { status: "use" })).map((i) => i.id)).toEqual([high]);
    expect((await ideas.listIdeas(sql, { status: "new", date: "2026-12-08" })).length).toBe(0);
  });

  dbIt("a used idea hides the other ideas from the same news", async () => {
    const used = await makeIdea("direct", 5);
    const other = await makeIdea("direct", 3);
    const [{ raw_item_id }] = await sql`SELECT raw_item_id FROM ideas WHERE id = ${used}`;
    const [{ id: sibling }] = await sql`
      INSERT INTO ideas (raw_item_id, kind, idea_date, headline, news_fact, fact_quote, hook, most_people, shift_line,
                         caption, score, prompt_version, model)
      SELECT raw_item_id, 'indirect', idea_date, headline, news_fact, fact_quote, hook, most_people, shift_line,
             caption, 4, prompt_version, model FROM ideas WHERE id = ${used}
      RETURNING id`;
    expect(raw_item_id).toBeTruthy();
    await ideas.setStatus(sql, used, "posted");
    expect((await ideas.listIdeas(sql, { status: "new" })).map((i) => i.id)).toEqual([other]);
    expect((await ideas.listIdeas(sql, { status: "posted" })).map((i) => i.id)).toEqual([used]);
    expect(await ideas.nextNewIdea(sql, used)).toBe(other);
    expect((await ideas.recentDays(sql))[0].fresh).toBe(1);
    expect(sibling).not.toBe(other);
  });

  dbIt("hides sensitive ideas from the lists", async () => {
    const id = await makeIdea();
    await sql`UPDATE ideas SET sensitive = true WHERE id = ${id}`;
    expect(await ideas.listIdeas(sql, { status: "new" })).toEqual([]);
  });

  dbIt("after an action, picks the best remaining new idea", async () => {
    const a = await makeIdea("direct", 5);
    const b = await makeIdea("indirect", 4);
    const c = await makeIdea("indirect", 3);
    await sql`UPDATE ideas SET sensitive = true WHERE id = ${b}`;
    await ideas.setStatus(sql, a, "skip");
    expect(await ideas.nextNewIdea(sql, a)).toBe(c);
    await ideas.setStatus(sql, c, "use");
    expect(await ideas.nextNewIdea(sql, c)).toBeNull();
  });

  dbIt("saves notes and reports a missing idea", async () => {
    const id = await makeIdea();
    await ideas.saveNotes(sql, id, "make it about discipline");
    expect((await ideas.getIdea(sql, id))?.owner_notes).toBe("make it about discipline");
    await expect(ideas.setStatus(sql, 99999, "use")).rejects.toThrow(ideas.IdeaError);
  });

  dbIt("caps waiting refinements so the Claude plan is not used up", async () => {
    const id = await makeIdea();
    for (let i = 0; i < 5; i++) await ideas.requestRefinement(sql, id, `ask ${i}`);
    await expect(ideas.requestRefinement(sql, id, "one more")).rejects.toThrow(/already waiting/);
  });

  dbIt("applies a finished draft but never replaces the verified quote", async () => {
    const id = await makeIdea();
    const rid = await ideas.requestRefinement(sql, id, "shorter");
    await expect(ideas.applyRefinement(sql, rid)).rejects.toThrow(/not finished/);
    const draft = {
      hook: "New hook?", most_people: "x", shift_line: "New shift", caption: "New caption", hashtags: ["pov"],
      score: 4, quote: "Something else entirely", speaker: "Someone", note_to_owner: "shorter",
    };
    await sql`UPDATE refinements SET status = 'done', result = ${sql.json(draft)} WHERE id = ${rid}`;
    await ideas.applyRefinement(sql, rid);
    const idea = await ideas.getIdea(sql, id);
    expect(idea?.hook).toBe("New hook?");
    expect(idea?.quote).toBe("Integrity is the one asset you can never buy back.");
    expect(idea?.refinements[0].result?.note_to_owner).toBe("shorter");
  });
});

describe("copy for Claude", () => {
  it("carries the source, quote, draft and notes", () => {
    const text = copyForClaude({
      id: 3, kind: "direct", idea_date: "2026-12-09", headline: "H", speaker: "Greg Abel", speaker_role: "CEO",
      quote: "Q", news_fact: "F", fact_quote: "FQ", hook: "Hook?", most_people: "x", shift_line: "y",
      caption: "C", owner_notes: "my take", url: "https://e.com/a", source: "Example", sensitive: true,
    });
    expect(text).toContain("https://e.com/a");
    expect(text).toContain('Quote: "Q", Greg Abel (CEO)');
    expect(text).toContain("My notes:\nmy take");
    expect(text).toContain("sensitive");
  });
});
