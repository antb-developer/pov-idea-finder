import Link from "next/link";
import { notFound } from "next/navigation";
import { MakePost } from "@/components/MakePost";
import { Nav } from "@/components/Nav";
import { requireAdmin } from "@/lib/auth";
import { db } from "@/lib/db";
import { getIdea } from "@/lib/ideas";
import { postsForIdea, recommendFormat } from "@/lib/posts";

export const dynamic = "force-dynamic";

export default async function MakePostPage({ params }: { params: Promise<{ id: string }> }) {
  await requireAdmin();
  const id = Number((await params).id);
  if (!Number.isSafeInteger(id) || id <= 0) notFound();
  const idea = await getIdea(db(), id);
  if (!idea) notFound();
  const posts = await postsForIdea(db(), id);
  return (
    <>
      <Nav active={idea.status} />
      <main className="stack">
        <Link href={`/idea/${id}`} className="small">
          ← back to the idea
        </Link>
        <h1>Make post</h1>
        <span className="small muted">
          {idea.headline} · <a href={idea.url} target="_blank" rel="noreferrer noopener">{idea.source}</a>
        </span>
        <MakePost
          ideaId={id}
          status={idea.status}
          quote={idea.quote}
          speaker={idea.speaker}
          speakerRole={idea.speaker_role}
          recommended={recommendFormat(idea)}
          draft={{
            hook: idea.hook,
            most_people: idea.most_people,
            shift_line: idea.shift_line,
            caption: idea.caption,
            hashtags: idea.hashtags,
          }}
          posts={posts.map((p) => ({ ...p, created_at: p.created_at.toISOString() }))}
        />
      </main>
    </>
  );
}
