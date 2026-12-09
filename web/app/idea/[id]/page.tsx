import Link from "next/link";
import { notFound } from "next/navigation";
import { IdeaActions } from "@/components/IdeaActions";
import { Nav } from "@/components/Nav";
import { requireAdmin } from "@/lib/auth";
import { db } from "@/lib/db";
import { getIdea } from "@/lib/ideas";

export const dynamic = "force-dynamic";

export default async function IdeaPage({ params }: { params: Promise<{ id: string }> }) {
  await requireAdmin();
  const id = Number((await params).id);
  if (!Number.isSafeInteger(id) || id <= 0) notFound();
  const idea = await getIdea(db(), id);
  if (!idea) notFound();
  return (
    <>
      <Nav active={idea.status} />
      <main className="stack">
        <Link href="/" className="small">
          ← back
        </Link>
        <span className="small muted">
          {idea.kind === "direct" ? "💬 Quote" : "🔄 Shift"} · {"★".repeat(idea.score)} · {idea.idea_date}
          {idea.sensitive && <span className="badge warn">sensitive: handle with respect</span>}
        </span>
        <h1>{idea.headline}</h1>

        <div className="card idea">
          <span className="small muted">Slide 1 · hook</span>
          <p className="hook">{idea.hook}</p>
          <span className="small muted">Slide 2 · shift</span>
          <p className="most">Most people think {idea.most_people}</p>
          <p className="shift">{idea.shift_line}</p>
          {idea.quote && (
            <>
              <span className="small muted">Slide 3 · quote</span>
              <p className="quote">
                “{idea.quote}”{" "}
                <span className="credit">
                  — {idea.speaker}
                  {idea.speaker_role ? `, ${idea.speaker_role}` : ""}
                </span>
              </p>
            </>
          )}
          <span className="small muted">Caption</span>
          <p className="caption">{idea.caption}</p>
          {idea.hashtags.length > 0 && <p className="small muted">{idea.hashtags.map((h) => `#${h}`).join(" ")}</p>}
        </div>

        <div className="card stack">
          <strong>Source</strong>
          <a href={idea.url} target="_blank" rel="noreferrer noopener">
            {idea.source}: {idea.title}
          </a>
          <span className="fact">
            Verified sentence from the article: “{idea.fact_quote}”
            {idea.published_at ? ` · published ${idea.published_at.toISOString().slice(0, 10)}` : ""}
          </span>
          <span className="small muted">
            Read the article before posting. The tool checks the words, not the whole story. · {idea.model},{" "}
            {idea.prompt_version}
          </span>
        </div>

        <IdeaActions
          id={idea.id}
          status={idea.status}
          notes={idea.owner_notes ?? ""}
          copyIdea={idea}
          refinements={idea.refinements.map((r) => ({ ...r, created_at: r.created_at.toISOString() }))}
        />
      </main>
    </>
  );
}
