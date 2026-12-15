import type postgres from "postgres";

type Sql = postgres.Sql;

export const STATUSES = ["new", "use", "maybe", "skip", "posted"] as const;
export type Status = (typeof STATUSES)[number];

export class IdeaError extends Error {
  constructor(
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

export type IdeaCard = {
  id: number;
  kind: "direct" | "indirect";
  idea_date: string;
  headline: string;
  speaker: string | null;
  quote: string | null;
  hook: string;
  most_people: string;
  shift_line: string;
  score: number;
  sensitive: boolean;
  status: Status;
  has_notes: boolean;
  source: string;
};

export type Refinement = {
  id: number;
  request: string;
  status: "pending" | "done" | "error";
  result: RefineDraft | null;
  error: string | null;
  created_at: Date;
};

export type RefineDraft = {
  hook: string;
  most_people: string;
  shift_line: string;
  caption: string;
  hashtags: string[];
  score: number;
  quote: string | null;
  speaker: string | null;
  note_to_owner: string;
};

export type Idea = IdeaCard & {
  speaker_role: string | null;
  news_fact: string;
  fact_quote: string;
  caption: string;
  hashtags: string[];
  owner_notes: string | null;
  url: string;
  title: string;
  published_at: Date | null;
  model: string;
  prompt_version: string;
  refinements: Refinement[];
};

const MAX_PENDING_REFINEMENTS = 5; // keeps one busy evening from using up the Claude plan

/**
 * Ideas for one day (or all days) and one status, best first. Once any idea from a news item is marked used
 * ('posted'), the other ideas from that same news item leave the New, Use and Maybe lists.
 */
export async function listIdeas(sql: Sql, opts: { date?: string; status: Status | "all" }): Promise<IdeaCard[]> {
  return sql<IdeaCard[]>`
    SELECT d.id, d.kind, to_char(d.idea_date, 'YYYY-MM-DD') AS idea_date, d.headline, d.speaker, d.quote, d.hook,
           d.most_people, d.shift_line, d.score, d.sensitive, d.status,
           (d.owner_notes IS NOT NULL AND d.owner_notes <> '') AS has_notes, s.name AS source
    FROM ideas d JOIN raw_items i ON i.id = d.raw_item_id JOIN sources s ON s.id = i.source_id
    WHERE (${opts.date ?? null}::date IS NULL OR d.idea_date = ${opts.date ?? null}::date)
      AND (${opts.status} = 'all' OR d.status = ${opts.status})
      AND NOT d.sensitive
      AND (d.status IN ('posted', 'skip') OR NOT EXISTS (
        SELECT 1 FROM ideas u WHERE u.raw_item_id = d.raw_item_id AND u.id <> d.id AND u.status = 'posted'))
    ORDER BY d.idea_date DESC, d.score DESC, d.kind, d.id
    LIMIT 200`;
}

export async function recentDays(sql: Sql): Promise<{ day: string; ideas: number; fresh: number }[]> {
  return sql`
    SELECT to_char(d.idea_date, 'YYYY-MM-DD') AS day, count(*)::int AS ideas,
           count(*) FILTER (WHERE d.status = 'new' AND NOT EXISTS (
             SELECT 1 FROM ideas u WHERE u.raw_item_id = d.raw_item_id AND u.id <> d.id AND u.status = 'posted'
           ))::int AS fresh
    FROM ideas d WHERE NOT d.sensitive GROUP BY d.idea_date ORDER BY d.idea_date DESC LIMIT 14`;
}

export async function getIdea(sql: Sql, id: number): Promise<Idea | null> {
  const [idea] = await sql<Omit<Idea, "refinements">[]>`
    SELECT d.id, d.kind, to_char(d.idea_date, 'YYYY-MM-DD') AS idea_date, d.headline, d.speaker, d.speaker_role,
           d.quote, d.news_fact, d.fact_quote, d.hook, d.most_people, d.shift_line, d.caption, d.hashtags, d.score,
           d.sensitive, d.status, d.owner_notes, (d.owner_notes IS NOT NULL AND d.owner_notes <> '') AS has_notes,
           d.model, d.prompt_version, i.url, i.title, i.published_at, s.name AS source
    FROM ideas d JOIN raw_items i ON i.id = d.raw_item_id JOIN sources s ON s.id = i.source_id
    WHERE d.id = ${id}`;
  if (!idea) return null;
  const refinements = await sql<Refinement[]>`
    SELECT id, request, status, result, error, created_at FROM refinements
    WHERE idea_id = ${id} ORDER BY created_at DESC`;
  return { ...idea, refinements };
}

async function touch(sql: Sql, id: number, rows: { count: number }) {
  if (rows.count === 0) throw new IdeaError("not_found", `Idea ${id} no longer exists.`);
}

export async function setStatus(sql: Sql, id: number, status: Status): Promise<void> {
  const rows = await sql`UPDATE ideas SET status = ${status}, updated_at = now() WHERE id = ${id}`;
  await touch(sql, id, rows);
}

/** The idea to show after acting on one: the best remaining new idea, same day first, then older days. */
export async function nextNewIdea(sql: Sql, afterId: number): Promise<number | null> {
  const [row] = await sql<{ id: number }[]>`
    SELECT d.id FROM ideas d, (SELECT idea_date FROM ideas WHERE id = ${afterId}) cur
    WHERE d.status = 'new' AND NOT d.sensitive AND d.id <> ${afterId}
      AND NOT EXISTS (SELECT 1 FROM ideas u WHERE u.raw_item_id = d.raw_item_id AND u.status = 'posted')
    ORDER BY (d.idea_date = cur.idea_date) DESC, d.idea_date DESC, d.score DESC, d.kind, d.id
    LIMIT 1`;
  return row?.id ?? null;
}

export async function saveNotes(sql: Sql, id: number, notes: string): Promise<void> {
  const rows = await sql`UPDATE ideas SET owner_notes = ${notes || null}, updated_at = now() WHERE id = ${id}`;
  await touch(sql, id, rows);
}

/** Queue a "Refine with Claude" request. Returns its id; the caller starts the workflow. */
export async function requestRefinement(sql: Sql, ideaId: number, request: string): Promise<number> {
  return sql.begin(async (tx) => {
    const [{ pending }] = await tx<{ pending: number }[]>`
      SELECT count(*)::int AS pending FROM refinements WHERE status = 'pending'`;
    if (pending >= MAX_PENDING_REFINEMENTS) {
      throw new IdeaError("busy", `${pending} refinements are already waiting. Try again in a few minutes.`);
    }
    const [row] = await tx<{ id: number }[]>`
      INSERT INTO refinements (idea_id, request)
      SELECT id, ${request} FROM ideas WHERE id = ${ideaId}
      RETURNING id`;
    if (!row) throw new IdeaError("not_found", `Idea ${ideaId} no longer exists.`);
    return row.id;
  });
}

/** Mark a request as failed when the workflow could not be started, so it does not wait forever. */
export async function failRefinement(sql: Sql, refinementId: number, error: string): Promise<void> {
  await sql`UPDATE refinements SET status = 'error', error = ${error}, done_at = now()
            WHERE id = ${refinementId} AND status = 'pending'`;
}

/** "Use this draft": copy a finished draft's text onto the idea. The idea's verified quote is never replaced. */
export async function applyRefinement(sql: Sql, refinementId: number): Promise<number> {
  const [ref] = await sql<{ idea_id: number; status: string; result: RefineDraft | null }[]>`
    SELECT idea_id, status, result FROM refinements WHERE id = ${refinementId}`;
  if (!ref) throw new IdeaError("not_found", "That draft no longer exists.");
  if (ref.status !== "done" || !ref.result) throw new IdeaError("not_ready", "That draft is not finished.");
  const r = ref.result;
  await sql`
    UPDATE ideas SET hook = ${r.hook}, most_people = ${r.most_people}, shift_line = ${r.shift_line},
                     caption = ${r.caption}, hashtags = ${r.hashtags}, updated_at = now()
    WHERE id = ${ref.idea_id}`;
  return ref.idea_id;
}
