import type postgres from "postgres";
import { IdeaError } from "./ideas";

type Sql = postgres.Sql;

export type Format = "slides" | "single";
export const MAX_LINE_WORDS = 12;
const MAX_PENDING_POSTS = 5;

/** Words as they will appear on the image: {braces} only mark yellow and do not count. */
export function wordCount(text: string): number {
  const plain = text.replace(/[{}]/g, "").trim();
  return plain ? plain.split(/\s+/).length : 0;
}

/**
 * Which format suits an idea. Slides end on the exact quote, so they need a verified quote; an idea without
 * one is a single post. With a quote, slides give it room unless the quote is very short.
 */
export function recommendFormat(idea: { quote: string | null }): { format: Format; reason: string } {
  if (!idea.quote) {
    return { format: "single", reason: "No verified quote, so the shift line carries the post on its own." };
  }
  if (wordCount(idea.quote) <= 8) {
    return { format: "single", reason: "The quote is short and punchy; one image lands it faster." };
  }
  return { format: "slides", reason: "It has a verified quote: hook, then the shift, then the quote as proof." };
}

export type PostInput = {
  format: Format;
  hook: string;
  most_people: string;
  shift_line: string;
  caption: string;
  hashtags: string[];
};

/** Store the approved text. The quote is always taken from the idea, never from the form. */
export async function createPost(sql: Sql, ideaId: number, input: PostInput): Promise<number> {
  const lines = input.format === "slides" ? ["hook", "shift_line"] : ["most_people", "shift_line"];
  for (const key of lines) {
    const value = input[key as "hook" | "most_people" | "shift_line"];
    const n = wordCount(value);
    if (n === 0) throw new IdeaError("invalid", `${key.replace("_", " ")} is empty.`);
    if (n > MAX_LINE_WORDS) throw new IdeaError("invalid", `${key.replace("_", " ")} has ${n} words; keep it to ${MAX_LINE_WORDS}.`);
  }
  return sql.begin(async (tx) => {
    const [idea] = await tx<{ quote: string | null; speaker: string | null; speaker_role: string | null }[]>`
      SELECT quote, speaker, speaker_role FROM ideas WHERE id = ${ideaId}`;
    if (!idea) throw new IdeaError("not_found", `Idea ${ideaId} no longer exists.`);
    if (input.format === "slides" && !idea.quote) {
      throw new IdeaError("invalid", "Slides end on a verified quote, and this idea has none. Choose single post.");
    }
    const [{ pending }] = await tx<{ pending: number }[]>`
      SELECT count(*)::int AS pending FROM posts WHERE status = 'pending'`;
    if (pending >= MAX_PENDING_POSTS) throw new IdeaError("busy", "Several posts are still being drawn. Try again shortly.");
    const texts =
      input.format === "slides"
        ? { hook: input.hook, shift_line: input.shift_line, quote: idea.quote, speaker: idea.speaker, speaker_role: idea.speaker_role }
        : { most_people: input.most_people, shift_line: input.shift_line };
    const [row] = await tx<{ id: number }[]>`
      INSERT INTO posts (idea_id, format, texts, caption, hashtags)
      VALUES (${ideaId}, ${input.format}, ${tx.json(texts)}, ${input.caption}, ${input.hashtags})
      RETURNING id`;
    return row.id;
  });
}

export async function failPost(sql: Sql, postId: number, error: string): Promise<void> {
  await sql`UPDATE posts SET status = 'error', error = ${error}, done_at = now() WHERE id = ${postId} AND status = 'pending'`;
}

export type PostRow = {
  id: number;
  format: Format;
  caption: string;
  hashtags: string[];
  status: "pending" | "done" | "error";
  error: string | null;
  images: number;
  created_at: Date;
};

export async function postsForIdea(sql: Sql, ideaId: number): Promise<PostRow[]> {
  return sql<PostRow[]>`
    SELECT p.id, p.format, p.caption, p.hashtags, p.status, p.error, p.created_at,
           (SELECT count(*)::int FROM post_images i WHERE i.post_id = p.id) AS images
    FROM posts p WHERE p.idea_id = ${ideaId} ORDER BY p.created_at DESC LIMIT 10`;
}

export async function postImage(sql: Sql, postId: number, n: number): Promise<{ png: Buffer; ideaId: number } | null> {
  const [row] = await sql<{ png: Buffer; idea_id: number }[]>`
    SELECT i.png, p.idea_id FROM post_images i JOIN posts p ON p.id = i.post_id WHERE i.post_id = ${postId} AND i.n = ${n}`;
  return row ? { png: row.png, ideaId: row.idea_id } : null;
}
